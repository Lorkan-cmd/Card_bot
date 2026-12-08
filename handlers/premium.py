from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_premium_level, PREMIUM_RARITY_BONUS, PREMIUM_DAILY_BONUS,
    PREMIUM_EXPEDITION_HOURS, PREMIUM_GIFT_HOURS, PREMIUM_LISTING_LIMIT
)

router = Router()


@router.message(Command("premium"))
@router.message(F.text.lower().in_(["премиум", "💎 премиум"]))
async def cmd_premium(message: Message):
    await show_premium(message, message.from_user.id)


async def show_premium(target, uid: int):
    level = await get_premium_level(uid)

    text = "💎 <b>Премиум-подписка</b>\n\n"

    if level > 0:
        text += f"🌟 <b>Твой уровень: {level}</b>\n\n"
    else:
        text += "У тебя нет премиума.\n\n"

    text += "<b>Преимущества по уровням:</b>\n\n"

    for lvl in (1, 2, 3):
        mark = "✅" if level >= lvl else "⬜"
        text += f"{mark} <b>Уровень {lvl}:</b>\n"
        text += f"   • Без комиссии на витрине/аукционе\n"
        bonus = PREMIUM_RARITY_BONUS[lvl]
        text += f"   • +{bonus['epic']}% к шансу epic+\n"
        text += f"   • +{bonus['secret']}% к шансу secret\n"
        text += f"   • +{PREMIUM_DAILY_BONUS[lvl]} токенов/день\n"
        text += f"   • Экспедиция: {PREMIUM_EXPEDITION_HOURS[lvl]}ч кулдаун\n"
        text += f"   • Подарки: {PREMIUM_GIFT_HOURS[lvl]}ч кулдаун\n"
        if lvl >= 2:
            text += f"   • Без лимита слотов на витрине\n"
        if lvl >= 3:
            text += f"   • ×2 все начисления токенов\n"
        text += "\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")