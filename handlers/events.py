from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_active_seasonal_events, get_all_seasonal_events, create_seasonal_event,
    toggle_seasonal_event, delete_seasonal_event,
    get_active_sale, get_all_sales, create_sale, delete_sale, apply_sale_discount,
    get_card_by_id, get_cards_list, get_total_cards_count
)
from config import ITEM_NAMES, ITEM_PRICES, SETS, CASES, RARITY_EMOJI, RARITY_NAMES

router = Router()


class SeasonalEventState(StatesGroup):
    name = State()
    card_id = State()
    chance = State()
    duration_hours = State()


class SaleState(StatesGroup):
    name = State()
    discount = State()
    duration_hours = State()


# === Главное меню ивентов ===

@router.callback_query(F.data == "admin:events")
async def cb_admin_events(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="🎄 Сезонные карточки", callback_data="admin:events_seasonal")
    builder.button(text="⚡ Распродажи", callback_data="admin:events_sale")
    builder.button(text="🏆 Турниры", callback_data="admin:tournament")
    builder.button(text="🎟️ Лотереи", callback_data="admin:lottery")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(2)
    await callback.message.edit_text(
        "🎉 <b>Управление ивентами</b>\n\nВыбери тип:",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


# === Сезонные ивенты ===

@router.callback_query(F.data == "admin:events_seasonal")
async def cb_admin_events_seasonal(callback: CallbackQuery):
    events = await get_all_seasonal_events()
    text = "🎄 <b>Сезонные карточки</b>\n\n"
    builder = InlineKeyboardBuilder()

    if not events:
        text += "— ивентов нет —\n"
    else:
        for eid, name, card_id, chance, starts, ends, active, artwork, rarity in events:
            status = "🟢" if active else "⚫"
            rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}" if rarity else "?"
            text += f"{status} <b>{name}</b>\n"
            text += f"   {rd} {artwork or '?'} | шанс {chance}%\n"
            text += f"   до {ends[:10]}\n\n"
            builder.button(
                text=f"{'⏸️' if active else '▶️'} {name[:20]}",
                callback_data=f"admin:seasonal_toggle:{eid}"
            )
            builder.button(
                text=f"🗑️ Удалить {name[:20]}",
                callback_data=f"admin:seasonal_delete:{eid}"
            )

    builder.button(text="➕ Создать ивент", callback_data="admin:seasonal_create")
    builder.button(text="⬅️ Назад", callback_data="admin:events")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin:seasonal_create")
async def cb_seasonal_create(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SeasonalEventState.name)
    await callback.message.answer("🎄 Введи название ивента (например, 'Новогодний'):")
    await callback.answer()


@router.message(SeasonalEventState.name, F.text)
async def process_seasonal_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(SeasonalEventState.card_id)
    await message.answer("🎴 Введи ID карточки (создай её сначала через 'Карточки' → 'Создать'):")


@router.message(SeasonalEventState.card_id, F.text.isdigit())
async def process_seasonal_card(message: Message, state: FSMContext):
    card_id = int(message.text.strip())
    card = await get_card_by_id(card_id)
    if not card:
        await message.answer("❌ Карточка с таким ID не найдена. Введи другой ID:")
        return
    await state.update_data(card_id=card_id)
    await state.set_state(SeasonalEventState.chance)
    await message.answer(f"✅ Карточка: {card[2]} ({card[4]})\n\nВведи шанс выпадения в % (например, 10):")


@router.message(SeasonalEventState.chance, F.text)
async def process_seasonal_chance(message: Message, state: FSMContext):
    try:
        chance = float(message.text.strip().replace(',', '.'))
    except ValueError:
        await message.answer("❌ Введи число (например, 10 или 5.5):")
        return
    if chance <= 0 or chance > 100:
        await message.answer("❌ Шанс должен быть от 0 до 100:")
        return
    await state.update_data(chance=chance)
    await state.set_state(SeasonalEventState.duration_hours)
    await message.answer("⏰ Введи длительность ивента в часах (например, 168 = 7 дней):")


