from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_user, get_user_collection, get_user_collection_total,
    get_card_full, get_user_card_count, get_total_cards_count
)
from config import RARITY_EMOJI, RARITY_NAMES

router = Router()

CARDS_PER_PAGE = 5


@router.message(Command("collection"))
async def cmd_collection(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await message.answer("Сначала нажми /start")
        return
    total_unique = await get_user_collection_total(message.from_user.id)
    if total_unique == 0:
        await message.answer("📭 Твоя коллекция пуста. Используй /collect чтобы получить первую карточку!")
        return
    await show_collection_page(message, message.from_user.id, 0)


async def show_collection_page(message_or_query, user_id: int, page: int):
    total_unique = await get_user_collection_total(user_id)
    total_pages = (total_unique + CARDS_PER_PAGE - 1) // CARDS_PER_PAGE
    cards = await get_user_collection(user_id, offset=page * CARDS_PER_PAGE, limit=CARDS_PER_PAGE)

    text = f"📚 <b>Твоя коллекция</b> (страница {page + 1}/{total_pages})\n\n"
    for card in cards:
        card_id, artist, artwork, image_url, rarity, count = card
        emoji = RARITY_EMOJI.get(rarity, '⚪')
        dup_text = f" ×{count}" if count > 1 else ""
        text += f"{emoji} <b>{artwork}</b>{dup_text}\n   🎨 {artist}\n\n"

    builder = InlineKeyboardBuilder()
    for card in cards:
        card_id = card[0]
        artwork = card[2][:25]
        builder.button(text=f"👁️ {artwork}", callback_data=f"view_card:{card_id}")
    if page > 0 or page < total_pages - 1:
        nav_row = []
        if page > 0:
            nav_row.append({"text": "⬅️", "callback_data": f"collection_page:{page - 1}"})
        nav_row.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
        if page < total_pages - 1:
            nav_row.append({"text": "➡️", "callback_data": f"collection_page:{page + 1}"})
        for btn in nav_row:
            builder.button(text=btn["text"], callback_data=btn["callback_data"])
    builder.adjust(1, 3)

    if isinstance(message_or_query, Message):
        await message_or_query.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await message_or_query.message.edit_text(
                text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )
        except Exception:
            await message_or_query.message.delete()
            await message_or_query.message.answer(
                text, reply_markup=builder.as_markup(), parse_mode="HTML"
            )


@router.callback_query(F.data.startswith("collection_page:"))
async def cb_collection_page(callback: CallbackQuery):
    page = int(callback.data.split(":")[1])
    await show_collection_page(callback, callback.from_user.id, page)
    await callback.answer()


@router.callback_query(F.data.startswith("view_card:"))
async def cb_view_card(callback: CallbackQuery):
    card_id = int(callback.data.split(":")[1])
    card = await get_card_full(card_id)
    if not card:
        await callback.answer("❌ Карточка не найдена", show_alert=True)
        return
    cid, artist, artwork, image_url, rarity, _ = card
    count = await get_user_card_count(callback.from_user.id, cid)
    total = await get_total_cards_count()
    unique = await get_user_collection_total(callback.from_user.id)
    rarity_display = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity.capitalize())}"
    caption = (
        f"🎴 <b>{artwork}</b>\n\n"
        f"🎨 Художник: {artist}\n"
        f"✨ Редкость: {rarity_display}\n"
        f"🔢 У тебя: {count} шт.\n\n"
        f"📊 Прогресс: {unique} / {total}"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад к коллекции", callback_data="back_to_collection")
    builder.adjust(1)
    try:
        await callback.message.answer_photo(
            photo=image_url, caption=caption,
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    except Exception:
        await callback.message.answer(
            caption, reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    await callback.answer()


@router.callback_query(F.data == "back_to_collection")
async def cb_back_to_collection(callback: CallbackQuery):
    await callback.message.delete()
    await callback.message.answer(
        "📚 <b>Твоя коллекция</b>\n\nЗагрузка...", parse_mode="HTML"
    )
    total_unique = await get_user_collection_total(callback.from_user.id)
    last_page = max(0, (total_unique - 1) // CARDS_PER_PAGE)
    await show_collection_page(callback.message, callback.from_user.id, last_page)
    await callback.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


@router.message(F.text.lower().in_(["коллекция", "📚 коллекция"]))
async def text_collection(message: Message):
    await cmd_collection(message)