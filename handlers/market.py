import html
import random

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.db import (
    get_market_state, spend_tokens, add_item, add_item_many, get_item_count, get_effective_cooldown,
    get_set_count, add_set, add_set_many, spend_set, draw_set, add_card_to_user, add_tokens,
    complete_daily_task, multiply_tokens_by_premium,
    get_case_count, add_case, spend_case, increment_sets_opened,
    check_achievements, ACHIEVEMENTS,
    get_active_sale, apply_sale_discount,get_set_price, get_premium_level
)
from config import (
    ITEM_PRICES, ITEM_LIMITS, ITEM_NAMES, SETS, CASES,
    RARITY_EMOJI, RARITY_NAMES, CARD_PRICES
)

router = Router()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


@router.message(Command("market"))
@router.message(F.text.lower().in_(["рынок", "🏪 рынок"]))
async def cmd_market(message: Message):
    await show_market_menu(message, message.from_user.id)


async def show_market_menu(target, uid: int):
    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Магазин", callback_data="market:shop")
    builder.button(text="🎁 Наборы", callback_data="market:sets")
    builder.button(text="📦 Кейсы", callback_data="market:cases")
    builder.button(text="🎒 Инвентарь", callback_data="market:inv")
    builder.button(text="🏦 Ломбард", callback_data="trade:pawn")
    builder.button(text="🛍 Витрина", callback_data="trade:show")
    builder.button(text="🏆 Аукцион", callback_data="auction:hub")
    builder.button(text="🔄 Обмены", callback_data="exchange:hub")
    builder.adjust(2)
    text = f"🏪 <b>Рынок</b>\n\n🪙 Баланс: <b>{tokens}</b> токенов"
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "market:menu")
async def cb_market_menu(callback: CallbackQuery):
    await show_market_menu(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "market:shop")
async def cb_market_shop(callback: CallbackQuery):
    await show_shop(callback, callback.from_user.id)
    await callback.answer()


async def show_shop(callback: CallbackQuery, uid: int):
    sale = await get_active_sale('shop')
    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    text = f"🛒 <b>Магазин</b>\n🪙 Баланс: <b>{tokens}</b>\n"
    if sale:
        text += f"\n⚡ <b>РАСПРОДАЖА: {sale['name']} (-{sale['discount']}%)</b>\n"
        text += f"⏰ До: {sale['ends_at'][:16]}\n\n"
    else:
        text += "\n"
    builder = InlineKeyboardBuilder()
    for item in ('propusk', 'timer', 'golden_timer', 'package'):
        owned = await get_item_count(uid, item)
        limit = ITEM_LIMITS[item]
        limit_txt = f"{owned}/{limit}" if limit is not None else f"{owned} шт (∞)"
        original_price = ITEM_PRICES[item]
        price = apply_sale_discount(original_price, sale)
        price_text = f"<b>{price}</b> 🪙" if sale else f"{original_price} 🪙"
        if sale:
            price_text += f" ~~{original_price}~~"
        text += f"{ITEM_NAMES[item]} — {price_text}\n   Куплено: {limit_txt}\n"
        builder.button(text=f"Купить {ITEM_NAMES[item]} ({price})", callback_data=f"market:buy:{item}")
    builder.button(text="💎 Премиум за Stars", callback_data="premium:shop")
    builder.button(text="🎟️ Лотерея", callback_data="lottery:shop")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "lottery:shop")
async def cb_lottery_shop(callback: CallbackQuery):
    from handlers.lottery import show_lottery
    await show_lottery(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("market:buy:"))
async def cb_market_buy(callback: CallbackQuery):
    uid = callback.from_user.id
    item = callback.data.split(":")[2]
    original_price = ITEM_PRICES[item]
    sale = await get_active_sale('shop')
    price = apply_sale_discount(original_price, sale)
    limit = ITEM_LIMITS[item]
    owned = await get_item_count(uid, item)
    if limit is not None and owned >= limit:
        await callback.answer("❌ Достигнут лимит покупки этого предмета", show_alert=True)
        return
    if not await spend_tokens(uid, price):
        await callback.answer("❌ Не хватает токенов", show_alert=True)
        return
    await add_item(uid, item)
    await complete_daily_task(uid, 'buy_shop_today')
    from handlers.tournament import award_tournament_points
    await award_tournament_points(uid, 'buy_shop')
    await callback.answer(f"✅ Куплено: {ITEM_NAMES[item]}")
    await show_shop(callback, uid)


@router.callback_query(F.data == "market:sets")
async def cb_market_sets(callback: CallbackQuery):
    await show_sets(callback, callback.from_user.id)
    await callback.answer()


