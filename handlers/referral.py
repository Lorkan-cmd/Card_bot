from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import get_referral_stats, get_referral_list
from config import BOT_TOKEN

router = Router()


@router.message(Command("referral"))
@router.message(F.text.lower().in_(["рефералы", "👥 рефералы", "пригласить", "👥 пригласить"]))
async def cmd_referral(message: Message):
    await show_referral_menu(message, message.from_user.id)


async def show_referral_menu(target, uid: int):
    stats = await get_referral_stats(uid)

    # Формируем реферальную ссылку
    bot_username = "cAdRTH_bot"  # Замени на username твоего бота без @
    ref_link = f"https://t.me/{bot_username}?start=ref_{uid}"

    text = (
        "👥 <b>Реферальная программа</b>\n\n"
        f"🔗 Твоя ссылка:\n<code>{ref_link}</code>\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"   Приглашено друзей: <b>{stats['count']}</b>\n"
        f"   Заработано токенов: <b>{stats['earned']}</b> 🪙\n\n"
        f"💰 <b>Награды:</b>\n"
        f"   Ты получаешь: <b>700</b> 🪙 за каждого друга\n"
        f"   Друг получает: <b>300</b> 🪙 при регистрации\n\n"
        f"📋 <b>Как пригласить:</b>\n"
        f"1. Отправь другу ссылку выше\n"
        f"2. Друг нажимает /start по ссылке\n"
        f"3. Вы оба получаете бонусы!"
    )

    builder = InlineKeyboardBuilder()
    builder.button(text="📋 Мои рефералы", callback_data="referral:list")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "referral:menu")
async def cb_referral_menu(callback: CallbackQuery):
    await show_referral_menu(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "referral:list")
async def cb_referral_list(callback: CallbackQuery):
    await show_referral_list(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("referral:list_page:"))
async def cb_referral_list_page(callback: CallbackQuery):
    page = int(callback.data.split(":")[2])
    await show_referral_list(callback, callback.from_user.id, page)
    await callback.answer()


async def show_referral_list(callback: CallbackQuery, uid: int, page: int):
    limit = 10
    offset = page * limit
    refs = await get_referral_list(uid, offset, limit)
    stats = await get_referral_stats(uid)
    total_pages = max(1, (stats['count'] + limit - 1) // limit)

    text = f"📋 <b>Мои рефералы</b> (стр. {page + 1}/{total_pages})\n\n"

    if not refs:
        text += "— ты ещё никого не пригласил —\n"
    else:
        for ref_id, username, fname, created_at in refs:
            name = f"@{username}" if username else (fname or f"#{ref_id}")
            text += f"👤 {name}\n   📅 {created_at[:10]}\n\n"

    builder = InlineKeyboardBuilder()
    if total_pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"referral:list_page:{page - 1}")
        builder.button(text=f"{page + 1}/{total_pages}", callback_data="noop")
        if page < total_pages - 1:
            builder.button(text="➡️", callback_data=f"referral:list_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="referral:menu")
    builder.adjust(3, 1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")