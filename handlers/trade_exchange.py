import html
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_user_sellable_cards, create_trade, get_pending_trades_for_user,
    accept_trade, decline_trade, cancel_trade, get_user_trades_sent,
    get_user_by_username, get_card_by_id
)
from config import RARITY_EMOJI, RARITY_NAMES

router = Router()
LIMIT = 10


class TradeState(StatesGroup):
    my_card = State()
    receiver_username = State()
    receiver_card = State()


def rd(rarity):
    return f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"


@router.callback_query(F.data == "exchange:hub")
async def cb_exchange_hub(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Предложить обмен", callback_data="exchange:offer")
    builder.button(text="📥 Входящие предложения", callback_data="exchange:incoming")
    builder.button(text="📤 Мои предложения", callback_data="exchange:outgoing")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(
        "🔄 <b>Обмены</b>\n\n"
        "Обменивайся карточками с другими игроками.\n"
        "Предложения действуют бессрочно.",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "exchange:offer")
async def cb_exchange_offer(callback: CallbackQuery, state: FSMContext):
    await show_my_cards(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("exchange:my_cards_page:"))
async def cb_my_cards_page(callback: CallbackQuery, state: FSMContext):
    page = int(callback.data.split(":")[2])
    await show_my_cards(callback, callback.from_user.id, page)
    await callback.answer()


async def show_my_cards(callback: CallbackQuery, uid: int, page: int):
    cards = await get_user_sellable_cards(uid, page * LIMIT, LIMIT)
    text = f"📤 <b>Выбери свою карточку для обмена</b> (стр. {page + 1})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— у тебя нет карточек —\n"
    for cid, artist, artwork, rarity, count in cards[page * LIMIT:(page + 1) * LIMIT]:
        text += f"{rd(rarity)} <b>{html.escape(artwork)}</b> ×{count}\n"
        builder.button(text=f"Выбрать {artwork[:20]}", callback_data=f"exchange:pick_my:{cid}")
    if len(cards) > (page + 1) * LIMIT:
        builder.button(text="➡️ Дальше", callback_data=f"exchange:my_cards_page:{page + 1}")
    if page > 0:
        builder.button(text="⬅️ Назад", callback_data=f"exchange:my_cards_page:{page - 1}")
    builder.button(text="⬅️ Отмена", callback_data="exchange:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("exchange:pick_my:"))
async def cb_pick_my(callback: CallbackQuery, state: FSMContext):
    cid = int(callback.data.split(":")[2])
    await state.update_data(my_card_id=cid)
    await state.set_state(TradeState.receiver_username)
    await callback.message.answer("👤 Введи @username игрока, которому хочешь предложить обмен:")
    await callback.answer()


@router.message(TradeState.receiver_username, F.text)
async def process_receiver_username(message: Message, state: FSMContext):
    username = message.text.strip().lstrip('@')
    user = await get_user_by_username(username)
    if not user:
        await message.answer("❌ Пользователь не найден. Введи @username:")
        return
    await state.update_data(receiver_id=user[0], receiver_username=username)
    await state.set_state(TradeState.receiver_card)
    await message.answer(f"✅ Пользователь найден: {user[2]} (@{username})\nТеперь выбери карточку из его коллекции:")
    await show_receiver_cards(message, user[0], 0)


async def show_receiver_cards(message: Message, receiver_id: int, page: int):
    cards = await get_user_sellable_cards(receiver_id, page * LIMIT, LIMIT)
    text = f"📋 <b>Карточки игрока</b> (стр. {page + 1})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— у игрока нет карточек —\n"
    for cid, artist, artwork, rarity, count in cards[page * LIMIT:(page + 1) * LIMIT]:
        text += f"{rd(rarity)} <b>{html.escape(artwork)}</b> ×{count}\n"
        builder.button(text=f"Выбрать {artwork[:20]}", callback_data=f"exchange:pick_receiver:{cid}")
    if len(cards) > (page + 1) * LIMIT:
        builder.button(text="➡️ Дальше", callback_data=f"exchange:receiver_page:{page + 1}")
    if page > 0:
        builder.button(text="⬅️ Назад", callback_data=f"exchange:receiver_page:{page - 1}")
    await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("exchange:receiver_page:"))
async def cb_receiver_page(callback: CallbackQuery, state: FSMContext):
    page = int(callback.data.split(":")[2])
    data = await state.get_data()
    receiver_id = data['receiver_id']
    await show_receiver_cards(callback.message, receiver_id, page)
    await callback.answer()


@router.callback_query(F.data.startswith("exchange:pick_receiver:"))
async def cb_pick_receiver(callback: CallbackQuery, state: FSMContext):
    receiver_card_id = int(callback.data.split(":")[2])
    data = await state.get_data()
    my_card_id = data['my_card_id']
    receiver_id = data['receiver_id']

    result = await create_trade(callback.from_user.id, receiver_id, my_card_id, receiver_card_id)
    if result == 'ok':
        await callback.message.answer("✅ Предложение обмена отправлено!")
        # Уведомление получателю
        try:
            await callback.message.bot.send_message(
                receiver_id,
                f"🔄 <b>Новое предложение обмена!</b>\n\n"
                f"Игрок @{callback.from_user.username or callback.from_user.id} предлагает обмен.\n"
                f"Открой раздел 'Обмены' → 'Входящие предложения'",
                parse_mode="HTML"
            )
        except Exception:
            pass
    elif result == 'sender_card_busy':
        await callback.message.answer("❌ Твоя карточка уже в активном обмене")
    elif result == 'receiver_card_busy':
        await callback.message.answer("❌ Карточка получателя уже в активном обмене")

    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "exchange:incoming")
