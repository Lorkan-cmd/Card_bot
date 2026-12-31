from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from config import ADMIN_IDS, RARITY_EMOJI, RARITY_NAMES, RARITY_ORDER
from database.db import (
    add_card, get_card_by_id,
    get_total_users, get_premium_users, get_active_users_today,
    get_total_cards_count, get_total_issued_cards, get_unique_issued_cards,
    get_cards_by_rarity, get_users_list, get_user_profile_stats,
    get_cards_list, delete_card, update_card,
    add_tokens, spend_tokens, get_user_by_identifier, get_all_users_for_broadcast,
    toggle_user_ban, get_user_ban_status, set_premium, set_forced_card,
    set_daily_streak, check_achievements, ACHIEVEMENTS,
    create_promo_code, get_all_promo_codes, count_promo_codes,
    delete_promo_code, generate_promo_code, PROMO_REWARD_TYPES
)
from handlers.events import (
    cb_admin_events, cb_admin_events_seasonal, cb_admin_events_sale,
    cb_seasonal_create, cb_seasonal_toggle, cb_seasonal_delete,
    cb_sale_create, cb_sale_stop, cb_sale_delete
)
from handlers.newyear import (
    show_ny_admin, cb_ny_set,
    cb_ny_admin_start, cb_ny_admin_item, cb_ny_admin_cancel
)
router = Router()

VALID_RARITIES = ['common', 'uncommon', 'rare', 'epic', 'legendary', 'mythical', 'divine', 'secret',
                  'astral', 'absolute', 'forbidden']
RARITY_HINT = ("common / uncommon / rare / epic / legendary / mythical / divine / secret / "
               "astral / absolute / forbidden")


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


ADMIN_SECTIONS = [
    ("📊 Статистика бота", "stats"),
    ("👥 Пользователи", "users"),
    ("🎟️ Промокоды", "promo"),
    ("🎴 Карточки", "cards"),
    ("🎉 Ивенты", "events"),
    ("🎄 НГ-ивент", "ny"),
    ("⚔️ ПвП ивент", "pvp"),
    ("✉️ Сообщение юзеру", "message"),
    ("🪙 Начислить токены", "tokens"),
    ("➖ Списать токены", "tokens_sub"),
    ("🎯 Карточка юзеру", "force_card"),
    ("📅 Серия дней", "streak"),
    ("🔒 Блокировка", "block"),
    ("📢 Рассылка", "broadcast"),
]
SECTION_NAMES = {
    "users": "Список пользователей",
    "promo": "Промокоды",
    "message": "Личное сообщение",
    "events": "Ивенты",
    "tokens": "Начисление токенов",
    "tokens_sub": "Списание токенов",
    "force_card": "Выдача карточки",
    "streak": "Серия дней",
    "block": "Блокировка",
    "broadcast": "Рассылка",
}


class AddCardState(StatesGroup):
    artist = State()
    artwork = State()
    image = State()
    rarity = State()


class EditCardState(StatesGroup):
    value = State()


class BroadcastState(StatesGroup):
    content = State()


class TokenState(StatesGroup):
    identifier = State()
    amount = State()


class TokenSubState(StatesGroup):
    identifier = State()
    amount = State()


class ForceCardState(StatesGroup):
    identifier = State()


class StreakState(StatesGroup):
    identifier = State()
    days = State()


class MessageUserState(StatesGroup):
    text = State()


class SetPremiumState(StatesGroup):
    user_id = State()
    level = State()
    days = State()


class AdminPromoState(StatesGroup):
    mode = State()
    code = State()
    reward_type = State()
    reward_value = State()
    max_uses = State()
    expires_days = State()


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ У тебя нет прав администратора")
        return
    await show_admin_menu(message)


def build_admin_menu_kb() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for text, key in ADMIN_SECTIONS:
        builder.button(text=text, callback_data=f"admin:{key}")
    builder.adjust(2)
    return builder


async def show_admin_menu(target):
    kb = build_admin_menu_kb().as_markup()
    if isinstance(target, Message):
        await target.answer("🛠️ <b>Админ-панель</b>\nВыбери раздел:", reply_markup=kb, parse_mode="HTML")
    else:
        await target.message.edit_text("🛠️ <b>Админ-панель</b>\nВыбери раздел:", reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "admin:menu")
async def cb_admin_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    await show_admin_menu(callback)
    await callback.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data.startswith("admin:"))
