import html
import random
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.db import (
    get_user, update_last_collect,
    add_card_to_user, get_user_cards_count, get_total_cards_count,
    get_effective_cooldown, get_market_state, add_tokens, use_propusk,
    complete_daily_task, increment_cards_today, get_cards_today,
    get_mage_boost, set_mage_boost, get_premium_level,
    get_random_card_by_rarity_with_bonus, multiply_tokens_by_premium,
    get_active_seasonal_events, get_card_by_id,
    check_achievements, ACHIEVEMENTS,
    get_forced_card, clear_forced_card
)
from config import RARITY_EMOJI, RARITY_NAMES, CARD_PRICES

router = Router()


def fmt_cd(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}ч {m}м"


async def handle_collect(message: Message):
    uid = message.from_user.id
    user = await get_user(uid)
    if not user:
        await message.answer("Сначала нажми /start")
        return
    cooldown = await get_effective_cooldown(uid)
    state = await get_market_state(uid)
    propusk = state[1] if state else 0
    packages = state[4] if state else 0
    last_collect = user[5]
    if last_collect:
        next_time = datetime.fromisoformat(last_collect) + timedelta(seconds=cooldown)
        if datetime.now() < next_time:
            remaining = int((next_time - datetime.now()).total_seconds())
            builder = InlineKeyboardBuilder()
            if propusk > 0:
                builder.button(text=f"⚡ Использовать пропуск ({propusk})", callback_data="use_propusk")
                builder.adjust(1)
            await message.answer(
                f"⏳ Следующий арт можно получить через {fmt_cd(remaining)}",
                reply_markup=builder.as_markup() if propusk > 0 else None
            )
            return
    draws = 1 + packages
    mage = await get_mage_boost(uid)
    if mage:
        draws += 1
        await set_mage_boost(uid, False)
    level = await get_premium_level(uid)
    seasonal_events = await get_active_seasonal_events()
    forced_id = await get_forced_card(uid)
    cards = []
    seasonal_cards = []
    total_tokens = 0
    for idx in range(draws):
        if idx == 0 and forced_id:
            await clear_forced_card(uid)
            fcard = await get_card_by_id(forced_id)
            if fcard:
                cid, artist, artwork, image_url, rarity, _ = fcard
                await add_card_to_user(uid, cid)
                price = CARD_PRICES.get(rarity, 0)
                price = await multiply_tokens_by_premium(uid, price)
                total_tokens += price
                cards.append((artwork, artist, image_url, rarity, price))
                continue
        seasonal_dropped = False
        for event in seasonal_events:
            eid, ename, card_id, chance, starts, ends = event
            if random.random() * 100 < chance:
                card = await get_card_by_id(card_id)
                if card:
                    cid, artist, artwork, image_url, rarity, _ = card
                    await add_card_to_user(uid, cid)
                    price = CARD_PRICES.get(rarity, 0)
                    price = await multiply_tokens_by_premium(uid, price)
                    total_tokens += price
                    seasonal_cards.append((artwork, artist, image_url, rarity, price, ename))
                    seasonal_dropped = True
                    break
        if seasonal_dropped:
            continue
        card = await get_random_card_by_rarity_with_bonus(level)
        if not card:
            break
        cid, artist, artwork, image_url, rarity, _ = card
        await add_card_to_user(uid, cid)
        price = CARD_PRICES.get(rarity, 0)
        price = await multiply_tokens_by_premium(uid, price)
        total_tokens += price
        cards.append((artwork, artist, image_url, rarity, price))
    if not cards and not seasonal_cards:
        await message.answer("😔 Пока в коллекции нет карточек. Администратор скоро добавит!")
        return
    await add_tokens(uid, total_tokens)
    await update_last_collect(uid)
    from handlers.tournament import award_tournament_points
    await award_tournament_points(uid, 'collect')
    await increment_cards_today(uid)
    cards_count = await get_cards_today(uid)
    await complete_daily_task(uid, 'first_card_today')
    if cards_count >= 3:
        await complete_daily_task(uid, 'three_cards_today')
    user_count = await get_user_cards_count(uid)
    total_count = await get_total_cards_count()
    all_cards = cards + seasonal_cards
    from database.db import ny_available, ny_task_done, ny_after_task
    if await ny_available(uid):
        got = {c[3] for c in all_cards}
        if got - {'common', 'uncommon'}:
            await ny_task_done(uid, 'ny_rare_card')
        if got & {'mythical', 'divine', 'secret', 'astral', 'absolute', 'forbidden'}:
            await ny_task_done(uid, 'ny_card_myth')
        await ny_after_task(uid)
    if len(all_cards) == 1:
        artwork, artist, image_url, rarity, price = all_cards[0][:5]
        rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"
        caption = (
            f"🎴 <b>Новая карточка!</b>\n\n<b>{html.escape(artwork)}</b>\n"
            f"🎨 Художник: {html.escape(artist)}\n✨ Редкость: {rd}\n"
            f"🪙 +{price} токенов\n\n📊 В коллекции: {user_count} / {total_count}"
        )
        if len(all_cards[0]) > 5:
            caption += f"\n\n🎄 <b>Сезонный ивент: {all_cards[0][5]}</b>"
        await message.answer_photo(photo=image_url, caption=caption, parse_mode="HTML")
    else:
        media = []
        lines = []
        for i, c in enumerate(all_cards, 1):
            artwork, artist, image_url, rarity, price = c[:5]
            rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"
            safe_art = html.escape(artwork)
            safe_artist = html.escape(artist)
            event_name = c[5] if len(c) > 5 else None
            caption = f"<b>{safe_art}</b>\n{rd}\n🪙 +{price}"
            if event_name:
                caption += f"\n🎄 {event_name}"
            media.append(InputMediaPhoto(media=image_url, caption=caption, parse_mode="HTML"))
            line = f"{i}. {rd} <b>{safe_art}</b> — {safe_artist} (+{price} 🪙)"
            if event_name:
                line += " 🎄"
            lines.append(line)
        for i in range(0, len(media), 10):
            await message.answer_media_group(media=media[i:i + 10])
        await message.answer(
            f"📦 <b>Получено карточек: {len(all_cards)}</b>\n\n"
            + "\n".join(lines)
            + f"\n\n🪙 Всего токенов: <b>+{total_tokens}</b>\n"
              f"📊 В коллекции: {user_count} / {total_count}",
            parse_mode="HTML"
        )
    unlocked = await check_achievements(uid)
    if unlocked:
        names = ", ".join(ACHIEVEMENTS[k]['name'] for k in unlocked)
        await message.answer(f"🏆 <b>Новое достижение:</b> {names}", parse_mode="HTML")


@router.message(Command("collect"))
async def cmd_collect(message: Message):
    await handle_collect(message)


@router.message(F.text.lower().in_(["арт", "🎴 арт"]))
async def text_collect(message: Message):
    await handle_collect(message)


@router.callback_query(F.data == "use_propusk")
async def cb_use_propusk(callback: CallbackQuery):
    ok = await use_propusk(callback.from_user.id)
    if ok:
        await callback.message.edit_text("⚡ Пропуск использован! Кулдаун сброшен. Жми /collect или «арт».")
    else:
        await callback.answer("❌ У тебя нет пропусков", show_alert=True)
        return
    await callback.answer()