async def cb_exchange_incoming(callback: CallbackQuery):
    await show_incoming(callback, callback.from_user.id)
    await callback.answer()


async def show_incoming(callback: CallbackQuery, uid: int):
    trades = await get_pending_trades_for_user(uid)
    text = "📥 <b>Входящие предложения</b>\n\n"
    builder = InlineKeyboardBuilder()
    if not trades:
        text += "— предложений нет —\n"
    for trade_id, sender_id, receiver_id, sender_card_id, receiver_card_id, sender_uname, sender_fname, receiver_uname, receiver_fname, sender_card_name, sender_card_rarity, receiver_card_name, receiver_card_rarity in trades:
        text += f"🔄 От @{sender_uname or sender_fname or sender_id}:\n"
        text += f"   {rd(sender_card_rarity)} {html.escape(sender_card_name or 'удалена')}\n"
        text += f"   на\n"
        text += f"   {rd(receiver_card_rarity)} {html.escape(receiver_card_name or 'удалена')}\n\n"
        builder.button(text=f"✅ Принять #{trade_id}", callback_data=f"exchange:accept:{trade_id}")
        builder.button(text=f"❌ Отклонить #{trade_id}", callback_data=f"exchange:decline:{trade_id}")
    builder.button(text="⬅️ Назад", callback_data="exchange:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("exchange:accept:"))
async def cb_accept(callback: CallbackQuery):
    trade_id = int(callback.data.split(":")[2])
    result = await accept_trade(trade_id, callback.from_user.id)
    if result == 'ok':
        await callback.message.answer("✅ Обмен завершён!")
    elif result == 'not_found':
        await callback.answer("❌ Предложение не найдено", show_alert=True)
    elif result == 'not_receiver':
        await callback.answer("❌ Ты не получатель", show_alert=True)
    elif result == 'sender_card_missing':
        await callback.answer("❌ Карточка отправителя уже не доступна", show_alert=True)
    elif result == 'receiver_card_missing':
        await callback.answer("❌ Твоя карточка уже не доступна", show_alert=True)
    await show_incoming(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("exchange:decline:"))
async def cb_decline(callback: CallbackQuery):
    trade_id = int(callback.data.split(":")[2])
    result = await decline_trade(trade_id, callback.from_user.id)
    if result == 'ok':
        await callback.answer("❌ Предложение отклонено")
    else:
        await callback.answer("❌ Ошибка", show_alert=True)
    await show_incoming(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "exchange:outgoing")
async def cb_exchange_outgoing(callback: CallbackQuery):
    await show_outgoing(callback, callback.from_user.id)
    await callback.answer()


async def show_outgoing(callback: CallbackQuery, uid: int):
    trades = await get_user_trades_sent(uid)
    text = "📤 <b>Мои предложения</b>\n\n"
    builder = InlineKeyboardBuilder()
    if not trades:
        text += "— предложений нет —\n"
    for trade_id, receiver_id, sender_card_id, receiver_card_id, status, receiver_uname, receiver_fname, sender_card_name, sender_card_rarity, receiver_card_name, receiver_card_rarity in trades:
        text += f"🔄 К @{receiver_uname or receiver_fname or receiver_id}:\n"
        text += f"   {rd(sender_card_rarity)} {html.escape(sender_card_name or 'удалена')}\n"
        text += f"   на\n"
        text += f"   {rd(receiver_card_rarity)} {html.escape(receiver_card_name or 'удалена')}\n\n"
        builder.button(text=f"❌ Отменить #{trade_id}", callback_data=f"exchange:cancel:{trade_id}")
    builder.button(text="⬅️ Назад", callback_data="exchange:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("exchange:cancel:"))
async def cb_cancel(callback: CallbackQuery):
    trade_id = int(callback.data.split(":")[2])
    result = await cancel_trade(trade_id, callback.from_user.id)
    if result == 'ok':
        await callback.answer("✅ Предложение отменено")
    else:
        await callback.answer("❌ Ошибка", show_alert=True)
    await show_outgoing(callback, callback.from_user.id)
    await callback.answer()