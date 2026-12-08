import random
import asyncio
import aiosqlite
from datetime import datetime
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    can_expedition, set_expedition_time, get_mage_boost, set_mage_boost,
    add_darbi_debt_cooldown, reset_collect_cooldown, get_expedition_shop_items,
    get_market_state, get_item_count, get_set_count, spend_tokens, add_item,
    add_set, add_card_to_user, add_tokens, get_random_card_by_rarity,
    DATABASE_PATH
)
from config import (
    RARITY_EMOJI, RARITY_NAMES, CARD_PRICES, ITEM_NAMES, ITEM_PRICES,
    ITEM_LIMITS, SETS, CASES
)

router = Router()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


class DarbiState(StatesGroup):
    bet = State()
    playing = State()


@router.message(Command("expedition"))
@router.message(F.text.lower().in_(["экспедиция", "🗺️ экспедиция"]))
async def cmd_expedition(message: Message):
    await show_expedition(message, message.from_user.id)


async def show_expedition(target, uid: int):
    can, remaining = await can_expedition(uid)
    text = "🗺️ <b>Экспедиция</b>\n\nОтправляйтесь в путешествие за приключениями!\n\n"

    builder = InlineKeyboardBuilder()
    if can:
        builder.button(text="🚶 Отправиться в экспедицию", callback_data="expedition:go")
    else:
        text += f"⏳ Следующая экспедиция через: <b>{fmt_cd(remaining)}</b>\n"
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "expedition:hub")
async def cb_expedition_hub(callback: CallbackQuery):
    await show_expedition(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "expedition:go")
async def cb_expedition_go(callback: CallbackQuery):
    can, remaining = await can_expedition(callback.from_user.id)
    if not can:
        await callback.answer(f"⏳ Рано! Через {fmt_cd(remaining)}", show_alert=True)
        return

    # Задержка для эффекта
    await callback.message.answer("🚶 Вы отправились в экспедицию...")
    await asyncio.sleep(2)

    # Определить событие (5 событий по 20%)
    event = random.choice(['trader', 'walk', 'find', 'mage', 'darbi'])

    await set_expedition_time(callback.from_user.id)

    if event == 'trader':
        await handle_trader(callback, callback.from_user.id)
    elif event == 'walk':
        await handle_walk(callback, callback.from_user.id)
    elif event == 'find':
        await handle_find(callback, callback.from_user.id)
    elif event == 'mage':
        await handle_mage(callback, callback.from_user.id)
    elif event == 'darbi':
        await handle_darbi(callback, callback.from_user.id)

    await callback.answer()


# === Торговец ===

async def handle_trader(callback: CallbackQuery, uid: int):
    all_items = await get_expedition_shop_items()
    chosen = random.sample(all_items, 3)

    # Скидка
    discount_roll = random.random()
    if discount_roll < 0.40:
        discount = 10
    elif discount_roll < 0.70:
        discount = 20
    elif discount_roll < 0.90:
        discount = 30
    else:
        discount = 50

    text = f"🧙 <b>Встреча с торговцем!</b>\n\n"
    text += f"Он предлагает вам товары со скидкой <b>{discount}%</b>:\n\n"

    builder = InlineKeyboardBuilder()
    for i, (kind, key, name, price) in enumerate(chosen, 1):
        new_price = int(price * (100 - discount) / 100)
        text += f"{i}. {name}\n   Было: {price} 🪙 → Стало: <b>{new_price}</b> 🪙\n\n"
        builder.button(text=f"Купить {name[:20]} ({new_price})",
                       callback_data=f"expedition:buy:{kind}:{key}:{new_price}")

    builder.button(text="❌ Отказаться", callback_data="expedition:decline_trader")
    builder.adjust(1)

    await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("expedition:buy:"))
