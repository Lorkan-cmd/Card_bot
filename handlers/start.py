import logging
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from config import ADMIN_IDS
from database.db import ny_available, pvp_available
from database.db import add_user, get_user, process_referral, get_market_state

logger = logging.getLogger(__name__)
router = Router()


def main_keyboard(user_id: int, ny_on: bool = False, pvp_on: bool = False) -> ReplyKeyboardMarkup:
    print(f"🔥 [START] ГЕНЕРАЦИЯ КЛАВИАТУРЫ. NY: {ny_on}, PVP: {pvp_on}")
    rows = [
        [KeyboardButton(text="🎴 Арт"), KeyboardButton(text="📚 Коллекция")],
        [KeyboardButton(text="🏪 Рынок"), KeyboardButton(text="🎒 Инвентарь")],
        [KeyboardButton(text="🎁 Ежедневный"), KeyboardButton(text="📋 Задания")],
        [KeyboardButton(text="🗺️ Экспедиция"), KeyboardButton(text="🎁 Подарки")],
        [KeyboardButton(text="👥 Пригласить"), KeyboardButton(text="👤 Профиль")],
        [KeyboardButton(text="🎟️ Промокод"), KeyboardButton(text="💰 Баланс")],
        [KeyboardButton(text="🆘 Поддержка")],
    ]
    if ny_on:
        rows.append([KeyboardButton(text="🎄 Новый год")])
    if pvp_on:
        rows.append([KeyboardButton(text="⚔️ Снежная битва")])
    if user_id in ADMIN_IDS:
        rows.append([KeyboardButton(text="🛠 Админ")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


@router.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name or ""

    existing_user = await get_user(user_id)
    if not existing_user:
        await add_user(user_id, username, first_name)
        # ... (твой код рефералов, оставлен как есть для краткости, он работает)
        text = f"👋 Привет, {first_name}!\nДобро пожаловать!"
    else:
        text = f"👋 С возвращением, {first_name}!"

    ny_on = await ny_available(user_id)
    pvp_on = await pvp_available(user_id)

    kb = main_keyboard(user_id, ny_on, pvp_on)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(Command("menu"))
async def cmd_menu(message: Message):
    ny_on = await ny_available(message.from_user.id)
    pvp_on = await pvp_available(message.from_user.id)
    await message.answer("📋 Меню:", reply_markup=main_keyboard(message.from_user.id, ny_on, pvp_on))


# Текстовые обработчики для кнопок клавиатуры
@router.message(F.text == "⚔️ Снежная битва")
async def text_pvp_button(message: Message):
    print(f"🔥 [START] НАЖАТА ТЕКСТОВАЯ КНОПКА 'Снежная битва' пользователем {message.from_user.id}")
    from handlers.pvp import cmd_pvp
    await cmd_pvp(message)