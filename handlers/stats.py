from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_user_stats_by_rarity, get_user_total_cards, get_total_cards_count,
    get_market_state, get_effective_cooldown, get_set_count, get_user, add_user
)
from config import RARITY_EMOJI, RARITY_NAMES, RARITY_ORDER, SETS

router = Router()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


@router.message(Command("stats"))
@router.message(F.text.lower().in_(["статистика", "📊 статистика"]))
async def cmd_stats(message: Message):
    await show_stats(message, message.from_user.id, message.from_user.username, message.from_user.first_name)


async def show_stats(target, uid: int, username: str = None, first_name: str = None):
    # Проверяем пользователя
    user = await get_user(uid)

    # Если пользователя нет в БД — создаём его
    if not user:
        await add_user(uid, username or "", first_name or "")
        user = await get_user(uid)

    # Если всё равно нет — показываем пустую статистику
    if not user:
        text = "📊 <b>Статистика</b>\n\nНе удалось загрузить данные."
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ Назад", callback_data="profile:hub")
        builder.adjust(1)
        if isinstance(target, Message):
            await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        else:
            try:
                await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
            except Exception:
                await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        return

    state = await get_market_state(uid)
    tokens = state[0] if state else 0
    propusk = state[1] if state else 0
    timer = state[2] if state else 0
    golden = state[3] if state else 0
    package = state[4] if state else 0

    cd = await get_effective_cooldown(uid)
    total_cards = await get_user_total_cards(uid)
    unique_cards = len(await get_user_stats_by_rarity(uid))
    total_in_db = await get_total_cards_count()

    rarity_stats = await get_user_stats_by_rarity(uid)

    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"🪙 Токены: <b>{tokens}</b>\n"
        f"⚡ Пропуски: <b>{propusk}</b>\n"
        f"⏱️ Таймер: {'✅' if timer else '—'}\n"
        f"⏳ Золотой таймер: {'✅' if golden else '—'}\n"
        f"📦 Пакеты: <b>{package}/2</b>\n\n"
        f"⏳ Кулдаун: <b>{fmt_cd(cd)}</b>\n\n"
        f"🎴 <b>Коллекция:</b>\n"
        f"   Всего карточек: <b>{total_cards}</b>\n"
        f"   Уникальных: <b>{unique_cards}</b> / {total_in_db}\n\n"
        f"✨ <b>По редкостям:</b>\n"
    )

    has_any = False
    for rarity in RARITY_ORDER:
        emoji = RARITY_EMOJI.get(rarity, '⚪')
        name = RARITY_NAMES.get(rarity, rarity.capitalize())
        count = rarity_stats.get(rarity, 0)
        if count > 0:
            text += f"   {emoji} {name}: <b>{count}</b>\n"
            has_any = True
    if not has_any:
        text += "   — пусто —\n"

    # Наборы
    text += f"\n🎁 <b>Наборы:</b>\n"
    has_sets = False
    for key, cfg in SETS.items():
        owned = await get_set_count(uid, key)
        if owned > 0:
            text += f"   {cfg['name']}: <b>{owned}</b>\n"
            has_sets = True
    if not has_sets:
        text += "   — пусто —\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Обновить", callback_data="profile:stats")
    builder.button(text="⬅️ Назад", callback_data="profile:hub")
    builder.adjust(2)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")