async def cb_expedition_buy(callback: CallbackQuery):
    parts = callback.data.split(":")
    kind, key, price = parts[2], parts[3], int(parts[4])
    uid = callback.from_user.id

    # Проверка баланса
    state = await get_market_state(uid)
    balance = state[0] if state else 0
    if balance < price:
        await callback.answer("❌ Не хватает токенов", show_alert=True)
        return

    # Проверка лимита для shop-предметов
    if kind == 'shop':
        owned = await get_item_count(uid, key)
        limit = ITEM_LIMITS.get(key)
        if limit is not None and owned >= limit:
            await callback.answer(f"❌ Лимит {key} достигнут", show_alert=True)
            return

    # Списать токены
    await spend_tokens(uid, price)

    # Выдать предмет
    if kind == 'shop':
        await add_item(uid, key)
    elif kind == 'set':
        await add_set(uid, key)
    elif kind == 'case':
        # Для кейса — сразу открыть
        from handlers.market import cb_market_opencase
        # Упрощение: добавляем как "открытый кейс" через существующую логику
        # Но проще — выдать содержимое кейса сразу
        await open_case_for_expedition(uid, key, callback.message)

    await callback.answer(f"✅ Куплено: {ITEM_NAMES.get(key, key)}")


async def open_case_for_expedition(uid: int, key: str, message: Message):
    """Открыть кейс в контексте экспедиции"""
    from config import CASES as ALL_CASES
    cfg = ALL_CASES[key]
    lines = []
    for drop in cfg['drops']:
        kind = drop[0]
        if kind == 'propusk':
            n = random.randint(drop[1], drop[2])
            if n > 0:
                from database.db import add_item_many
                await add_item_many(uid, 'propusk', n)
                lines.append(f"⚡ Пропуск ×{n}")
        elif kind == 'set':
            skey, a, b = drop[1], drop[2], drop[3]
            n = random.randint(a, b)
            if n > 0:
                from database.db import add_set_many
                await add_set_many(uid, skey, n)
                lines.append(f"{SETS[skey]['name']} ×{n}")
        elif kind == 'chance_set':
            skey, prob = drop[1], drop[2]
            if random.random() < prob:
                from database.db import add_set_many
                await add_set_many(uid, skey, 1)
                lines.append(f"{SETS[skey]['name']} ×1")
        elif kind == 'limited':
            item, prob = drop[1], drop[2]
            if random.random() < prob:
                owned = await get_item_count(uid, item)
                limit = ITEM_LIMITS[item]
                if limit is not None and owned >= limit:
                    refund = ITEM_PRICES[item] // 2
                    await add_tokens(uid, refund)
                    lines.append(f"{ITEM_NAMES[item]} (возврат +{refund} 🪙)")
                else:
                    await add_item(uid, item)
                    lines.append(f"{ITEM_NAMES[item]} ×1")

    if lines:
        await message.answer(f"📦 <b>{cfg['name']}</b> открыт!\n\n" + "\n".join(lines), parse_mode="HTML")
    else:
        await message.answer(f"📦 <b>{cfg['name']}</b> открыт, но ничего не выпало.")

@router.callback_query(F.data == "expedition:decline_trader")
async def cb_decline_trader(callback: CallbackQuery):
    await callback.message.answer("👋 Вы отказались от предложений торговца.")
    await callback.answer()


# === Прогулка ===

async def handle_walk(callback: CallbackQuery, uid: int):
    await reset_collect_cooldown(uid)
    await callback.message.answer(
        "🚶 <b>Просто прогулка</b>\n\n"
        "Вы приятно прогулялись и развеялись!\n"
        "✅ Кулдаун /collect полностью сброшен."
    )


# === Нашёл что-то ===

async def handle_find(callback: CallbackQuery, uid: int):
    # Определить находку
    roll = random.random()
    if roll < 0.30:
        # Случайная карточка
        card = await get_random_card_by_rarity()
        if card:
            cid, artist, artwork, image_url, rarity, _ = card
            await add_card_to_user(uid, cid)
            price = CARD_PRICES.get(rarity, 0)
            await add_tokens(uid, price)
            rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"
            await callback.message.answer_photo(
                photo=image_url,
                caption=f"🎁 <b>Во время прогулки вы нашли карточку!</b>\n\n"
                        f"{rd} <b>{artwork}</b>\n🎨 {artist}\n🪙 +{price} токенов",
                parse_mode="HTML"
            )
        else:
            await callback.message.answer("🎁 Вы нашли... пустоту. Карточек в базе нет.")
    else:
        # Набор
        sets_list = [
            ('budget', 0.20), ('standard', 0.20), ('premium', 0.10),
            ('collection', 0.10), ('unique', 0.10)
        ]
        # Нормализовать веса (сумма = 0.70, но нам нужно выбрать один)
        total = sum(w for _, w in sets_list)
        weights = [w / total for _, w in sets_list]
        keys = [k for k, _ in sets_list]
        chosen = random.choices(keys, weights=weights, k=1)[0]
        await add_set(uid, chosen)
        await callback.message.answer(
            f"🎁 <b>Во время прогулки вы нашли набор!</b>\n\n"
            f"{SETS[chosen]['name']} добавлен в инвентарь."
        )


