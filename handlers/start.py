import logging
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from config import ADMIN_IDS
from database.db import ny_available, pvp_available
from database.db import add_user, get_user, process_referral, get_market_state

logger = logging.getLogger(__name__)
router = Router()


def main_keyboard(user_id: int, ny_on: bool = False, pvp_on: bool = False) -> ReplyKeyboardMarkup:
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
    await message.answer(text, reply_markup=main_keyboard(user_id, ny_on, pvp_on), parse_mode="HTML")
    logger.info(f"📤 Ответ отправлен пользователю {user_id}")


@router.message(Command("menu"))
async def cmd_menu(message: Message):
    logger.info(f"📥 Получен /menu от user_id={message.from_user.id}")
    ny_on = await ny_available(message.from_user.id)
    pvp_on = await pvp_available(message.from_user.id)
    await message.answer("📋 Меню:", reply_markup=main_keyboard(message.from_user.id, ny_on, pvp_on))


@router.message(F.text.lower().in_(["инвентарь", "🎒 инвентарь"]))
async def text_inventory(message: Message):
    state = await get_market_state(message.from_user.id)
    tokens = state[0] if state else 0
    propusk = state[1] if state else 0
    timer = state[2] if state else 0
    golden = state[3] if state else 0
    package = state[4] if state else 0
    from database.db import get_set_count, get_case_count, get_effective_cooldown
    from config import SETS, CASES
    cd = await get_effective_cooldown(message.from_user.id)
    h = cd // 3600
    m = (cd % 3600) // 60
    cd_text = f"{h}ч {m}м"
    text = (
        f"🎒 <b>Инвентарь</b>\n\n"
        f"🪙 Токены: <b>{tokens}</b>\n"
        f"⚡ Пропуск: <b>{propusk}</b> шт\n"
        f"⏱️ Таймер (−30 мин): {'✅' if timer else '—'}\n"
        f"⏳ Золотой таймер (−2 ч): {'✅' if golden else '—'}\n"
        f"📦 Пакет (+1 карта): <b>{package}/2</b>\n\n"
        f"⏳ Кулдаун: <b>{cd_text}</b>\n"
        f"🎴 Карточек за /collect: <b>{1 + package}</b>\n\n"
        f"🎁 <b>Наборы:</b>\n"
    )
    builder = InlineKeyboardMarkup(inline_keyboard=[])
    has_sets = False
    for key, cfg in SETS.items():
        owned = await get_set_count(message.from_user.id, key)
        if owned > 0:
            has_sets = True
            text += f"{cfg['name']}: <b>{owned}</b>\n"
            builder.inline_keyboard.append([
                InlineKeyboardButton(text=f"Открыть {cfg['name']} ({owned})", callback_data=f"market:openset:{key}")
            ])
    if not has_sets:
        text += "— пусто —\n"
    text += "\n📦 <b>Кейсы:</b>\n"
    has_cases = False
    for key, cfg in CASES.items():
        owned = await get_case_count(message.from_user.id, key)
        if owned > 0:
            has_cases = True
            text += f"{cfg['name']}: <b>{owned}</b>\n"
            builder.inline_keyboard.append([
                InlineKeyboardButton(text=f"Открыть {cfg['name']} ({owned})", callback_data=f"market:opencase:{key}")
            ])
    if not has_cases:
        text += "— пусто —\n"
    await message.answer(text, reply_markup=builder, parse_mode="HTML")


@router.message(F.text.lower().in_(["баланс", "💰 баланс"]))
async def text_balance(message: Message):
    state = await get_market_state(message.from_user.id)
    tokens = state[0] if state else 0
    await message.answer(f"💰 <b>Твой баланс:</b> {tokens} 🪙", parse_mode="HTML")


@router.message(F.text.lower().in_(["задания", "📋 задания"]))
async def text_tasks(message: Message):
    from handlers.daily_tasks import show_tasks
    await show_tasks(message, message.from_user.id)


@router.message(F.text.lower().in_(["подарки", "🎁 подарки"]))
async def text_gifts(message: Message):
    from handlers.gifts import show_gifts_hub
    await show_gifts_hub(message, message.from_user.id)


@router.message(F.text.lower().in_(["экспедиция", "🗺️ экспедиция"]))
async def text_expedition(message: Message):
    from handlers.expedition import show_expedition
    await show_expedition(message, message.from_user.id)


@router.message(F.text.lower().in_(["профиль", "👤 профиль"]))
async def text_profile(message: Message):
    from handlers.profile import show_profile_hub
    await show_profile_hub(message, message.from_user.id)


@router.message(F.text.lower().in_(["промокод", "🎟️ промокод"]))
async def text_promo(message: Message):
    from handlers.promo import show_promo_hub
    await show_promo_hub(message, message.from_user.id)


@router.message(F.text.lower().in_(["новый год", "🎄 новый год"]))
async def text_newyear(message: Message):
    from handlers.newyear import cmd_newyear
    await cmd_newyear(message)


@router.message(F.text.lower().in_(["снежная битва", "⚔️ снежная битва", "pvp"]))
async def text_pvp(message: Message):
    from handlers.pvp import cmd_pvp
    await cmd_pvp(message)