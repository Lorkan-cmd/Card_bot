import html
from datetime import datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_user_auctionable_cards, create_auction, get_auction,
    get_active_auctions, count_active_auctions, get_my_auctions, count_my_auctions,
    place_bid, finalize_auction, complete_daily_task
)
from config import RARITY_EMOJI, RARITY_NAMES, CARD_PRICES, AUCTION_DURATION

router = Router()
LIMIT = 5


class AuctionMinBid(StatesGroup):
    card_id = State()
    min_bid = State()


class AuctionBid(StatesGroup):
    auction_id = State()
    amount = State()


def rd(rarity):
    return f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"


def fmt_time_left(ends_at: str) -> str:
    try:
        dt = datetime.fromisoformat(ends_at)
        diff = dt - datetime.now()
        if diff.total_seconds() <= 0:
            return "завершён"
        h = int(diff.total_seconds()) // 3600
        m = (int(diff.total_seconds()) % 3600) // 60
        return f"{h}ч {m}м"
    except Exception:
        return "—"


@router.callback_query(F.data == "auction:hub")
async def cb_auction_hub(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Выставить карточку", callback_data="auction:sell")
    builder.button(text="🔎 Текущие аукционы", callback_data="auction:browse")
    builder.button(text="🗂 Мои аукционы", callback_data="auction:my")
    builder.button(text="⬅️ Назад", callback_data="market:menu")
    builder.adjust(1)
    await callback.message.edit_text(
        "🏆 <b>Аукцион</b>\n\n"
        "• Редкости: Эпическая и выше\n"
        "• Мин. ставка: 50% базовой цены\n"
        "• Шаг ставки: +10%\n"
        "• Длительность: 10 часов\n"
        "• Комиссия: 10%",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "auction:sell")
async def cb_auction_sell(callback: CallbackQuery):
    await show_auction_pick(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("auction:pick_page:"))
async def cb_auction_pick_page(callback: CallbackQuery):
    await show_auction_pick(callback, callback.from_user.id, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_auction_pick(callback: CallbackQuery, uid: int, page: int):
    cards = await get_user_auctionable_cards(uid)
    text = f"📤 <b>Выставить на аукцион</b> (стр. {page + 1})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— у тебя нет карточек редкости Эпическая и выше —\n"
    start = page * LIMIT
    end = start + LIMIT
    for cid, artist, artwork, rarity, count in cards[start:end]:
        base = CARD_PRICES.get(rarity, 0)
        min_bid = base // 2
        text += f"{rd(rarity)} <b>{html.escape(artwork)}</b> ×{count}\n   мин. ставка: {min_bid} 🪙\n"
        builder.button(text=f"Выставить {artwork[:18]}", callback_data=f"auction:pick:{cid}")
    if len(cards) > end:
        builder.button(text="➡️ Дальше", callback_data=f"auction:pick_page:{page + 1}")
    if page > 0:
        builder.button(text="⬅️ Назад", callback_data=f"auction:pick_page:{page - 1}")
    builder.button(text="⬅️ В меню", callback_data="auction:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("auction:pick:"))
async def cb_auction_pick(callback: CallbackQuery, state: FSMContext):
    cid = int(callback.data.split(":")[2])
    await state.update_data(card_id=cid)
    await state.set_state(AuctionMinBid.min_bid)
    await callback.message.answer("💰 Введи минимальную ставку в токенах (число):")
    await callback.answer()


@router.message(AuctionMinBid.min_bid, F.text.isdigit())
async def process_min_bid(message: Message, state: FSMContext, bot: Bot):
    price = int(message.text.strip())
    data = await state.get_data()
    await state.clear()
    if price <= 0:
        await message.answer("❌ Ставка должна быть больше 0.")
        return
    ends_at = (datetime.now() + timedelta(seconds=AUCTION_DURATION)).isoformat()
    res = await create_auction(message.from_user.id, data['card_id'], price, ends_at)
    if res == 'nocard':
        await message.answer("❌ Карточка не найдена в коллекции.")
    else:
        await message.answer(
            f"✅ Аукцион #{res} создан!\n"
            f"Мин. ставка: {price} 🪙\n"
            f"Завершится через 10 часов."
        )


@router.message(AuctionMinBid.min_bid)
async def process_min_bid_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.callback_query(F.data == "auction:browse")
async def cb_auction_browse(callback: CallbackQuery):
    await show_auction_browse(callback, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("auction:browse_page:"))
async def cb_auction_browse_page(callback: CallbackQuery):
    await show_auction_browse(callback, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_auction_browse(callback: CallbackQuery, page: int):
    auctions = await get_active_auctions(page * LIMIT, LIMIT)
    total = await count_active_auctions()
    pages = max(1, (total + LIMIT - 1) // LIMIT)
    text = f"🔎 <b>Текущие аукционы</b> (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not auctions:
        text += "— активных аукционов нет —\n"
    for a in auctions:
        aid, seller, cid, min_bid, cur_bid, bidder, ends, artist, artwork, rarity, username = a
        name = html.escape(artwork or "удалена")
        time_left = fmt_time_left(ends)
        if cur_bid > 0:
            text += f"{rd(rarity)} <b>{name}</b>\n   Текущая ставка: <b>{cur_bid}</b> 🪙 | Осталось: {time_left}\n"
        else:
            text += f"{rd(rarity)} <b>{name}</b>\n   Мин. ставка: {min_bid} 🪙 | Осталось: {time_left}\n"
        builder.button(text=f"Ставка на {name[:18]}", callback_data=f"auction:bid:{aid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"auction:browse_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"auction:browse_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="auction:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("auction:bid:"))
async def cb_auction_bid(callback: CallbackQuery, state: FSMContext):
    aid = int(callback.data.split(":")[2])
    await state.update_data(auction_id=aid)
    await state.set_state(AuctionBid.amount)
    await callback.message.answer("💰 Введи сумму ставки в токенах:")
    await callback.answer()


@router.message(AuctionBid.amount, F.text.isdigit())
async def process_bid(message: Message, state: FSMContext):
    amount = int(message.text.strip())
    data = await state.get_data()
    await state.clear()
    res = await place_bid(data['auction_id'], message.from_user.id, amount)
    if res == 'missing':
        await message.answer("❌ Аукцион не найден или уже завершён.")
    elif res == 'own':
        await message.answer("❌ Нельзя ставить на свой аукцион.")
    elif res == 'expired':
        await message.answer("❌ Аукцион истёк.")
    elif isinstance(res, tuple) and res[0] == 'low':
        await message.answer(f"❌ Минимальная ставка: {res[1]} 🪙. Попробуй ещё раз.")
    elif res == 'money':
        await message.answer("❌ Не хватает токенов.")
    else:
        await complete_daily_task(message.from_user.id, 'auction_bid_today')
        # Очки турнира
        from handlers.tournament import award_tournament_points
        await award_tournament_points(message.from_user.id, 'auction_bid')
        await message.answer(f"✅ Ставка {amount} 🪙 принята!")


@router.message(AuctionBid.amount)
async def process_bid_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.callback_query(F.data == "auction:my")
async def cb_auction_my(callback: CallbackQuery):
    await show_auction_my(callback, callback.from_user.id, 0)
    await callback.answer()


@router.callback_query(F.data.startswith("auction:my_page:"))
async def cb_auction_my_page(callback: CallbackQuery):
    await show_auction_my(callback, callback.from_user.id, int(callback.data.split(":")[2]))
    await callback.answer()


async def show_auction_my(callback: CallbackQuery, uid: int, page: int):
    auctions = await get_my_auctions(uid, page * LIMIT, LIMIT)
    total = await count_my_auctions(uid)
    pages = max(1, (total + LIMIT - 1) // LIMIT)
    text = f"🗂 <b>Мои аукционы</b> (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not auctions:
        text += "— аукционов нет —\n"
    for a in auctions:
        aid, cid, min_bid, cur_bid, bidder, ends, status, artist, artwork, rarity = a
        name = html.escape(artwork or "удалена")
        status_emoji = {'active': '🟢', 'sold': '✅', 'expired': '⏰'}.get(status, '⚪')
        if cur_bid > 0:
            text += f"{status_emoji} {rd(rarity)} <b>{name}</b>\n   Ставка: <b>{cur_bid}</b> 🪙 | {status}\n"
        else:
            text += f"{status_emoji} {rd(rarity)} <b>{name}</b>\n   Мин: {min_bid} 🪙 | {status}\n"
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"auction:my_page:{page - 1}")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"auction:my_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="auction:hub")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")