from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

router = Router()


@router.message(Command("profile"))
@router.message(F.text.lower().in_(["профиль", "👤 профиль"]))
async def cmd_profile(message: Message):
    await show_profile_hub(message, message.from_user.id)


async def show_profile_hub(target, uid: int):
    text = "👤 <b>Профиль</b>\n\nВыбери раздел:"
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Статистика", callback_data="profile:stats")
    builder.button(text="🏆 Рейтинг", callback_data="profile:top")
    builder.button(text="🏆 Достижения", callback_data="profile:achievements")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(2)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "profile:hub")
async def cb_profile_hub(callback: CallbackQuery):
    await show_profile_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "profile:stats")
async def cb_profile_stats(callback: CallbackQuery):
    from handlers.stats import show_stats
    await show_stats(
        callback,
        callback.from_user.id,
        callback.from_user.username,
        callback.from_user.first_name
    )
    await callback.answer()


@router.callback_query(F.data == "profile:top")
async def cb_profile_top(callback: CallbackQuery):
    from handlers.leaderboard import show_top_hub
    await show_top_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "profile:achievements")
async def cb_profile_achievements(callback: CallbackQuery):
    from handlers.achievements import show_achievements
    await show_achievements(callback, callback.from_user.id)
    await callback.answer()