async def show_sets(callback: CallbackQuery, uid: int):
    sale = await get_active_sale('sets')
    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    level = await get_premium_level(uid)
    text = f"🎁 <b>Наборы</b>\n🪙 Баланс: <b>{tokens}</b>\n"
    if level >= 1:
        text += "💎 Премиум: специальные цены\n"
    if sale:
        text += f"\n⚡ <b>РАСПРОДАЖА: {sale['name']} (-{sale['discount']}%)</b>\n⏰ До: {sale['ends_at'][:16]}\n\n"
    else:
        text += "\n"
    builder = InlineKeyboardBuilder()
    for key, cfg in SETS.items():
        owned = await get_set_count(uid, key)
        base = await get_set_price(uid, key)
        price = apply_sale_discount(base, sale)
        price_text = f"<b>{price}</b> 🪙 ~~{base}~~" if sale else f"<b>{base}</b> 🪙"
        text += (
            f"{cfg['name']} — {price_text}\n"
            f"   Карточек: {cfg['min']}–{cfg['max']} | В наличии: {owned}\n"
        )
        builder.button(text=f"Купить {cfg['name']} ({price})", callback_data=f"market:buyset:{key}")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("market:buyset:"))
async def cb_market_buyset(callback: CallbackQuery):
    uid = callback.from_user.id
    key = callback.data.split(":")[2]
    sale = await get_active_sale('sets')
    base = await get_set_price(uid, key)
    price = apply_sale_discount(base, sale)
    if not await spend_tokens(uid, price):
        await callback.answer("❌ Не хватает токенов", show_alert=True)
        return
    await add_set(uid, key)
    await callback.answer(f"✅ Куплено: {SETS[key]['name']}")
    await show_sets(callback, uid)


@router.callback_query(F.data.startswith("market:openset:"))
async def cb_market_openset(callback: CallbackQuery):
    uid = callback.from_user.id
    key = callback.data.split(":")[2]
    cfg = SETS[key]
    if not await spend_set(uid, key):
        await callback.answer("❌ У тебя нет этого набора", show_alert=True)
        return
    cards = await draw_set(key)
    if not cards:
        await add_set(uid, key)
        await callback.answer("❌ В базе нет карточек подходящей редкости", show_alert=True)
        return
    await increment_sets_opened(uid)
    total_tokens = 0
    lines = []
    media = []
    for i, card in enumerate(cards, 1):
        cid, artist, artwork, image_url, rarity, _ = card
        await add_card_to_user(uid, cid)
        price = CARD_PRICES.get(rarity, 0)
        price = await multiply_tokens_by_premium(uid, price)
        total_tokens += price
        rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"
        safe_art = html.escape(artwork)
        safe_artist = html.escape(artist)
        lines.append(f"{i}. {rd} <b>{safe_art}</b> — {safe_artist} (+{price} 🪙)")
        media.append(InputMediaPhoto(
            media=image_url,
            caption=f"<b>{safe_art}</b>\n{rd}\n🪙 +{price}",
            parse_mode="HTML"
        ))
    await add_tokens(uid, total_tokens)
    await complete_daily_task(uid, 'open_set_today')
    summary = (
        f"🎁 <b>{cfg['name']}</b> — получено {len(cards)} карточек\n\n"
        + "\n".join(lines)
        + f"\n\n🪙 Всего токенов: <b>+{total_tokens}</b>"
    )
    if len(media) == 1:
        await callback.message.answer_photo(
            photo=media[0].media,
            caption=f"🎁 <b>{cfg['name']}</b>\n\n" + "\n".join(lines) + f"\n\n🪙 +{total_tokens} токенов",
            parse_mode="HTML"
        )
    elif len(media) <= 10:
        await callback.message.answer_media_group(media=media)
        await callback.message.answer(summary, parse_mode="HTML")
    else:
        for i in range(0, len(media), 10):
            await callback.message.answer_media_group(media=media[i:i + 10])
        await callback.message.answer(summary, parse_mode="HTML")
    unlocked = await check_achievements(uid)
    if unlocked:
        names = ", ".join(ACHIEVEMENTS[k]['name'] for k in unlocked)
        await callback.message.answer(f"🏆 <b>Новое достижение:</b> {names}", parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "market:cases")
async def cb_market_cases(callback: CallbackQuery):
    await show_cases(callback, callback.from_user.id)
    await callback.answer()


async def show_cases(callback: CallbackQuery, uid: int):
    sale = await get_active_sale('cases')
    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    text = f"📦 <b>Кейсы</b>\n🪙 Баланс: <b>{tokens}</b>\n"
    if sale:
        text += f"\n⚡ <b>РАСПРОДАЖА: {sale['name']} (-{sale['discount']}%)</b>\n⏰ До: {sale['ends_at'][:16]}\n\n"
    else:
        text += "\n"
    builder = InlineKeyboardBuilder()
    for key, cfg in CASES.items():
        owned = await get_case_count(uid, key)
        price = apply_sale_discount(cfg['price'], sale)
        price_text = f"<b>{price}</b> 🪙 ~~{cfg['price']}~~" if sale else f"<b>{cfg['price']}</b> 🪙"
        text += f"{cfg['name']} — {price_text}\n   В наличии: {owned}\n"
        builder.button(text=f"Купить {cfg['name']} ({price})", callback_data=f"market:buycase:{key}")
        if owned > 0:
            builder.button(text=f"Открыть {cfg['name']} ({owned})", callback_data=f"market:opencase:{key}")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("market:buycase:"))
