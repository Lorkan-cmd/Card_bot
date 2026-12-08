from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_active_lottery, get_all_lotteries, create_lottery,
    buy_lottery_ticket, get_user_lottery_tickets, get_total_lottery_tickets,
    get_lottery_buyers, finalize_lottery, delete_lottery,
    get_finished_lotteries_to_finalize, PROMO_REWARD_TYPES
)

router = Router()

LOTTERY_PRIZE_TYPES = {
    'tokens': '💰 Токены',
    'propusk': '⚡ Пропуски',
    'package': '📦 Пакеты',
    'set_budget': '🟤 Бюджетный набор',
    'set_standard': '⚪ Стандартный набор',
    'set_premium': '🔵 Премиум набор',
    'set_collection': '🟣 Коллекционный набор',
    'set_unique': '🟡 Уникальный набор',
    'premium_1': '💎 Премиум ур.1',
    'premium_2': '💎 Премиум ур.2',
    'premium_3': '💎 Премиум ур.3',
}


class LotteryCreateState(StatesGroup):
    name = State()
    ticket_price = State()
    duration_hours = State()
    prize_type = State()
    prize_value = State()


@router.message(Command("lottery"))
@router.message(F.text.lower().in_(["лотерея", "🎟️ лотерея"]))
async def cmd_lottery(message: Message):
    await show_lottery(message, message.from_user.id)


async def show_lottery(target, uid: int):
    lottery = await get_active_lottery()

    if not lottery:
        text = "🎟️ <b>Лотерея</b>\n\nСейчас нет активных лотерей.\nСледи за анонсами!"
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ В меню", callback_data="market:menu")
        builder.adjust(1)
    else:
        lid, name, price, draw_at, status, ptype, pvalue, pdetail = lottery
        user_tickets = await get_user_lottery_tickets(lid, uid)
        total_tickets = await get_total_lottery_tickets(lid)
        prize_name = LOTTERY_PRIZE_TYPES.get(ptype, ptype)

        text = f"🎟️ <b>Лотерея: {name}</b>\n\n"
        text += f"🎁 <b>Приз:</b> {prize_name} ({pvalue})\n"
        text += f"🎟️ <b>Цена билета:</b> {price} 🪙\n"
        text += f"🕐 <b>Розыгрыш:</b> {draw_at[:16]}\n"
        text += f"📊 <b>Всего билетов:</b> {total_tickets}\n\n"
        text += f"🎟️ <b>Твои билеты:</b> {user_tickets}\n\n"
        text += f"💡 Чем больше билетов — тем выше шанс выиграть!\n"

        builder = InlineKeyboardBuilder()
        builder.button(text="🎟️ Купить 1 билет", callback_data=f"lottery:buy:1")
        builder.button(text="🎟️ Купить 5 билетов", callback_data=f"lottery:buy:5")
        builder.button(text="🎟️ Купить 10 билетов", callback_data=f"lottery:buy:10")
        builder.button(text="🔄 Обновить", callback_data="lottery:refresh")
        builder.button(text="⬅️ В меню", callback_data="market:menu")
        builder.adjust(2, 1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "lottery:refresh")
async def cb_lottery_refresh(callback: CallbackQuery):
    await show_lottery(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("lottery:buy:"))
async def cb_lottery_buy(callback: CallbackQuery):
    quantity = int(callback.data.split(":")[2])
    lottery = await get_active_lottery()
    if not lottery:
        await callback.answer("❌ Лотерея не найдена", show_alert=True)
        return

    lid, name, price, draw_at, status, ptype, pvalue, pdetail = lottery
    total_price = price * quantity

    from database.db import get_market_state
    state = await get_market_state(callback.from_user.id)
    balance = state[0] if state else 0
    if balance < total_price:
        await callback.answer(f"❌ Не хватает токенов (нужно {total_price})", show_alert=True)
        return

    result = await buy_lottery_ticket(lid, callback.from_user.id, quantity)
    if result == 'ok':
        await callback.answer(f"✅ Куплено {quantity} билет(ов)!")
    else:
        await callback.answer("❌ Ошибка покупки", show_alert=True)

    await show_lottery(callback, callback.from_user.id)


# === Админ ===

