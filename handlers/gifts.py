import json
import aiosqlite
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    can_send_gift, get_gift_cooldown, create_gift, get_pending_gifts_for_user,
    accept_gift, decline_gift, get_user_by_username, get_item_count, get_set_count,
    get_market_state, spend_tokens, DATABASE_PATH
)
from config import ITEM_NAMES, SETS, ITEM_PRICES, ITEM_LIMITS

router = Router()


class GiftState(StatesGroup):
    receiver = State()
    choose_item = State()
    item_count = State()
    tokens = State()
    message = State()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


@router.message(Command("gifts"))
@router.message(F.text.lower().in_(["подарки", "🎁 подарки"]))
async def cmd_gifts(message: Message):
    await show_gifts_hub(message, message.from_user.id)


async def show_gifts_hub(target, uid: int):
    text = "🎁 <b>Подарки</b>\n\nОтправляй подарки друзьям!"
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Отправить подарок", callback_data="gift:send")
    builder.button(text="📥 Входящие подарки", callback_data="gift:incoming")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "gift:hub")
async def cb_gift_hub(callback: CallbackQuery):
    await show_gifts_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "gift:send")
async def cb_gift_send(callback: CallbackQuery, state: FSMContext):
    if not await can_send_gift(callback.from_user.id):
        cooldown = await get_gift_cooldown(callback.from_user.id)
        await callback.answer(f"⏳ Кулдаун: {fmt_cd(cooldown)}", show_alert=True)
        return
    await state.clear()
    await state.set_state(GiftState.receiver)
    await callback.message.answer("👤 Введи @username получателя:")
    await callback.answer()


@router.message(GiftState.receiver, F.text)
async def process_receiver(message: Message, state: FSMContext):
    username = message.text.strip().lstrip('@')
    user = await get_user_by_username(username)
    if not user:
        await message.answer("❌ Пользователь не найден. Введи @username:")
        return
    if user[0] == message.from_user.id:
        await message.answer("❌ Нельзя отправить подарок самому себе.")
        return
    await state.update_data(receiver_id=user[0], receiver_username=username, items={}, tokens=0, message="")
    await state.set_state(GiftState.choose_item)
    await show_item_chooser(message, message.from_user.id)


async def show_item_chooser(target, uid: int):
    """Показать инвентарь с кнопками для выбора предмета"""
    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    propusk = state[1] if state else 0
    timer = state[2] if state else 0
    golden = state[3] if state else 0
    package = state[4] if state else 0

    text = (
        "📦 <b>Что положить в подарок?</b>\n\n"
        f"💰 Токены: <b>{tokens}</b>\n"
        f"⚡ Пропуски: <b>{propusk}</b>\n"
        f"⏱️ Таймер: {'✅' if timer else '—'}\n"
        f"⏳ Золотой таймер: {'✅' if golden else '—'}\n"
        f"📦 Пакеты: <b>{package}/2</b>\n\n"
        f"🎁 <b>Наборы:</b>\n"
    )
    for key, cfg in SETS.items():
        owned = await get_set_count(uid, key)
        text += f"  {cfg['name']}: <b>{owned}</b>\n"

    builder = InlineKeyboardBuilder()
    # Предметы магазина
    if propusk > 0:
        builder.button(text=f"⚡ Пропуски ({propusk})", callback_data="gift:pick:propusk")
    if timer:
        builder.button(text="⏱️ Таймер", callback_data="gift:pick:timer")
    if golden:
        builder.button(text="⏳ Золотой таймер", callback_data="gift:pick:golden_timer")
    if package > 0:
        builder.button(text=f"📦 Пакеты ({package})", callback_data="gift:pick:package")
    # Наборы
    for key, cfg in SETS.items():
        owned = await get_set_count(uid, key)
        if owned > 0:
            builder.button(text=f"{cfg['name']} ({owned})", callback_data=f"gift:pick:set_{key}")
    # Токены
    if tokens > 0:
        builder.button(text=f"💰 Токены ({tokens})", callback_data="gift:pick:tokens")

    # Кнопка готово
    builder.button(text="✅ Готово, перейти к сообщению", callback_data="gift:done")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("gift:pick:"))
