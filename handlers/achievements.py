from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import get_user_achievements, ACHIEVEMENTS

router = Router()


@router.message(Command("achievements"))
@router.message(F.text.lower().in_(["достижения", "🏆 достижения"]))
async def cmd_achievements(message: Message):
    await show_achievements(message, message.from_user.id)


async def show_achievements(target, uid: int):
    unlocked = await get_user_achievements(uid)
    unlocked_keys = {k for k, _ in unlocked}

    text = "🏆 <b>Достижения</b>\n\n"
    total = len(ACHIEVEMENTS)
    done = len(unlocked_keys)
    text += f"Разблокировано: <b>{done}</b> / {total}\n\n"

    for key, info in ACHIEVEMENTS.items():
        if key in unlocked_keys:
            text += f"✅ {info['name']} — <b>+{info['reward']}</b> 🪙\n"
        else:
            text += f"⬜ {info['name']} — +{info['reward']} 🪙\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")