@router.message(SeasonalEventState.duration_hours, F.text.isdigit())
async def process_seasonal_duration(message: Message, state: FSMContext):
    hours = int(message.text.strip())
    if hours < 1:
        await message.answer("❌ Минимум 1 час:")
        return

    data = await state.get_data()
    await state.clear()

    starts_at = datetime.now().isoformat()
    ends_at = (datetime.now() + timedelta(hours=hours)).isoformat()

    event_id = await create_seasonal_event(
        data['name'], data['card_id'], data['chance'], starts_at, ends_at
    )

    await message.answer(
        f"✅ <b>Сезонный ивент создан!</b>\n\n"
        f"🎄 Название: {data['name']}\n"
        f"🎴 Карточка ID: {data['card_id']}\n"
        f"🎲 Шанс: {data['chance']}%\n"
        f"⏰ Длительность: {hours} ч\n"
        f"📅 Завершится: {ends_at[:16]}",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:seasonal_toggle:"))
async def cb_seasonal_toggle(callback: CallbackQuery):
    event_id = int(callback.data.split(":")[2])
    await toggle_seasonal_event(event_id)
    await callback.answer("✅ Статус изменён")
    await cb_admin_events_seasonal(callback)


@router.callback_query(F.data.startswith("admin:seasonal_delete:"))
async def cb_seasonal_delete(callback: CallbackQuery):
    event_id = int(callback.data.split(":")[2])
    await delete_seasonal_event(event_id)
    await callback.answer("✅ Ивент удалён")
    await cb_admin_events_seasonal(callback)


# === Распродажи ===

@router.callback_query(F.data == "admin:events_sale")
async def cb_admin_events_sale(callback: CallbackQuery):
    sales = await get_all_sales()
    text = "⚡ <b>Распродажи</b>\n\n"
    builder = InlineKeyboardBuilder()

    if not sales:
        text += "— распродаж нет —\n"
    else:
        for sid, name, discount, starts, ends, active in sales:
            status = "🟢" if active else "⚫"
            text += f"{status} <b>{name}</b> — скидка {discount}%\n"
            text += f"   {starts[:10]} → {ends[:10]}\n\n"
            if active:
                builder.button(text=f"⏹️ Остановить {name[:20]}", callback_data=f"admin:sale_stop:{sid}")
            builder.button(text=f"🗑️ Удалить {name[:20]}", callback_data=f"admin:sale_delete:{sid}")

    builder.button(text="➕ Создать распродажу", callback_data="admin:sale_create")
    builder.button(text="⬅️ Назад", callback_data="admin:events")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin:sale_create")
async def cb_sale_create(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SaleState.name)
    await callback.message.answer("⚡ Введи название распродажи (например, 'Чёрная пятница'):")
    await callback.answer()


@router.message(SaleState.name, F.text)
async def process_sale_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(SaleState.discount)
    await message.answer("💰 Введи размер скидки в % (например, 30):")


@router.message(SaleState.discount, F.text.isdigit())
async def process_sale_discount(message: Message, state: FSMContext):
    discount = int(message.text.strip())
    if discount < 1 or discount > 90:
        await message.answer("❌ Скидка от 1% до 90%:")
        return
    await state.update_data(discount=discount)
    await state.set_state(SaleState.duration_hours)
    await message.answer("⏰ Введи длительность в часах:")


@router.message(SaleState.duration_hours, F.text.isdigit())
async def process_sale_duration(message: Message, state: FSMContext):
    hours = int(message.text.strip())
    if hours < 1:
        await message.answer("❌ Минимум 1 час:")
        return

    data = await state.get_data()
    await state.clear()

    starts_at = datetime.now().isoformat()
    ends_at = (datetime.now() + timedelta(hours=hours)).isoformat()

    sale_id = await create_sale(data['name'], data['discount'], starts_at, ends_at)

    await message.answer(
        f"✅ <b>Распродажа создана!</b>\n\n"
        f"⚡ Название: {data['name']}\n"
        f"💰 Скидка: {data['discount']}%\n"
        f"⏰ Длительность: {hours} ч\n"
        f"📅 Завершится: {ends_at[:16]}",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:sale_stop:"))
async def cb_sale_stop(callback: CallbackQuery):
    sale_id = int(callback.data.split(":")[2])
    await delete_sale(sale_id)
    await callback.answer("✅ Распродажа остановлена")
    await cb_admin_events_sale(callback)


@router.callback_query(F.data.startswith("admin:sale_delete:"))
async def cb_sale_delete(callback: CallbackQuery):
    sale_id = int(callback.data.split(":")[2])
    await delete_sale(sale_id)
    await callback.answer("✅ Распродажа удалена")
    await cb_admin_events_sale(callback)