async def cb_pick_item(callback: CallbackQuery, state: FSMContext):
    item = callback.data.split(":")[2]
    await state.update_data(current_item=item)
    await state.set_state(GiftState.item_count)

    # Узнать количество
    uid = callback.from_user.id
    if item == 'tokens':
        s = await get_market_state(uid)
        max_count = s[0] if s else 0
        name = "💰 Токенов"
    elif item == 'propusk':
        max_count = await get_item_count(uid, 'propusk')
        name = "⚡ Пропусков"
    elif item == 'package':
        max_count = await get_item_count(uid, 'package')
        name = "📦 Пакетов"
    elif item == 'timer':
        max_count = 1 if await get_item_count(uid, 'timer') else 0
        name = "⏱️ Таймер"
    elif item == 'golden_timer':
        max_count = 1 if await get_item_count(uid, 'golden_timer') else 0
        name = "⏳ Золотой таймер"
    elif item.startswith('set_'):
        max_count = await get_set_count(uid, item[4:])
        name = f"{SETS[item[4:]]['name']}"
    else:
        max_count = 0
        name = item

    await callback.message.answer(
        f"📦 <b>{name}</b>\nУ тебя: <b>{max_count}</b>\n\n"
        f"Введи количество (1–{max_count}):",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(GiftState.item_count, F.text.isdigit())
async def process_item_count(message: Message, state: FSMContext):
    count = int(message.text.strip())
    data = await state.get_data()
    item = data.get('current_item')
    items = dict(data.get('items', {}))

    # Проверка количества
    uid = message.from_user.id
    if item == 'tokens':
        s = await get_market_state(uid)
        max_count = s[0] if s else 0
    elif item in ('propusk', 'package'):
        max_count = await get_item_count(uid, item)
    elif item in ('timer', 'golden_timer'):
        max_count = 1 if await get_item_count(uid, item) else 0
    elif item.startswith('set_'):
        max_count = await get_set_count(uid, item[4:])
    else:
        max_count = 0

    if count < 1 or count > max_count:
        await message.answer(f"❌ Введи число от 1 до {max_count}:")
        return

    # Добавить в подарок
    items[item] = items.get(item, 0) + count
    await state.update_data(items=items, current_item=None)
    await state.set_state(GiftState.choose_item)
    await message.answer(f"✅ Добавлено: {count} × {ITEM_NAMES.get(item, item)}")
    await show_item_chooser(message, uid)


@router.message(GiftState.item_count)
async def process_item_count_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.callback_query(F.data == "gift:done")
async def cb_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    items = data.get('items', {})
    if not items:
        await callback.answer("❌ Сначала добавь хотя бы один предмет", show_alert=True)
        return
    await state.set_state(GiftState.tokens)
    await callback.message.answer("💰 Сколько токенов добавить? (0 если не нужно):")
    await callback.answer()


@router.message(GiftState.tokens, F.text.isdigit())
async def process_tokens(message: Message, state: FSMContext):
    tokens = int(message.text.strip())
    uid = message.from_user.id

    # Проверка баланса
    s = await get_market_state(uid)
    balance = s[0] if s else 0
    if tokens > balance:
        await message.answer(f"❌ У тебя только {balance} токенов. Введи меньше:")
        return

    await state.update_data(tokens=tokens)
    await state.set_state(GiftState.message)
    await message.answer("💌 Введи сообщение для получателя (или 'пропустить'):")


@router.message(GiftState.tokens)
async def process_tokens_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.message(GiftState.message, F.text.lower() == "пропустить")
async def skip_message(message: Message, state: FSMContext):
    await state.update_data(message="")
    await finalize_gift(message, state)


@router.message(GiftState.message, F.text)
async def process_message(message: Message, state: FSMContext):
    await state.update_data(message=message.text)
    await finalize_gift(message, state)


async def finalize_gift(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()

    receiver_id = data['receiver_id']
    items = data.get('items', {})
    tokens = data.get('tokens', 0)
    msg = data.get('message', '')
    sender_id = message.from_user.id

    # Финальная проверка баланса токенов
    s = await get_market_state(sender_id)
    balance = s[0] if s else 0
    if tokens > balance:
        await message.answer(f"❌ Не хватает токенов (у тебя {balance}).")
        return

    # Списать предметы
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for item, count in items.items():
            if item == 'tokens':
                await db.execute("UPDATE users SET tokens = tokens - ? WHERE user_id = ?", (count, sender_id))
            elif item == 'propusk':
                await db.execute("UPDATE users SET propusk_count = propusk_count - ? WHERE user_id = ?",
                                 (count, sender_id))
            elif item == 'package':
                await db.execute("UPDATE users SET package_count = package_count - ? WHERE user_id = ?",
                                 (count, sender_id))
            elif item == 'timer':
                await db.execute("UPDATE users SET has_timer = 0 WHERE user_id = ?", (sender_id,))
            elif item == 'golden_timer':
                await db.execute("UPDATE users SET has_golden_timer = 0 WHERE user_id = ?", (sender_id,))
            elif item.startswith('set_'):
                await db.execute(f"UPDATE users SET {item} = {item} - ? WHERE user_id = ?", (count, sender_id))
        await db.commit()

    gift_id = await create_gift(sender_id, receiver_id, items, tokens, msg)

    await message.answer(f"✅ Подарок #{gift_id} отправлен!")

    # Уведомление получателю
    try:
        await message.bot.send_message(
            receiver_id,
            f"🎁 <b>Тебе подарок!</b>\n\n"
            f"От @{message.from_user.username or sender_id}\n"
            f"Открой раздел 'Подарки' → 'Входящие подарки'",
            parse_mode="HTML"
        )
    except Exception:
        pass


@router.callback_query(F.data == "gift:incoming")
async def cb_gift_incoming(callback: CallbackQuery):
    await show_incoming(callback, callback.from_user.id)
    await callback.answer()


async def show_incoming(callback: CallbackQuery, uid: int):
    gifts = await get_pending_gifts_for_user(uid)
    text = "📥 <b>Входящие подарки</b>\n\n"
    builder = InlineKeyboardBuilder()

    if not gifts:
        text += "— подарков нет —\n"
    else:
        for gid, sender_id, items, tokens, msg, created, uname, fname in gifts:
            sender_name = f"@{uname}" if uname else (fname or f"#{sender_id}")
            text += f"🎁 От {sender_name}\n"
            if items:
                for item, count in items.items():
                    if item == 'tokens':
                        text += f"   💰 {count} токенов\n"
                    elif item in ITEM_NAMES:
                        text += f"   {ITEM_NAMES[item]} ×{count}\n"
                    elif item in ('timer', 'golden_timer'):
                        text += f"   {ITEM_NAMES.get(item, item)} ×1\n"
                    elif item in ('set_budget', 'set_standard', 'set_premium', 'set_collection', 'set_unique'):
                        text += f"   {SETS[item[4:]]['name']} ×{count}\n"
            if tokens > 0:
                text += f"   💰 {tokens} токенов\n"
            if msg:
                text += f"   💌 {msg}\n"
            text += f"   📅 {created[:10]}\n\n"
            builder.button(text=f"✅ Принять #{gid}", callback_data=f"gift:accept:{gid}")
            builder.button(text=f"❌ Отклонить #{gid}", callback_data=f"gift:decline:{gid}")

    builder.button(text="⬅️ Назад", callback_data="gift:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("gift:accept:"))
async def cb_gift_accept(callback: CallbackQuery):
    gift_id = int(callback.data.split(":")[2])
    result = await accept_gift(gift_id, callback.from_user.id)

    if result['success']:
        await callback.answer("✅ Подарок принят!")
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute("SELECT sender_id FROM gifts WHERE gift_id = ?", (gift_id,)) as cur:
                row = await cur.fetchone()
                if row:
                    try:
                        await callback.message.bot.send_message(row[0], "🎉 Твой подарок принят!")
                    except Exception:
                        pass
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

    await show_incoming(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("gift:decline:"))
async def cb_gift_decline(callback: CallbackQuery):
    gift_id = int(callback.data.split(":")[2])
    ok = await decline_gift(gift_id, callback.from_user.id)

    if ok:
        await callback.answer("❌ Подарок отклонён")
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute("SELECT sender_id FROM gifts WHERE gift_id = ?", (gift_id,)) as cur:
                row = await cur.fetchone()
                if row:
                    try:
                        await callback.message.bot.send_message(row[0], "❌ Твой подарок отклонён.")
                    except Exception:
                        pass
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

    await show_incoming(callback, callback.from_user.id)
    await callback.answer()

