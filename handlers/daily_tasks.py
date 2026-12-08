from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_daily_tasks_status, claim_all_daily_bonus,
    DAILY_TASKS, DAILY_ALL_TASKS_REWARD
)

router = Router()


@router.message(Command("tasks"))
@router.message(F.text.lower().in_(["задания", "📋 задания", "ежедневные", "📋 ежедневные"]))
async def cmd_tasks(message: Message):
    await show_tasks(message, message.from_user.id)


async def show_tasks(target, uid: int):
    status = await get_daily_tasks_status(uid)

    text = "📋 <b>Ежедневные задания</b>\n\n"
    completed_count = sum(1 for v in status.values() if v)
    total = len(DAILY_TASKS)
    text += f"Выполнено: <b>{completed_count}</b> / {total}\n\n"

    for key, info in DAILY_TASKS.items():
        mark = "✅" if status.get(key) else "⬜"
        text += f"{mark} {info['name']} — <b>+{info['reward']}</b> 🪙\n"

    all_completed = completed_count >= total
    if all_completed:
        text += f"\n🎁 <b>Бонус за все задания: +{DAILY_ALL_TASKS_REWARD} 🪙</b>"

    builder = InlineKeyboardBuilder()
    if all_completed:
        builder.button(text="🎁 Забрать бонус", callback_data="tasks:claim_all")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "tasks:menu")
async def cb_tasks_menu(callback: CallbackQuery):
    await show_tasks(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "tasks:claim_all")
async def cb_claim_all(callback: CallbackQuery):
    ok = await claim_all_daily_bonus(callback.from_user.id)
    if ok:
        await callback.answer(f"✅ Получено {DAILY_ALL_TASKS_REWARD} 🪙!")
    else:
        await callback.answer("❌ Бонус уже получен", show_alert=True)
    await show_tasks(callback, callback.from_user.id)
    await callback.answer()