async def cb_market_buycase(callback: CallbackQuery):
    uid = callback.from_user.id
    key = callback.data.split(":")[2]
    cfg = CASES[key]
    sale = await get_active_sale('cases')
    price = apply_sale_discount(cfg['price'], sale)
    if not await spend_tokens(uid, price):
        await callback.answer("❌ Не хватает токенов", show_alert=True)
        return
    await add_case(uid, key)
    await callback.answer(f"✅ Куплено: {cfg['name']}")
    await show_cases(callback, uid)


async def roll_case(uid: int, key: str):
    cfg = CASES[key]
    lines = []
    refund_total = 0
    for drop in cfg['drops']:
        kind = drop[0]
        if kind == 'propusk':
            n = random.randint(drop[1], drop[2])
            if n > 0:
                await add_item_many(uid, 'propusk', n)
                lines.append(f"⚡ Пропуск ×{n}")
        elif kind == 'set':
            skey, a, b = drop[1], drop[2], drop[3]
            n = random.randint(a, b)
            if n > 0:
                await add_set_many(uid, skey, n)
                lines.append(f"{SETS[skey]['name']} ×{n}")
        elif kind == 'chance_set':
            skey, prob = drop[1], drop[2]
            if random.random() < prob:
                await add_set_many(uid, skey, 1)
                lines.append(f"{SETS[skey]['name']} ×1")
        elif kind == 'limited':
            item, prob = drop[1], drop[2]
            if random.random() < prob:
                owned = await get_item_count(uid, item)
                limit = ITEM_LIMITS[item]
                if limit is not None and owned >= limit:
                    refund = ITEM_PRICES[item] // 2
                    refund_total += refund
                    await add_tokens(uid, refund)
                    lines.append(f"{ITEM_NAMES[item]} (уже есть → +{refund} 🪙)")
                else:
                    await add_item(uid, item)
                    lines.append(f"{ITEM_NAMES[item]} ×1")
    if not lines:
        lines.append("— пусто —")
    return lines, refund_total


@router.callback_query(F.data.startswith("market:opencase:"))
async def cb_market_opencase(callback: CallbackQuery):
    uid = callback.from_user.id
    key = callback.data.split(":")[2]
    cfg = CASES[key]
    if not await spend_case(uid, key):
        await callback.answer("❌ У тебя нет этого кейса", show_alert=True)
        return
    lines, refund_total = await roll_case(uid, key)
    text = f"📦 <b>{cfg['name']}</b> открыт!\n\n" + "\n".join(lines)
    if refund_total:
        text += f"\n\n💰 Возврат за дубликаты: <b>+{refund_total}</b> 🪙"
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()
    await show_cases(callback, uid)


@router.callback_query(F.data == "market:inv")
async def cb_market_inv(callback: CallbackQuery):
    uid = callback.from_user.id
    state = await get_market_state(uid)
    tokens, propusk, timer, golden, package = state if state else (0, 0, 0, 0, 0)
    cd = await get_effective_cooldown(uid)
    text = (
        f"🎒 <b>Инвентарь</b>\n\n"
        f"🪙 Токены: <b>{tokens}</b>\n"
        f"⚡ Пропуск: <b>{propusk}</b> шт\n"
        f"⏱️ Таймер (−30 мин): {'✅' if timer else '—'}\n"
        f"⏳ Золотой таймер (−2 ч): {'✅' if golden else '—'}\n"
        f"📦 Пакет (+1 карта): <b>{package}/2</b>\n\n"
        f"⏳ Кулдаун: <b>{fmt_cd(cd)}</b>\n"
        f"🎴 Карточек за /collect: <b>{1 + package}</b>\n\n"
        f"🎁 <b>Наборы:</b>\n"
    )
    builder = InlineKeyboardBuilder()
    has_sets = False
    for key, cfg in SETS.items():
        owned = await get_set_count(uid, key)
        if owned > 0:
            has_sets = True
            text += f"{cfg['name']}: <b>{owned}</b>\n"
            builder.button(text=f"Открыть {cfg['name']} ({owned})", callback_data=f"market:openset:{key}")
    if not has_sets:
        text += "— пусто —\n"
    text += "\n📦 <b>Кейсы:</b>\n"
    has_cases = False
    for key, cfg in CASES.items():
        owned = await get_case_count(uid, key)
        if owned > 0:
            has_cases = True
            text += f"{cfg['name']}: <b>{owned}</b>\n"
            builder.button(text=f"Открыть {cfg['name']} ({owned})", callback_data=f"market:opencase:{key}")
    if not has_cases:
        text += "— пусто —\n"
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()