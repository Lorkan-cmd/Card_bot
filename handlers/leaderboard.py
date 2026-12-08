from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import get_top_tokens, get_top_cards, get_top_streak, get_user_rank

router = Router()


@router.message(Command("top"))
@router.message(F.text.lower().in_(["топ", "🏆 топ", "рейтинг", "🏆 рейтинг"]))
async def cmd_top(message: Message):
    await show_top_hub(message, message.from_user.id)


async def show_top_hub(target, uid: int):
    text = "🏆 <b>Рейтинг игроков</b>\n\nВыбери категорию:"
    builder = InlineKeyboardBuilder()
    builder.button(text="🪙 По токенам", callback_data="top:tokens")
    builder.button(text="🎴 По карточкам", callback_data="top:cards")
    builder.button(text="🔥 По серии дней", callback_data="top:streak")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "top:menu")
async def cb_top_menu(callback: CallbackQuery):
    await show_top_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "top:tokens")
async def cb_top_tokens(callback: CallbackQuery):
    await show_top(callback, callback.from_user.id, 'tokens')
    await callback.answer()


@router.callback_query(F.data == "top:cards")
async def cb_top_cards(callback: CallbackQuery):
    await show_top(callback, callback.from_user.id, 'cards')
    await callback.answer()


@router.callback_query(F.data == "top:streak")
async def cb_top_streak(callback: CallbackQuery):
    await show_top(callback, callback.from_user.id, 'streak')
    await callback.answer()


async def show_top(callback: CallbackQuery, uid: int, kind: str):
    if kind == 'tokens':
        rows = await get_top_tokens(10)
        title = "🪙 Топ по токенам"

        def fmt(r):
            return f"<b>{r[3]}</b> 🪙"
    elif kind == 'cards':
        rows = await get_top_cards(10)
        title = "🎴 Топ по карточкам"

        def fmt(r):
            return f"<b>{r[3]}</b> карт."
    else:
        rows = await get_top_streak(10)
        title = "🔥 Топ по серии дней"

        def fmt(r):
            return f"<b>{r[3]}</b> дн."

    text = f"{title}\n\n"
    for i, r in enumerate(rows, 1):
        user_id, username, fname, val = r
        name = f"@{username}" if username else (fname or f"#{user_id}")
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
        mark = " 👈" if user_id == uid else ""
        text += f"{medal} {name} — {fmt(r)}{mark}\n"

    if not rows:
        text += "— пусто —\n"

    tr, cr, sr = await get_user_rank(uid)
    ranks = {'tokens': tr, 'cards': cr, 'streak': sr}
    text += f"\n📍 Твоя позиция: <b>{ranks[kind]}</b>"

    builder = InlineKeyboardBuilder()
    builder.button(text="🪙 Токены", callback_data="top:tokens")
    builder.button(text="🎴 Карты", callback_data="top:cards")
    builder.button(text="🔥 Серия", callback_data="top:streak")
    builder.button(text="⬅️ Назад", callback_data="top:menu")
    builder.adjust(3, 1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")