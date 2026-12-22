from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    claim_daily, get_daily_info, check_achievements, ACHIEVEMENTS, complete_daily_task,
    get_daily_reward, DAILY_BASE_REWARD, DAILY_GROWTH
)

router = Router()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


@router.message(Command("daily"))
@router.message(F.text.lower().in_(["ежедневный", "🎁 ежедневный", "бонус", "🎁 бонус"]))
async def cmd_daily(message: Message):
    await show_daily(message, message.from_user.id)


async def show_daily(target, uid: int):
    streak, remaining = await get_daily_info(uid)
    cur = streak or 0
    nxt = cur + 1
    step = int(DAILY_BASE_REWARD * DAILY_GROWTH)
    text = "🎁 <b>Ежедневный бонус</b>\n\n"
    text += f"🔥 Серия: <b>{cur}</b> дн.\n"
    text += f"💰 Награда за день {nxt}: <b>{get_daily_reward(nxt)}</b> 🪙\n"
    text += f"📈 Каждый день +{step} 🪙 (серия не ограничена)\n"
    text += "\n📋 Ближайшие дни:\n"
    start = max(1, cur - 2)
    for d in range(start, start + 7):
        if d <= cur:
            mark = "✅"
        elif d == nxt:
            mark = "👉"
        else:
            mark = "⬜"
        text += f"  {mark} День {d}: {get_daily_reward(d)} 🪙\n"
    if remaining is not None:
        text += f"\n⏳ Доступно через: <b>{fmt_cd(remaining)}</b>"
    text += "\n\n⚠️ Пропуск более 48 часов сбрасывает серию."
    builder = InlineKeyboardBuilder()
    if remaining is None:
        builder.button(text="🎁 Забрать награду", callback_data="daily:claim")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "daily:claim")
async def cb_daily_claim(callback: CallbackQuery):
    res = await claim_daily(callback.from_user.id)
    if res is None:
        await callback.answer("❌ Ошибка", show_alert=True)
        return
    if res[0] == 'cooldown':
        await callback.answer(f"⏳ Рано! Через {fmt_cd(res[1])}", show_alert=True)
        return
    _, streak, reward = res
    await complete_daily_task(callback.from_user.id, 'claim_daily_today')
    unlocked = await check_achievements(callback.from_user.id)
    text = f"✅ Получено <b>{reward}</b> 🪙!\n🔥 Серия: {streak} дн."
    if unlocked:
        names = ", ".join(ACHIEVEMENTS[k]['name'] for k in unlocked)
        text += f"\n\n🏆 Достижение: {names}"
    await callback.message.answer(text, parse_mode="HTML")
    await show_daily(callback, callback.from_user.id)
    await callback.answer()