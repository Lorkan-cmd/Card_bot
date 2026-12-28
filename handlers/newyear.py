from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import ny_status, ny_set_status, ny_available

router = Router()

NY_STATUS_NAMES = {
    'off': '⚫ Выключен (ивент убран)',
    'test': '🧪 Тест (только админы)',
    'paused': '⏸ Пауза',
    'live': '🌍 Работает у всех',
}


async def show_ny_admin(callback: CallbackQuery):
    st = await ny_status()
    text = (
        "🎄 <b>Новогодний ивент</b>\n\n"
        f"Статус: {NY_STATUS_NAMES.get(st, st)}\n\n"
        "🧪 Тест — ивент виден и работает только у админов.\n"
        "⏸ Пауза — никто не играет, доход ёлок заморожен.\n"
        "🌍 У всех — ивент открыт всем игрокам.\n"
        "⚫ Выключить — убрать ивент из бота.\n"
        "   Карточки и коллекции игроков остаются."
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🧪 Запустить только у админа", callback_data="admin:ny_test")
    builder.button(text="⏸ Пауза", callback_data="admin:ny_pause")
    builder.button(text="🌍 Запустить ивент у всех", callback_data="admin:ny_live")
    builder.button(text="⚫ Выключить и убрать", callback_data="admin:ny_off")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


async def cb_ny_set(callback: CallbackQuery, new_status: str):
    await ny_set_status(new_status)
    await show_ny_admin(callback)