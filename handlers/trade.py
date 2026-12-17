import html
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_user_sellable_cards, get_user_sellable_total, sell_to_pawnshop,
    sell_to_pawnshop_many, get_user_card_count, get_card_by_id,
    count_user_listings, create_listing, get_listings, get_listings_total,
    get_user_listings, buy_listing, cancel_listing, complete_daily_task
)
from config import RARITY_EMOJI, RARITY_NAMES, CARD_PRICES

router = Router()
LIMIT = 5


class ListPrice(StatesGroup):
    price = State()


class PawnCount(StatesGroup):
    count = State()


def rd(rarity):
    return f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"


@router.callback_query(F.data == "trade:pawn")
async def cb_pawn(callback: CallbackQuery):
    await show_pawn(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("trade:pawn_page:"))
async def cb_pawn_page(callback: CallbackQuery):
    await show_pawn(callback, callback.from_user.id, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_pawn(callback: CallbackQuery, uid: int, page: int):
    cards = await get_user_sellable_cards(uid, page * LIMIT, LIMIT)
    total = await get_user_sellable_total(uid)
    pages = max(1, (total + LIMIT - 1) // LIMIT)
    text = f"🏦 <b>Ломбард</b> — продажа за 50% цены (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— нечего продавать —\n"
    for cid, artist, artwork, rarity, count in cards:
        price = CARD_PRICES.get(rarity, 0) // 2
        text += f"{rd(rarity)} <b>{html.escape(artwork)}</b> ×{count} → +{price} 🪙 за штуку\n"
        builder.button(text=f"Продать {artwork[:18]} (×{count})", callback_data=f"trade:pawn_sell:{cid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"trade:pawn_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"trade:pawn_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("trade:pawn_sell:"))
async def cb_pawn_sell(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    cid = int(callback.data.split(":")[2])
    owned = await get_user_card_count(uid, cid)
    if owned <= 0:
        await callback.answer("❌ Карточка не найдена", show_alert=True)
        return
    card = await get_card_by_id(cid)
    price_one = CARD_PRICES.get(card[4], 0) // 2 if card else 0
    await state.update_data(card_id=cid, owned=owned, price_one=price_one)
    await state.set_state(PawnCount.count)
    builder = InlineKeyboardBuilder()
    builder.button(text=f"💰 Продать все ({owned})", callback_data="trade:pawn_all")
    builder.button(text="❌ Отмена", callback_data="trade:pawn_cancel")
    builder.adjust(1)
    await callback.message.answer(
        f"🏦 <b>Продажа карточки</b>\n\n"
        f"У тебя есть: <b>{owned}</b> шт\n"
        f"Цена за штуку: <b>{price_one}</b> 🪙\n\n"
        f"Введи количество для продажи (число):",
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(PawnCount.count, F.text.isdigit())
async def process_pawn_count(message: Message, state: FSMContext):
    uid = message.from_user.id
    want = int(message.text.strip())
    data = await state.get_data()
    await state.clear()
    owned = data['owned']
    if want <= 0:
        await message.answer("❌ Количество должно быть больше 0.")
        return
    if want > owned:
        await message.answer(f"❌ У тебя только {owned} шт этой карточки. Введи меньше:")
        return
    price = await sell_to_pawnshop_many(uid, data['card_id'], want)
    if price is None:
        await message.answer("❌ Не удалось продать, попробуй ещё раз.")
        return
    await complete_daily_task(uid, 'pawn_sell_today')
    from handlers.tournament import award_tournament_points
    await award_tournament_points(uid, 'pawn_sell')
    await message.answer(f"✅ Продано {want} шт за <b>{price}</b> 🪙", parse_mode="HTML")


@router.message(PawnCount.count)
async def process_pawn_count_invalid(message: Message):
    await message.answer("❌ Введи число.")


@router.callback_query(F.data == "trade:pawn_all")
async def cb_pawn_all(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    data = await state.get_data()
    await state.clear()
    if not data or 'card_id' not in data:
        await callback.answer("❌ Действие истекло, начни заново", show_alert=True)
        return
    owned = data['owned']
    price = await sell_to_pawnshop_many(uid, data['card_id'], owned)
    if price is None:
        await callback.answer("❌ Не удалось продать", show_alert=True)
        return
    await complete_daily_task(uid, 'pawn_sell_today')
    from handlers.tournament import award_tournament_points
    await award_tournament_points(uid, 'pawn_sell')
    await callback.message.answer(f"✅ Продано {owned} шт за <b>{price}</b> 🪙", parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "trade:pawn_cancel")
async def cb_pawn_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("❌ Продажа отменена.")
    await callback.answer()


@router.callback_query(F.data == "trade:show")
async def cb_show_hub(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="🔎 Купить карточку", callback_data="trade:browse")
    builder.button(text="📤 Выставить свою", callback_data="trade:list")
    builder.button(text="🗂 Мои лоты", callback_data="trade:my")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text("🛍 <b>Витрина</b>\nВыбери действие:", reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "trade:browse")
async def cb_browse(callback: CallbackQuery):
    await show_browse(callback, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("trade:browse_page:"))
async def cb_browse_page(callback: CallbackQuery):
    await show_browse(callback, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_browse(callback: CallbackQuery, page: int):
    lots = await get_listings(page * LIMIT, LIMIT)
    total = await get_listings_total()
    pages = max(1, (total + LIMIT - 1) // LIMIT)
    text = f"🔎 <b>Витрина</b> (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not lots:
        text += "— лотов пока нет —\n"
    for lid, seller, cid, price, artist, artwork, rarity, username in lots:
        name = html.escape(artwork or "удалена")
        text += f"{rd(rarity)} <b>{name}</b> — {price} 🪙 (продавец @{username or seller})\n"
        builder.button(text=f"Купить {name[:18]} ({price})", callback_data=f"trade:buy:{lid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"trade:browse_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"trade:browse_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="trade:show")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("trade:buy:"))
async def cb_buy(callback: CallbackQuery):
    uid = callback.from_user.id
    lid = int(callback.data.split(":")[2])
    res = await buy_listing(uid, lid)
    if res == 'missing':
        await callback.answer("❌ Лот уже продан или снят", show_alert=True)
    elif res == 'own':
        await callback.answer("❌ Нельзя купить свой лот", show_alert=True)
    elif res == 'money':
        await callback.answer("❌ Не хватает токенов", show_alert=True)
    else:
        await callback.answer("✅ Карточка куплена!")
    await show_browse(callback, 0)


@router.callback_query(F.data == "trade:list")
async def cb_list(callback: CallbackQuery):
    await show_pick(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("trade:pick_page:"))
async def cb_pick_page(callback: CallbackQuery):
    await show_pick(callback, callback.from_user.id, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_pick(callback: CallbackQuery, uid: int, page: int):
    slots = await count_user_listings(uid)
    cards = await get_user_sellable_cards(uid, page * LIMIT, LIMIT)
    total = await get_user_sellable_total(uid)
    pages = max(1, (total + LIMIT - 1) // LIMIT)
    text = f"📤 <b>Выставить карточку</b> (слоты {slots}/5, стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— нечего выставлять —\n"
    for cid, artist, artwork, rarity, count in cards:
        text += f"{rd(rarity)} <b>{html.escape(artwork)}</b> ×{count}\n"
        builder.button(text=f"Выбрать {artwork[:18]}", callback_data=f"trade:pick:{cid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"trade:pick_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"trade:pick_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="trade:show")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("trade:pick:"))
async def cb_pick(callback: CallbackQuery, state: FSMContext):
    cid = int(callback.data.split(":")[2])
    await state.update_data(card_id=cid)
    await state.set_state(ListPrice.price)
    await callback.message.answer("💰 Введи цену продажи в токенах (число):")
    await callback.answer()


@router.message(ListPrice.price, F.text.isdigit())
async def process_price(message: Message, state: FSMContext):
    price = int(message.text.strip())
    data = await state.get_data()
    await state.clear()
    if price <= 0:
        await message.answer("❌ Цена должна быть больше 0.")
        return
    res = await create_listing(message.from_user.id, data['card_id'], price)
    if res == 'slots':
        await message.answer("❌ Все 5 слотов заняты. Сними или продай лоты.")
    elif res == 'nocard':
        await message.answer("❌ Карточка не найдена в коллекции.")
    else:
        await message.answer(f"✅ Лот #{res} выставлен за {price} 🪙 (комиссия 10% при продаже).")


@router.message(ListPrice.price)
async def process_price_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.callback_query(F.data == "trade:my")
async def cb_my(callback: CallbackQuery):
    await show_my(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("trade:my_page:"))
async def cb_my_page(callback: CallbackQuery):
    await show_my(callback, callback.from_user.id, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_my(callback: CallbackQuery, uid: int, page: int):
    lots = await get_user_listings(uid, page * LIMIT, LIMIT)
    slots = await count_user_listings(uid)
    pages = max(1, (slots + LIMIT - 1) // LIMIT)
    text = f"🗂 <b>Мои лоты</b> ({slots}/5, стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not lots:
        text += "— лотов нет —\n"
    for lid, cid, price, artist, artwork, rarity in lots:
        text += f"{rd(rarity)} <b>{html.escape(artwork or 'удалена')}</b> — {price} 🪙\n"
        builder.button(text=f"Снять {artwork[:18] if artwork else lid}", callback_data=f"trade:cancel:{lid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"trade:my_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"trade:my_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="trade:show")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("trade:cancel:"))
async def cb_cancel(callback: CallbackQuery):
    uid = callback.from_user.id
    lid = int(callback.data.split(":")[2])
    ok = await cancel_listing(uid, lid)
    if ok:
        await callback.answer("✅ Лот снят, карточка возвращена")
    else:
        await callback.answer("❌ Лот не найден", show_alert=True)
    await show_my(callback, uid, 0)