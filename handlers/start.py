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
    logger.info(f"📥 Получен /start от user_id={user_id}, username=@{username}")

    existing_user = await get_user(user_id)
    logger.info(f"Проверка в БД: existing_user={existing_user}")

    referrer_id = None
    if message.text and len(message.text.split()) > 1:
        param = message.text.split()[1]
        if param.startswith("ref_"):
            try:
                referrer_id = int(param[4:])
                logger.info(f"🔗 Реферальная ссылка: referrer_id={referrer_id}")
            except ValueError:
                logger.warning(f"Неверный формат реферальной ссылки: {param}")

    if not existing_user:
        logger.info(f"➕ Регистрирую нового пользователя: {user_id}")
        await add_user(user_id, username, first_name)
        check = await get_user(user_id)
        if check:
            logger.info(f"✅ Пользователь {user_id} успешно добавлен в БД")
        else:
            logger.error(f"❌ ОШИБКА: пользователь {user_id} НЕ добавился после add_user!")

        referral_text = ""
        if referrer_id:
            result = await process_referral(user_id, referrer_id)
            if result['success']:
                logger.info(f"🎁 Реферал обработан: {user_id} приглашён {referrer_id}")
                referral_text = (
                    f"\n\n🎉 <b>Бонус за приглашение!</b>\n"
                    f"Ты получил <b>{result['referral_bonus']}</b> 🪙\n"
                    f"Твой друг получил <b>{result['referrer_bonus']}</b> 🪙"
                )
                try:
                    await message.bot.send_message(
                        referrer_id,
                        f"🎉 <b>Новый реферал!</b>\n\n"
                        f"👤 {first_name} (@{username}) присоединился по твоей ссылке!\n"
                        f"💰 Ты получил <b>{result['referrer_bonus']}</b> 🪙",
                        parse_mode="HTML"
                    )
                    from database.db import complete_daily_task
                    await complete_daily_task(referrer_id, 'invite_friend_today')
                except Exception as e:
                    logger.error(f"Не удалось уведомить реферера {referrer_id}: {e}")
            else:
                logger.warning(f"Реферал не обработан: {result['reason']}")

        text = (
            f"👋 Привет, {first_name}!\n\n"
            "Добро пожаловать в бота коллекционера!\n"
            "Собирай карточки с артами от разных художников.\n\n"
            "Кнопки меню внизу 👇"
            f"{referral_text}"
        )
    else:
        logger.info(f"👤 Пользователь {user_id} уже есть в БД")
        text = f"👋 С возвращением, {first_name}!\nКнопки меню внизу 👇"

    ny_on = await ny_available(user_id)
    pvp_on = await pvp_available(user_id)
    kb = main_keyboard(user_id, ny_on, pvp_on)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")
    logger.info(f"📤 Ответ отправлен пользователю {user_id}")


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