@router.callback_query(F.data == "admin:lottery")
async def cb_admin_lottery(callback: CallbackQuery):
    lotteries = await get_all_lotteries()
    text = "🎟️ <b>Лотереи</b>\n\n"
    builder = InlineKeyboardBuilder()

    if not lotteries:
        text += "— лотерей нет —\n"
    else:
        for lid, name, price, draw_at, status, ptype, pvalue in lotteries:
            status_icon = {'active': '🟢', 'finished': '✅', 'no_buyers': '⚫'}.get(status, '⚪')
            prize_name = LOTTERY_PRIZE_TYPES.get(ptype, ptype)
            text += f"{status_icon} <b>{name}</b>\n"
            text += f"   Приз: {prize_name} ({pvalue}) | Билет: {price} 🪙\n"
            text += f"   Розыгрыш: {draw_at[:10]}\n\n"
            builder.button(text=f"🗑️ {name[:20]}", callback_data=f"admin:lottery_delete:{lid}")

    builder.button(text="➕ Создать лотерею", callback_data="admin:lottery_create")
    builder.button(text="⬅️ Назад", callback_data="admin:events")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin:lottery_create")
async def cb_lottery_create(callback: CallbackQuery, state: FSMContext):
    await state.set_state(LotteryCreateState.name)
    await callback.message.answer("🎟️ Введи название лотереи:")
    await callback.answer()


@router.message(LotteryCreateState.name, F.text)
async def process_lottery_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(LotteryCreateState.ticket_price)
    await message.answer("💰 Введи цену одного билета в токенах:")


@router.message(LotteryCreateState.ticket_price, F.text.isdigit())
async def process_lottery_price(message: Message, state: FSMContext):
    price = int(message.text.strip())
    if price < 1:
        await message.answer("❌ Цена должна быть больше 0:")
        return
    await state.update_data(ticket_price=price)
    await state.set_state(LotteryCreateState.duration_hours)
    await message.answer("⏰ Введи время до розыгрыша в часах:")


@router.message(LotteryCreateState.duration_hours, F.text.isdigit())
async def process_lottery_duration(message: Message, state: FSMContext):
    hours = int(message.text.strip())
    if hours < 1:
        await message.answer("❌ Минимум 1 час:")
        return
    await state.update_data(duration_hours=hours)
    await state.set_state(LotteryCreateState.prize_type)

    builder = InlineKeyboardBuilder()
    for key, name in LOTTERY_PRIZE_TYPES.items():
        builder.button(text=name, callback_data=f"admin:lottery_prize:{key}")
    builder.adjust(2)
    await message.answer("🎁 Выбери тип приза:", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("admin:lottery_prize:"))
async def cb_lottery_prize(callback: CallbackQuery, state: FSMContext):
    prize_type = callback.data.split(":")[2]
    await state.update_data(prize_type=prize_type)
    await state.set_state(LotteryCreateState.prize_value)
    await callback.message.answer("🔢 Введи количество/размер приза:")
    await callback.answer()


@router.message(LotteryCreateState.prize_value, F.text.isdigit())
async def process_lottery_prize_value(message: Message, state: FSMContext):
    prize_value = int(message.text.strip())
    if prize_value < 1:
        await message.answer("❌ Значение должно быть больше 0:")
        return

    data = await state.get_data()
    await state.clear()

    draw_at = (datetime.now() + timedelta(hours=data['duration_hours'])).isoformat()
    prize_name = LOTTERY_PRIZE_TYPES.get(data['prize_type'], data['prize_type'])

    lid = await create_lottery(
        data['name'], data['ticket_price'], draw_at,
        data['prize_type'], prize_value, f"{prize_name} ({prize_value})"
    )

    await message.answer(
        f"✅ <b>Лотерея создана!</b>\n\n"
        f"🎟️ Название: {data['name']}\n"
        f"💰 Цена билета: {data['ticket_price']} 🪙\n"
        f"🎁 Приз: {prize_name} ({prize_value})\n"
        f"🕐 Розыгрыш: {draw_at[:16]}",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:lottery_delete:"))
async def cb_lottery_delete(callback: CallbackQuery):
    lid = int(callback.data.split(":")[2])
    await delete_lottery(lid)
    await callback.answer("✅ Лотерея удалена")
    await cb_admin_lottery(callback)