# === Маг ===

async def handle_mage(callback: CallbackQuery, uid: int):
    await set_mage_boost(uid, True)
    await callback.message.answer(
        "🧙 <b>Встреча с магом!</b>\n\n"
        "Маг благословляет вас!\n"
        "✨ Следующий /collect выдаст <b>+1 карточку</b> к обычному количеству.\n"
        "Эффект действует только на одно использование."
    )


# === Дарби ===

async def handle_darbi(callback: CallbackQuery, uid: int):
    builder = InlineKeyboardBuilder()
    builder.button(text="🎲 Играть", callback_data="darbi:start")
    builder.button(text="🚶 Отказаться", callback_data="darbi:decline")
    builder.adjust(2)
    await callback.message.answer(
        "😈 <b>Встреча с Дарби!</b>\n\n"
        "Дарби предлагает вам сыграть в игру.\n"
        "Ставки токенами, шанс 50/50.\n"
        "⚠️ При проигрыше кулдаун /collect увеличится на 24 часа!",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )


@router.callback_query(F.data == "darbi:start")
async def cb_darbi_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(DarbiState.bet)
    await callback.message.answer("💰 Введи ставку (минимум 100 токенов):")
    await callback.answer()


@router.message(DarbiState.bet, F.text.isdigit())
async def darbi_bet(message: Message, state: FSMContext):
    bet = int(message.text.strip())
    if bet < 100:
        await message.answer("❌ Минимальная ставка 100 токенов. Введи ещё раз:")
        return

    uid = message.from_user.id
    s = await get_market_state(uid)
    balance = s[0] if s else 0
    if bet > balance:
        await message.answer(f"❌ У тебя только {balance} токенов. Введи меньше:")
        return

    await state.update_data(bet=bet)
    await state.set_state(DarbiState.playing)

    # 50/50
    win = random.random() < 0.5
    if win:
        await add_tokens(uid, bet)
        await message.answer(
            f"🎉 <b>Победа!</b>\n\n"
            f"Дарби проиграл. Ты получил <b>+{bet}</b> 🪙\n\n"
            f"Сыграем ещё раз?",
            reply_markup=_darbi_continue_kb(),
            parse_mode="HTML"
        )
    else:
        await spend_tokens(uid, bet)
        await add_darbi_debt_cooldown(uid)
        await message.answer(
            f"😈 <b>Проигрыш!</b>\n\n"
            f"Дарби забрал <b>{bet}</b> 🪙\n"
            f"⚠️ Кулдаун /collect увеличен на 24 часа.\n\n"
            f"Сыграем ещё раз?",
            reply_markup=_darbi_continue_kb(),
            parse_mode="HTML"
        )
    await state.clear()


@router.message(DarbiState.bet)
async def darbi_bet_invalid(message: Message):
    await message.answer("❌ Введи только число.")


def _darbi_continue_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎲 Ещё раз", callback_data="darbi:start")],
        [InlineKeyboardButton(text="🚶 Уйти", callback_data="darbi:leave")]
    ])


@router.callback_query(F.data == "darbi:decline")
async def cb_darbi_decline(callback: CallbackQuery):
    await callback.message.answer("👋 Вы отказались от игры с Дарби.")
    await callback.answer()


@router.callback_query(F.data == "darbi:leave")
async def cb_darbi_leave(callback: CallbackQuery):
    await callback.message.answer("👋 Вы ушли от Дарби.")
    await callback.answer()