async def cb_admin(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    parts = callback.data.split(":")
    section = parts[1]
    if section == "stats":
        await show_admin_stats(callback)
        await callback.answer()
        return
    if section == "users":
        await show_users_list(callback, 0)
        await callback.answer()
        return
    if section == "users_page":
        await show_users_list(callback, int(parts[2]))
        await callback.answer()
        return
    if section == "user_profile":
        await show_user_profile(callback, int(parts[2]))
        await callback.answer()
        return
    if section == "cards":
        await cb_cards_menu(callback)
        return
    if section == "cards_create":
        await cb_cards_create(callback, state)
        return
    if section == "cards_edit_list":
        await show_cards_list_for_edit(callback, 0)
        await callback.answer()
        return
    if section == "cards_edit_page":
        await show_cards_list_for_edit(callback, int(parts[2]))
        await callback.answer()
        return
    if section == "cards_edit":
        await cb_cards_edit(callback)
        return
    if section == "cards_edit_field":
        await cb_cards_edit_field(callback, state)
        return
    if section == "cards_delete_list":
        await show_cards_list_for_delete(callback, 0)
        await callback.answer()
        return
    if section == "cards_delete_page":
        await show_cards_list_for_delete(callback, int(parts[2]))
        await callback.answer()
        return
    if section == "cards_delete_confirm":
        await cb_cards_delete_confirm(callback)
        return
    if section == "cards_delete_execute":
        await cb_cards_delete_execute(callback)
        return
    if section == "events":
        await cb_admin_events(callback)
        return
    if section == "events_seasonal":
        await cb_admin_events_seasonal(callback)
        return
    if section == "events_sale":
        await cb_admin_events_sale(callback)
        return
    if section == "seasonal_create":
        await cb_seasonal_create(callback, state)
        return
    if section == "seasonal_toggle":
        await cb_seasonal_toggle(callback)
        return
    if section == "seasonal_delete":
        await cb_seasonal_delete(callback)
        return
    if section == "sale_create":
        await cb_sale_create(callback, state)
        return
    if section == "sale_stop":
        await cb_sale_stop(callback)
        return
    if section == "sale_delete":
        await cb_sale_delete(callback)
        return
    if section == "tournament":
        from handlers.tournament import cb_admin_tournament
        await cb_admin_tournament(callback)
        return
    if section == "tournament_create":
        from handlers.tournament import cb_tournament_create
        await cb_tournament_create(callback, state)
        return
    if section == "tournament_delete":
        from handlers.tournament import cb_tournament_delete
        await cb_tournament_delete(callback)
        return
    if section == "lottery":
        from handlers.lottery import cb_admin_lottery
        await cb_admin_lottery(callback)
        return
    if section == "lottery_create":
        from handlers.lottery import cb_lottery_create
        await cb_lottery_create(callback, state)
        return
    if section == "lottery_delete":
        from handlers.lottery import cb_lottery_delete
        await cb_lottery_delete(callback)
        return
    if section == "lottery_prize":
        from handlers.lottery import cb_lottery_prize
        await cb_lottery_prize(callback, state)
        return
    if section == "promo":
        await cb_admin_promo(callback)
        return
    if section == "promo_create":
        await cb_admin_promo_create(callback, state)
        return
    if section == "promo_mode":
        await cb_admin_promo_mode(callback, state)
        return
    if section == "promo_reward":
        await cb_admin_promo_reward(callback, state)
        return
    if section == "promo_list":
        await cb_admin_promo_list(callback)
        return
    if section == "promo_list_page":
        await cb_admin_promo_list_page(callback, int(parts[2]))
        return
    if section == "promo_delete":
        await cb_admin_promo_delete(callback, int(parts[2]))
        return
    if section == "broadcast":
        await cb_broadcast_start(callback, state)
        return
    if section == "tokens":
        await cb_tokens_start(callback, state)
        return
    if section == "tokens_user":
        await cb_tokens_user_from_profile(callback, state)
        return
    if section == "tokens_sub":
        await cb_tokens_sub_start(callback, state)
        return
    if section == "tokens_sub_user":
        await cb_tokens_sub_user_from_profile(callback, state)
        return
    if section == "force_card":
        await cb_force_card_start(callback, state)
        return
    if section == "force_card_page":
        await show_force_card_list(callback, int(parts[2]))
        await callback.answer()
        return
    if section == "force_card_pick":
        await cb_force_card_pick(callback, state)
        return
    if section == "force_card_cancel":
        await state.clear()
        await callback.message.answer("❌ Выдача карточки отменена.")
        await callback.answer()
        return
    if section == "streak":
        await cb_streak_start(callback, state)
        return
    if section == "streak_user":
        await cb_streak_user_from_profile(callback, state)
        return
    if section == "message":
        await show_users_list(callback, 0)
        await callback.answer()
        return
    if section == "block":
        await show_users_list(callback, 0)
        await callback.answer()
        return
    if section == "message_user":
        await cb_message_user_start(callback, state)
        return
    if section == "block_user":
        await cb_toggle_ban(callback)
        return
    if section == "ny":
        await show_ny_admin(callback)
        return
    if section == "ny_test":
        await cb_ny_set(callback, 'test')
        return
    if section == "ny_pause":
        await cb_ny_set(callback, 'paused')
        return
    if section == "ny_live":
        await cb_ny_set(callback, 'live')
        return
    if section == "ny_off":
        await cb_ny_set(callback, 'off')
        return
    if section == "ny_give":
        await cb_ny_admin_start(callback, state, 'give')
        return
    if section == "ny_take":
        await cb_ny_admin_start(callback, state, 'take')
        return
    if section == "ny_item":
        await cb_ny_admin_item(callback, state)
        return
    if section == "ny_cancel":
        await cb_ny_admin_cancel(callback, state)
        return
    if section == "pvp":
        await show_pvp_admin(callback)
        return
    if section == "pvp_test":
        await cb_pvp_set(callback, 'test')
        return
    if section == "pvp_live":
        await cb_pvp_set(callback, 'live')
        return
    if section == "pvp_off":
        await cb_pvp_set(callback, 'off')
        return
    name = SECTION_NAMES.get(section, section)
    await callback.answer(f"🚧 «{name}» — в разработке", show_alert=True)



async def show_admin_stats(callback: CallbackQuery):
    total_users = await get_total_users()
    premium = await get_premium_users()
    active_today = await get_active_users_today()
    total_cards = await get_total_cards_count()
    issued = await get_total_issued_cards()
    unique_issued = await get_unique_issued_cards()
    cards_by_rarity = await get_cards_by_rarity()
    text = (
        "📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей: <b>{total_users}</b>\n"
        f"   🌟 Активных за 24ч: {active_today}\n"
        f"   💎 Премиум: {premium}\n\n"
        f"🎴 Карточек в базе: <b>{total_cards}</b>\n"
        f"   📤 Всего выдано: {issued}\n"
        f"   🔎 Уникальных выдано: {unique_issued}\n\n"
        "✨ <b>Карточки по редкостям:</b>\n"
    )
    for rarity in RARITY_ORDER:
        emoji = RARITY_EMOJI.get(rarity, '⚪')
        name = RARITY_NAMES.get(rarity, rarity.capitalize())
        count = cards_by_rarity.get(rarity, 0)
        text += f"{emoji} {name}: <b>{count}</b>\n"
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Обновить", callback_data="admin:stats")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def show_users_list(callback: CallbackQuery, page: int):
    limit = 10
    offset = page * limit
    users = await get_users_list(offset, limit)
    total = await get_total_users()
    total_pages = max(1, (total + limit - 1) // limit)
    if not users:
        text = "👥 Список пользователей пуст."
    else:
        text = f"👥 <b>Пользователи</b> (стр. {page + 1}/{total_pages})\n\n"
        for u in users:
            uid, username, fname, reg, prem = u
            username = f"@{username}" if username else "—"
            prem_icon = "💎 " if prem else ""
            text += f"{prem_icon}<b>{uid}</b> {username} ({fname})\n"
    builder = InlineKeyboardBuilder()
    for u in users:
        uid = u[0]
        username = u[1] or str(uid)
        builder.button(text=f"👤 {username}", callback_data=f"admin:user_profile:{uid}")
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append({"text": "⬅️", "callback_data": f"admin:users_page:{page - 1}"})
        nav.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
        if page < total_pages - 1:
            nav.append({"text": "➡️", "callback_data": f"admin:users_page:{page + 1}"})
        for b in nav:
            builder.button(text=b["text"], callback_data=b["callback_data"])
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1, 3, 1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def show_user_profile(callback: CallbackQuery, target_uid: int):
    stats = await get_user_profile_stats(target_uid)
    if not stats:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    u = stats["user"]
    uid = u[0]
    username = u[1] or ""
    fname = u[2] or ""
    reg = u[3]
    prem = u[4]
    username = f"@{username}" if username else "—"
    is_banned = await get_user_ban_status(uid)
    ban_status = "🔒 Заблокирован" if is_banned else "✅ Активен"
    text = (
        f"👤 <b>Профиль пользователя</b>\n\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"👤 Username: {username}\n"
        f"📛 Имя: {fname}\n"
        f"📅 Регистрация: {reg}\n"
        f"💎 Премиум: {'Да' if prem else 'Нет'}\n"
        f"🔐 Статус: {ban_status}\n\n"
        f"🎴 Карточек всего: <b>{stats['total_cards']}</b>\n"
        f"🔎 Уникальных: <b>{stats['unique_cards']}</b>\n"
        f"🕒 Последняя активность: {stats['last_active'] or '—'}\n\n"
        f"✨ <b>По редкостям:</b>\n"
    )
    has_rarity = False
    for rarity in RARITY_ORDER:
        emoji = RARITY_EMOJI.get(rarity, '⚪')
        name = RARITY_NAMES.get(rarity, rarity.capitalize())
        count = stats["rarity_stats"].get(rarity, 0)
        if count > 0:
            text += f"{emoji} {name}: {count}\n"
            has_rarity = True
    if not has_rarity:
        text += "— пусто —\n"
    builder = InlineKeyboardBuilder()
    if is_banned:
        builder.button(text="✅ Разблокировать", callback_data=f"admin:block_user:{uid}")
    else:
        builder.button(text="🔒 Заблокировать", callback_data=f"admin:block_user:{uid}")
    builder.button(text="✉️ Написать", callback_data=f"admin:message_user:{uid}")
    builder.button(text="🪙 Токены", callback_data=f"admin:tokens_user:{uid}")
    builder.button(text="➖ Списать", callback_data=f"admin:tokens_sub_user:{uid}")
    builder.button(text="📅 Серия", callback_data=f"admin:streak_user:{uid}")
    builder.button(text="⬅️ К списку", callback_data="admin:users")
    builder.button(text="⬅️ В меню", callback_data="admin:menu")
    builder.adjust(3, 2, 2)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_cards_menu(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Создать карточку", callback_data="admin:cards_create")
    builder.button(text="✏️ Изменить карточку", callback_data="admin:cards_edit_list")
    builder.button(text="🗑️ Удалить карточку", callback_data="admin:cards_delete_list")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    try:
        await callback.message.edit_text(
            "🎴 <b>Управление карточками</b>\nВыбери действие:",
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    except Exception:
        await callback.message.answer(
            "🎴 <b>Управление карточками</b>\nВыбери действие:",
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    await callback.answer()


async def cb_cards_create(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddCardState.artist)
    await callback.message.answer("🎨 Введи имя художника:")
    await callback.answer()


async def show_cards_list_for_edit(callback: CallbackQuery, page: int):
    limit = 10
    offset = page * limit
    cards = await get_cards_list(offset, limit)
    total = await get_total_cards_count()
    total_pages = max(1, (total + limit - 1) // limit)
    if not cards:
        text = "🎴 Карточек в базе нет."
    else:
        text = f"✏️ <b>Выбери карточку для изменения</b> (стр. {page + 1}/{total_pages})\n\n"
        for c in cards:
            cid, artist, artwork, rarity = c
            emoji = RARITY_EMOJI.get(rarity, '⚪')
            text += f"{emoji} <b>#{cid}</b> {artwork} ({artist})\n"
    builder = InlineKeyboardBuilder()
    for c in cards:
        cid = c[0]
        artwork = c[2][:20]
        builder.button(text=f"✏️ #{cid} {artwork}", callback_data=f"admin:cards_edit:{cid}")
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append({"text": "⬅️", "callback_data": f"admin:cards_edit_page:{page - 1}"})
        nav.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
        if page < total_pages - 1:
            nav.append({"text": "➡️", "callback_data": f"admin:cards_edit_page:{page + 1}"})
        for b in nav:
            builder.button(text=b["text"], callback_data=b["callback_data"])
    builder.button(text="⬅️ Назад", callback_data="admin:cards")
    builder.adjust(1, 3, 1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_cards_edit(callback: CallbackQuery):
    card_id = int(callback.data.split(":")[2])
    card = await get_card_by_id(card_id)
    if not card:
        await callback.answer("Карточка не найдена", show_alert=True)
        return
    cid, artist, artwork, image_url, rarity, _ = card
    rarity_display = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity.capitalize())}"
    text = (
        f"✏️ <b>Редактирование карточки #{cid}</b>\n\n"
        f"🎨 Художник: {artist}\n"
        f"🖼️ Название: {artwork}\n"
        f"✨ Редкость: {rarity_display}\n\n"
        f"Что изменить?"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🎨 Художник", callback_data=f"admin:cards_edit_field:{card_id}:artist")
    builder.button(text="🖼️ Название", callback_data=f"admin:cards_edit_field:{card_id}:artwork")
    builder.button(text="🔗 Изображение", callback_data=f"admin:cards_edit_field:{card_id}:image")
    builder.button(text="✨ Редкость", callback_data=f"admin:cards_edit_field:{card_id}:rarity")
    builder.button(text="⬅️ Назад к списку", callback_data="admin:cards_edit_list")
    builder.adjust(1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


async def cb_cards_edit_field(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    card_id = int(parts[2])
    field = parts[3]
    field_names = {
        'artist': '🎨 Художник',
        'artwork': '🖼️ Название',
        'image': '🔗 Изображение (URL или фото)',
        'rarity': '✨ Редкость'
    }
    await state.update_data(card_id=card_id, field=field)
    await state.set_state(EditCardState.value)
    await callback.message.answer(f"Введи новое значение для: {field_names[field]}")
    await callback.answer()


@router.message(EditCardState.value, F.photo)
async def process_edit_image(message: Message, state: FSMContext):
    photo = message.photo[-1]
    data = await state.get_data()
    await update_card(data['card_id'], image_url=photo.file_id)
    await state.clear()
    await message.answer("✅ Изображение обновлено!")


@router.message(EditCardState.value, F.text & ~F.text.startswith("/"))
async def process_edit_text(message: Message, state: FSMContext):
    data = await state.get_data()
    field = data['field']
    value = message.text.strip()
    if field == 'rarity':
        if value.lower() not in VALID_RARITIES:
            await message.answer("❌ Неверная редкость. Выбери:\n" + RARITY_HINT)
            return
        value = value.lower()
    await update_card(data['card_id'], **{field: value})
    await state.clear()
    await message.answer("✅ Поле обновлено!")


async def show_cards_list_for_delete(callback: CallbackQuery, page: int):
    limit = 10
    offset = page * limit
    cards = await get_cards_list(offset, limit)
    total = await get_total_cards_count()
    total_pages = max(1, (total + limit - 1) // limit)
    if not cards:
        text = "🎴 Карточек в базе нет."
    else:
        text = f"🗑️ <b>Выбери карточку для удаления</b> (стр. {page + 1}/{total_pages})\n\n"
        for c in cards:
            cid, artist, artwork, rarity = c
            emoji = RARITY_EMOJI.get(rarity, '⚪')
            text += f"{emoji} <b>#{cid}</b> {artwork} ({artist})\n"
    builder = InlineKeyboardBuilder()
    for c in cards:
        cid = c[0]
        artwork = c[2][:20]
        builder.button(text=f"🗑️ #{cid} {artwork}", callback_data=f"admin:cards_delete_confirm:{cid}")
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append({"text": "⬅️", "callback_data": f"admin:cards_delete_page:{page - 1}"})
        nav.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
        if page < total_pages - 1:
            nav.append({"text": "➡️", "callback_data": f"admin:cards_delete_page:{page + 1}"})
        for b in nav:
            builder.button(text=b["text"], callback_data=b["callback_data"])
    builder.button(text="⬅️ Назад", callback_data="admin:cards")
    builder.adjust(1, 3, 1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_cards_delete_confirm(callback: CallbackQuery):
    card_id = int(callback.data.split(":")[2])
    card = await get_card_by_id(card_id)
    if not card:
        await callback.answer("Карточка не найдена", show_alert=True)
        return
    cid, artist, artwork, image_url, rarity, _ = card
    rarity_display = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity.capitalize())}"
    text = (
        f"⚠️ <b>Удаление карточки #{cid}</b>\n\n"
        f"{rarity_display} <b>{artwork}</b>\n"
        f"🎨 {artist}\n\n"
        f"Выбери способ удаления:"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑️ Полностью (и у юзеров)", callback_data=f"admin:cards_delete_execute:{card_id}:full")
    builder.button(text="📦 Только из базы (у юзеров останется)",
                   callback_data=f"admin:cards_delete_execute:{card_id}:keep")
    builder.button(text="❌ Отмена", callback_data="admin:cards_delete_list")
    builder.adjust(1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


async def cb_cards_delete_execute(callback: CallbackQuery):
    parts = callback.data.split(":")
    card_id = int(parts[2])
    mode = parts[3]
    keep_user_cards = (mode == "keep")
    try:
        await delete_card(card_id, keep_user_cards)
    except Exception as e:
        await callback.answer(f"❌ Ошибка удаления: {e}", show_alert=True)
        return
    mode_text = "полностью" if not keep_user_cards else "только из базы (у юзеров осталась)"
    await callback.message.answer(f"✅ Карточка #{card_id} удалена {mode_text}!")
    await callback.answer()


@router.message(Command("add_card"))
async def cmd_add_card(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ У тебя нет прав администратора")
        return
    await state.set_state(AddCardState.artist)
    await message.answer("🎨 Введи имя художника:")


@router.message(AddCardState.artist)
async def process_artist(message: Message, state: FSMContext):
    await state.update_data(artist=message.text.strip())
    await state.set_state(AddCardState.artwork)
    await message.answer("🖼️ Введи название арта:")


@router.message(AddCardState.artwork)
async def process_artwork(message: Message, state: FSMContext):
    await state.update_data(artwork=message.text.strip())
    await state.set_state(AddCardState.image)
    await message.answer("🔗 Отправь ссылку на изображение (URL) или перешли фото:")


@router.message(AddCardState.image, F.photo)
async def process_image_photo(message: Message, state: FSMContext):
    photo = message.photo[-1]
    await state.update_data(image_url=photo.file_id, is_file=True)
    await state.set_state(AddCardState.rarity)
    await message.answer("✨ Выбери редкость:\n" + RARITY_HINT)


@router.message(AddCardState.image, F.text)
async def process_image_url(message: Message, state: FSMContext):
    await state.update_data(image_url=message.text.strip(), is_file=False)
    await state.set_state(AddCardState.rarity)
    await message.answer("✨ Выбери редкость:\n" + RARITY_HINT)


@router.message(AddCardState.rarity)
async def process_rarity(message: Message, state: FSMContext):
    rarity = message.text.strip().lower()
    if rarity not in VALID_RARITIES:
        await message.answer("❌ Неверная редкость. Выбери:\n" + RARITY_HINT)
        return
    data = await state.get_data()
    card_id = await add_card(
        artist_name=data['artist'],
        artwork_name=data['artwork'],
        image_url=data['image_url'],
        rarity=rarity
    )
    await state.clear()
    await message.answer(f"✅ Карточка #{card_id} добавлена!\n\n{data['artist']} — {data['artwork']}")


# === Промокоды ===
async def cb_admin_promo(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Создать промокод", callback_data="admin:promo_create")
    builder.button(text="📋 Список промокодов", callback_data="admin:promo_list")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    try:
        await callback.message.edit_text(
            "🎟️ <b>Управление промокодами</b>\n\nВыбери действие:",
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    except Exception:
        await callback.message.answer(
            "🎟️ <b>Управление промокодами</b>\n\nВыбери действие:",
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    await callback.answer()


async def cb_admin_promo_create(callback: CallbackQuery, state: FSMContext):
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Ввести код вручную", callback_data="admin:promo_mode:manual")
    builder.button(text="🎲 Сгенерировать автоматически", callback_data="admin:promo_mode:auto")
    builder.button(text="⬅️ Назад", callback_data="admin:promo")
    builder.adjust(1)
    await callback.message.edit_text(
        "🎟️ <b>Создание промокода</b>\n\nВыбери способ:",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


async def cb_admin_promo_mode(callback: CallbackQuery, state: FSMContext):
    mode = callback.data.split(":")[2]
    await state.update_data(mode=mode)
    if mode == 'manual':
        await state.set_state(AdminPromoState.code)
        await callback.message.answer("✏️ Введи код промокода (латиница и цифры):")
    else:
        code = generate_promo_code(8)
        await state.update_data(code=code)
        await state.set_state(AdminPromoState.reward_type)
        await callback.message.answer(f"🎲 Сгенерирован код: <b>{code}</b>\n\nВыбери тип награды:", parse_mode="HTML")
        await show_reward_types(callback.message)
    await callback.answer()


@router.message(AdminPromoState.code, F.text)
async def process_promo_code(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    if not code.isalnum():
        await message.answer("❌ Код должен содержать только латинские буквы и цифры.")
        return
    await state.update_data(code=code)
    await state.set_state(AdminPromoState.reward_type)
    await message.answer("🎁 Выбери тип награды:")
    await show_reward_types(message)


async def show_reward_types(message: Message):
    builder = InlineKeyboardBuilder()
    for key, name in PROMO_REWARD_TYPES.items():
        builder.button(text=name, callback_data=f"admin:promo_reward:{key}")
    builder.adjust(2)
    await message.answer("Выбери тип:", reply_markup=builder.as_markup())


async def cb_admin_promo_reward(callback: CallbackQuery, state: FSMContext):
    reward_type = callback.data.split(":")[2]
    await state.update_data(reward_type=reward_type)
    await state.set_state(AdminPromoState.reward_value)
    reward_name = PROMO_REWARD_TYPES[reward_type]
    if reward_type == 'tokens':
        await callback.message.answer(f"💰 Введи количество токенов для {reward_name}:")
    elif reward_type in ('propusk', 'package'):
        await callback.message.answer(f"📦 Введи количество для {reward_name}:")
    elif reward_type in ('timer', 'golden_timer'):
        await state.update_data(reward_value=1)
        await state.set_state(AdminPromoState.max_uses)
        await callback.message.answer("🔢 Введи максимальное количество использований (0 = без лимита):")
        return
    elif reward_type.startswith('set_'):
        await callback.message.answer(f"🎁 Введи количество наборов для {reward_name}:")
    elif reward_type.startswith('case_'):
        await callback.message.answer(f"📦 Введи количество кейсов для {reward_name}:")
    elif reward_type.startswith('premium_'):
        await callback.message.answer("💎 Введи количество дней премиума (0 = навсегда):")
    elif reward_type == 'random_card':
        await callback.message.answer("🎴 Введи максимальный индекс редкости (0=секретная, 7=обычная; новые редкости не входят):")
    await callback.answer()


@router.message(AdminPromoState.reward_value, F.text.isdigit())
async def process_promo_reward_value(message: Message, state: FSMContext):
    value = int(message.text.strip())
    if value < 0:
        await message.answer("❌ Значение должно быть >= 0.")
        return
    await state.update_data(reward_value=value)
    await state.set_state(AdminPromoState.max_uses)
    await message.answer("🔢 Введи максимальное количество использований (0 = без лимита):")


@router.message(AdminPromoState.reward_value)
async def process_promo_reward_value_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.message(AdminPromoState.max_uses, F.text.isdigit())
async def process_promo_max_uses(message: Message, state: FSMContext):
    max_uses = int(message.text.strip())
    await state.update_data(max_uses=max_uses)
    await state.set_state(AdminPromoState.expires_days)
    await message.answer("📅 Введи срок действия в днях (0 = бессрочно):")


@router.message(AdminPromoState.max_uses)
async def process_promo_max_uses_invalid(message: Message):
    await message.answer("❌ Введи только число.")


@router.message(AdminPromoState.expires_days, F.text.isdigit())
async def process_promo_expires(message: Message, state: FSMContext):
    expires_days = int(message.text.strip())
    data = await state.get_data()
    await state.clear()
    code = data['code']
    reward_type = data['reward_type']
    reward_value = data['reward_value']
    max_uses = data['max_uses']
    result = await create_promo_code(code, reward_type, reward_value, max_uses, expires_days)
    if result == 'ok':
        reward_name = PROMO_REWARD_TYPES.get(reward_type, reward_type)
        expires_text = f"{expires_days} дней" if expires_days > 0 else "бессрочно"
        uses_text = f"{max_uses} использований" if max_uses > 0 else "без лимита"
        await message.answer(
            f"✅ <b>Промокод создан!</b>\n\n"
            f"🎟️ Код: <code>{code}</code>\n"
            f"🎁 Награда: {reward_name} ({reward_value})\n"
            f"🔢 Лимит: {uses_text}\n"
            f"📅 Срок: {expires_text}",
            parse_mode="HTML"
        )
    else:
        await message.answer("❌ Промокод с таким кодом уже существует.")


@router.message(AdminPromoState.expires_days)
async def process_promo_expires_invalid(message: Message):
    await message.answer("❌ Введи только число.")


async def cb_admin_promo_list(callback: CallbackQuery):
    await show_promo_list(callback, 0)
    await callback.answer()


async def cb_admin_promo_list_page(callback: CallbackQuery, page: int):
    await show_promo_list(callback, page)
    await callback.answer()


async def show_promo_list(callback: CallbackQuery, page: int):
    limit = 10
    offset = page * limit
    promos = await get_all_promo_codes(offset, limit)
    total = await count_promo_codes()
    pages = max(1, (total + limit - 1) // limit)
    text = f"📋 <b>Список промокодов</b> (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not promos:
        text += "— промокодов нет —\n"
    else:
        for pid, code, reward_type, reward_value, max_uses, used_count, expires_at in promos:
            reward_name = PROMO_REWARD_TYPES.get(reward_type, reward_type)
            uses_text = f"{used_count}/{max_uses}" if max_uses > 0 else f"{used_count}/∞"
            expires_text = expires_at[:10] if expires_at else "∞"
            text += f"🎟️ <b>{code}</b>\n"
            text += f"   {reward_name} ({reward_value}) | {uses_text} | до {expires_text}\n\n"
            builder.button(text=f"🗑️ Удалить {code}", callback_data=f"admin:promo_delete:{pid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"admin:promo_list_page:{page - 1}")
        builder.button(text=f"{page + 1}/{pages}", callback_data="noop")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"admin:promo_list_page:{page + 1}")
    builder.button(text="⬅️ Назад", callback_data="admin:promo")
    builder.adjust(1, 3, 1)
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_admin_promo_delete(callback: CallbackQuery, promo_id: int):
    await delete_promo_code(promo_id)
    await callback.answer("✅ Промокод удалён")
    await show_promo_list(callback, 0)


# === Рассылка ===
async def cb_broadcast_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BroadcastState.content)
    await callback.message.answer(
        "📢 Новая рассылка\n\n"
        "Отправь сообщение, которое получат все пользователи.\n"
        "Поддерживается: текст, фото, стикер.\n\n"
        "Для отмены напиши /cancel"
    )
    await callback.answer()


@router.message(BroadcastState.content, F.text)
async def process_broadcast_text(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await send_broadcast(message, bot, content_type='text', text=message.text)


@router.message(BroadcastState.content, F.photo)
async def process_broadcast_photo(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    photo = message.photo[-1]
    caption = message.caption or ""
    await send_broadcast(message, bot, content_type='photo', file_id=photo.file_id, caption=caption)


@router.message(BroadcastState.content, F.sticker)
async def process_broadcast_sticker(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await send_broadcast(message, bot, content_type='sticker', file_id=message.sticker.file_id)


async def send_broadcast(message: Message, bot: Bot, content_type: str, **kwargs):
    await message.answer("⏳ Запуск рассылки...\nЭто может занять некоторое время.")
    users = await get_all_users_for_broadcast()
    success_count = 0
    error_count = 0
    for user_id in users:
        try:
            if content_type == 'text':
                try:
                    await bot.send_message(user_id, kwargs['text'], parse_mode="HTML")
                except Exception:
                    await bot.send_message(user_id, kwargs['text'])
            elif content_type == 'photo':
                await bot.send_photo(user_id, kwargs['file_id'], caption=kwargs.get('caption', ''))
            elif content_type == 'sticker':
                await bot.send_sticker(user_id, kwargs['file_id'])
            success_count += 1
        except Exception:
            error_count += 1
    await message.answer(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📤 Успешно отправлено: {success_count}\n"
        f"❌ Ошибок (заблокировали бота): {error_count}",
        parse_mode="HTML"
    )


# === Начисление токенов ===
async def cb_tokens_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TokenState.identifier)
    await callback.message.answer(
        "🪙 <b>Начисление токенов</b>\n\n"
        "Введи ID пользователя или его @username:",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(TokenState.identifier, F.text)
async def process_token_identifier(message: Message, state: FSMContext):
    identifier = message.text.strip()
    user = await get_user_by_identifier(identifier)
    if not user:
        await message.answer(
            "❌ Пользователь с таким ID или username не найден в базе.\nПопробуй еще раз или напиши /cancel")
        return
    user_id, username, first_name, current_tokens = user
    username = f"@{username}" if username else "Не указан"
    await state.update_data(target_user_id=user_id)
    await state.set_state(TokenState.amount)
    await message.answer(
        f"✅ Пользователь найден:\n"
        f"👤 {first_name} ({username})\n"
        f"💰 Текущий баланс: {current_tokens} токенов\n\n"
        f"Введи количество токенов для начисления (например: 100):"
    )


@router.message(TokenState.amount, F.text.isdigit())
async def process_token_amount(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = data['target_user_id']
    amount = int(message.text.strip())
    if amount <= 0:
        await message.answer("❌ Количество должно быть больше 0. Введи заново:")
        return
    await add_tokens(user_id, amount)
    await state.clear()
    user = await get_user_by_identifier(str(user_id))
    new_balance = user[3] if user else amount
    await message.answer(
        f"✅ <b>Успешно!</b>\n\n"
        f"Начислено: <b>{amount}</b> токенов.\n"
        f"Новый баланс пользователя: <b>{new_balance}</b> токенов.",
        parse_mode="HTML"
    )


@router.message(TokenState.amount, ~F.text.isdigit())
async def process_token_amount_invalid(message: Message):
    await message.answer("❌ Введи только число. Попробуй еще раз:")


async def cb_tokens_user_from_profile(callback: CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=user_id)
    await state.set_state(TokenState.amount)
    await callback.message.answer(
        f"🪙 <b>Начисление токенов пользователю #{user_id}</b>\n\n"
        f"Введи количество токенов для начисления:",
        parse_mode="HTML"
    )
    await callback.answer()


# === Списание токенов ===
async def cb_tokens_sub_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TokenSubState.identifier)
    await callback.message.answer(
        "➖ <b>Списание токенов</b>\n\nВведи ID пользователя или его @username:",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(TokenSubState.identifier, F.text)
async def process_sub_identifier(message: Message, state: FSMContext):
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Пользователь не найден. Введи ещё раз или /cancel")
        return
    user_id, username, first_name, current_tokens = user
    await state.update_data(target_user_id=user_id)
    await state.set_state(TokenSubState.amount)
    await message.answer(
        f"✅ {first_name} (@{username or user_id})\n"
        f"💰 Баланс: {current_tokens} 🪙\n\n"
        f"Введи сумму для списания:"
    )


@router.message(TokenSubState.amount, F.text.isdigit())
async def process_sub_amount(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = data['target_user_id']
    amount = int(message.text.strip())
    if amount <= 0:
        await message.answer("❌ Сумма должна быть больше 0.")
        return
    ok = await spend_tokens(user_id, amount)
    if not ok:
        u = await get_user_by_identifier(str(user_id))
        await message.answer(f"❌ Недостаточно токенов. Баланс: {u[3] if u else 0} 🪙.")
        return
    await state.clear()
    u = await get_user_by_identifier(str(user_id))
    await message.answer(
        f"✅ Списано <b>{amount}</b> 🪙 у #{user_id}.\n"
        f"Новый баланс: <b>{u[3] if u else 0}</b> 🪙",
        parse_mode="HTML"
    )


@router.message(TokenSubState.amount)
async def process_sub_amount_invalid(message: Message):
    await message.answer("❌ Введи только число.")


async def cb_tokens_sub_user_from_profile(callback: CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=user_id)
    await state.set_state(TokenSubState.amount)
    await callback.message.answer(
        f"➖ <b>Списание токенов у #{user_id}</b>\n\nВведи сумму для списания:",
        parse_mode="HTML"
    )
    await callback.answer()


# === Выдача карточки юзеру ===
async def cb_force_card_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ForceCardState.identifier)
    await callback.message.answer("🎯 Введи @username или ID пользователя, которому выдать карточку:")
    await callback.answer()


@router.message(ForceCardState.identifier, F.text)
async def process_force_identifier(message: Message, state: FSMContext):
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Пользователь не найден. Введи ещё раз или /cancel")
        return
    await state.update_data(target_user_id=user[0])
    await message.answer(f"✅ Пользователь: {user[2]} (@{user[1] or user[0]})\nТеперь выбери карточку:")
    await show_force_card_list(message, 0)


async def show_force_card_list(target, page: int):
    limit = 10
    cards = await get_cards_list(page * limit, limit)
    total = await get_total_cards_count()
    pages = max(1, (total + limit - 1) // limit)
    text = f"🎯 <b>Выбери карточку для выдачи</b> (стр. {page + 1}/{pages})\n\n"
    builder = InlineKeyboardBuilder()
    if not cards:
        text += "— карточек нет —\n"
    for cid, artist, artwork, rarity in cards:
        emoji = RARITY_EMOJI.get(rarity, '⚪')
        text += f"{emoji} <b>#{cid}</b> {artwork} ({artist})\n"
        builder.button(text=f"🎯 #{cid} {artwork[:18]}", callback_data=f"admin:force_card_pick:{cid}")
    if pages > 1:
        if page > 0:
            builder.button(text="⬅️", callback_data=f"admin:force_card_page:{page - 1}")
        builder.button(text=f"{page + 1}/{pages}", callback_data="noop")
        if page < pages - 1:
            builder.button(text="➡️", callback_data=f"admin:force_card_page:{page + 1}")
    builder.button(text="❌ Отмена", callback_data="admin:force_card_cancel")
    builder.adjust(1, 3, 1)
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_force_card_pick(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    target = data.get('target_user_id')
    if not target:
        await callback.answer("❌ Действие истекло, начни заново", show_alert=True)
        return
    card_id = int(callback.data.split(":")[2])
    card = await get_card_by_id(card_id)
    if not card:
        await callback.answer("❌ Карточка не найдена", show_alert=True)
        return
    await set_forced_card(target, card_id)
    await state.clear()
    await callback.message.answer(
        f"✅ Карточка #{card_id} будет выдана пользователю #{target} "
        f"при следующем /collect (без уведомления)."
    )
    await callback.answer()


# === Серия дней ===
async def cb_streak_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(StreakState.identifier)
    await callback.message.answer("📅 Введи @username или ID пользователя:")
    await callback.answer()


@router.message(StreakState.identifier, F.text)
async def process_streak_identifier(message: Message, state: FSMContext):
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Пользователь не найден. Введи ещё раз или /cancel")
        return
    await state.update_data(target_user_id=user[0])
    await state.set_state(StreakState.days)
    await message.answer(
        f"✅ {user[2]} (@{user[1] or user[0]})\n\n"
        f"Введи серию дней (число, 0 = сбросить):"
    )


@router.message(StreakState.days, F.text.isdigit())
async def process_streak_days(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data['target_user_id']
    days = int(message.text.strip())
    await state.clear()
    ok = await set_daily_streak(uid, days)
    if not ok:
        await message.answer("❌ Не удалось установить серию (пользователь не найден).")
        return
    unlocked = await check_achievements(uid)
    text = f"✅ Серия установлена: <b>{days}</b> дн. для #{uid}"
    if unlocked:
        names = ", ".join(ACHIEVEMENTS[k]['name'] for k in unlocked)
        text += f"\n🏆 Достижения: {names}"
    await message.answer(text, parse_mode="HTML")


@router.message(StreakState.days)
async def process_streak_days_invalid(message: Message):
    await message.answer("❌ Введи только число.")


async def cb_streak_user_from_profile(callback: CallbackQuery, state: FSMContext):
    uid = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=uid)
    await state.set_state(StreakState.days)
    await callback.message.answer(
        f"📅 <b>Серия дней для #{uid}</b>\n\nВведи число дней (0 = сбросить):",
        parse_mode="HTML"
    )
    await callback.answer()


# === Сообщение юзеру ===
async def cb_message_user_start(callback: CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=user_id)
    await state.set_state(MessageUserState.text)
    await callback.message.answer(
        f"✉️ <b>Личное сообщение пользователю #{user_id}</b>\n\n"
        f"Введи текст сообщения:",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(MessageUserState.text, F.text)
async def process_message_user(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    user_id = data['target_user_id']
    text = message.text
    await state.clear()
    try:
        await bot.send_message(user_id, text)
        await message.answer(f"✅ Сообщение отправлено пользователю #{user_id}")
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить сообщение: {e}")


# === Блокировка ===
async def cb_toggle_ban(callback: CallbackQuery):
    user_id = int(callback.data.split(":")[2])
    new_status = await toggle_user_ban(user_id)
    if new_status is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    await show_user_profile(callback, user_id)
    await callback.answer()


# === Отмена ===
@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        return
    await state.clear()
    await message.answer("❌ Действие отменено.")


PVP_STATUS_NAMES = {
    'off': '⚫ Выключен',
    'test': '🧪 Тест (только админы)',
    'live': '🌍 Работает у всех',
}


async def show_pvp_admin(callback: CallbackQuery):
    from database.db import pvp_status, ny_status
    st = await pvp_status()
    ny_st = await ny_status()

    ny_text = "✅ НГ активен" if ny_st in ('live', 'test') else "❌ НГ выключен"

    text = (
        "⚔️ <b>ПвП ивент</b>\n\n"
        f"Статус PvP: {PVP_STATUS_NAMES.get(st, st)}\n"
        f"Статус НГ: {ny_text}\n\n"
        "⚠️ PvP работает только когда НГ активен.\n"
        "Отключение PvP не влияет на НГ.\n\n"
        "🧪 Тест — PvP виден только админам.\n"
        "🌍 У всех — PvP открыт всем игрокам.\n"
        "⚫ Выключить — убрать PvP из бота."
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🧪 Запустить только у админа", callback_data="admin:pvp_test")
    builder.button(text="🌍 Запустить у всех", callback_data="admin:pvp_live")
    builder.button(text="⚫ Выключить", callback_data="admin:pvp_off")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


async def cb_pvp_set(callback: CallbackQuery, new_status: str):
    from database.db import pvp_set_status
    await pvp_set_status(new_status)
    await show_pvp_admin(callback)


@router.message(F.text.lower().in_(["админ", "🛠 админ"]))
async def text_admin(message: Message):
    await cmd_admin(message)


@router.message(EditCardState.value)
async def edit_card_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Редактирование отменено.")


@router.message(BroadcastState.content)
async def broadcast_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Рассылка отменена.")


@router.message(TokenState.identifier)
@router.message(TokenState.amount)
async def token_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Начисление токенов отменено.")


@router.message(TokenSubState.identifier)
@router.message(TokenSubState.amount)
async def token_sub_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Списание токенов отменено.")


@router.message(ForceCardState.identifier)
async def force_card_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Выдача карточки отменена.")


@router.message(StreakState.identifier)
@router.message(StreakState.days)
async def streak_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Установка серии отменена.")


@router.message(MessageUserState.text)
async def message_user_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Отправка сообщения отменена.")


@router.message(SetPremiumState.user_id)
@router.message(SetPremiumState.level)
@router.message(SetPremiumState.days)
async def set_premium_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Установка премиума отменена.")


@router.message(AdminPromoState.code)
@router.message(AdminPromoState.reward_value)
@router.message(AdminPromoState.max_uses)
@router.message(AdminPromoState.expires_days)
async def promo_admin_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Создание промокода отменено.")