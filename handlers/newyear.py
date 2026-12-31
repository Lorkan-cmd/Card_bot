import html
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from config import (
    ADMIN_IDS, NY_TREE_SLOTS, NY_ITEM_NAMES, NY_CASES,
    NY_GLINTWEIN_PRICE, NY_GLOVES_PRICE, NY_SNOWBALL_RATE, NY_DUST_UPGRADE,
    NY_BELL_PRICE, NY_ELF_PRICE, NY_ELF_SNOWBALLS,
    NY_DAILY_TASKS, NY_ONCE_TASKS, NY_GARLAND_TASKS,
    RARITY_EMOJI, RARITY_NAMES
)
from database.db import (
    ny_status, ny_set_status, ny_available,
    ny_get_snow, ny_get_items, ny_get_item,
    ny_add_snow, ny_add_item, ny_spend_snow, ny_spend_item,
    ny_tree_view, ny_tree_collect, ny_tree_hang, ny_tree_take,
    ny_tasks_status, ny_task_done, ny_after_task, ny_check_streak_task,
    ny_buy, ny_use_glintwein, ny_upgrade_ball, ny_open_case,
    ny_throw_snowball, ny_throw_elf, ny_inc_throws, ny_gift_ball,
    get_user_by_identifier
)

router = Router()

NY_STATUS_NAMES = {
    'off': '⚫ Выключен (ивент убран)',
    'test': '🧪 Тест (только админы)',
    'paused': '⏸ Пауза',
    'live': '🌍 Работает у всех',
}

NY_ADMIN_ITEMS = [
    ('snow', '❄️ Снежинки'),
    ('ball_common', '🔴 Обычный шар'),
    ('ball_color', '🟣 Красочный шар'),
    ('ball_magic', '✨ Волшебный шар'),
    ('dust', '💫 Пыль'),
    ('snowball', '🌨 Снежки'),
    ('glintwein', '🍷 Глинтвейн'),
    ('gloves', '🧤 Перчатки'),
    ('bell', '🔔 Колокольчик'),
    ('elf', '🧝 Эльф-наёмник'),
]


class NyThrow(StatesGroup):
    target = State()


class NyGift(StatesGroup):
    target = State()


class NyAdminState(StatesGroup):
    identifier = State()
    item = State()
    amount = State()


def _reward_text(reward: dict) -> str:
    parts = []
    if reward.get('snow'):
        parts.append(f"{reward['snow']} ❄")
    for k, n in (reward.get('items') or {}).items():
        parts.append(f"{NY_ITEM_NAMES.get(k, k)} ×{n}")
    return ", ".join(parts) or "—"


async def _gate(callback: CallbackQuery) -> bool:
    if not await ny_available(callback.from_user.id):
        await callback.answer("🎄 Ивент сейчас недоступен", show_alert=True)
        return False
    return True


async def _send(target, text, builder):
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


# === Админ: статусы ивента ===
async def show_ny_admin(callback: CallbackQuery):
    st = await ny_status()
    text = (
        "🎄 <b>Новогодний ивент</b>\n\n"
        f"Статус: {NY_STATUS_NAMES.get(st, st)}\n\n"
        "🧪 Тест — ивент виден и работает только у админов.\n"
        "⏸ Пауза — никто не играет, доход ёлок заморожен.\n"
        "🌍 У всех — ивент открыт всем игрокам.\n"
        "⚫ Выключить — убрать ивент из бота.\n"
        "Карточки и коллекции игроков остаются."
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🧪 Запустить только у админа", callback_data="admin:ny_test")
    builder.button(text="⏸ Пауза", callback_data="admin:ny_pause")
    builder.button(text="🌍 Запустить ивент у всех", callback_data="admin:ny_live")
    builder.button(text="⚫ Выключить и убрать", callback_data="admin:ny_off")
    builder.button(text="🎁 Выдать снежинки / шары", callback_data="admin:ny_give")
    builder.button(text="➖ Списать снежинки / шары", callback_data="admin:ny_take")
    builder.button(text="⬅️ Назад в меню", callback_data="admin:menu")
    builder.adjust(1)
    await _send(callback, text, builder)
    await callback.answer()


async def cb_ny_set(callback: CallbackQuery, new_status: str):
    await ny_set_status(new_status)
    await show_ny_admin(callback)


# === Хаб ===
@router.message(Command("newyear"))
@router.message(F.text.lower().in_(["новый год", "🎄 новый год"]))
async def cmd_newyear(message: Message):
    if not await ny_available(message.from_user.id):
        await message.answer("🎄 Ивент сейчас недоступен")
        return
    await show_ny_hub(message, message.from_user.id)


async def show_ny_hub(target, uid: int):
    snow = await ny_get_snow(uid)
    tree = await ny_tree_view(uid)
    items = await ny_get_items(uid)
    balls = sum(1 for s in tree['slots'] if s)
    deco = (' + Garland' if tree['garland'] else '') + (' + ⭐' if tree['star'] else '')
    deco = deco.replace('Garland', '🎆')
    bell_note = " | 🔔 Автосбор" if items.get('bell') else ""
    text = (
        "🎄 <b>Новогодний ивент</b>\n\n"
        f"❄️ Снежинки: <b>{snow}</b>\n"
        f"🎄 Ёлка: {balls}/{NY_TREE_SLOTS} шаров{deco}\n"
        f"📈 Доход: <b>{tree['rate']}</b> ❄/час{bell_note}\n"
        f"🎁 Накопилось: <b>{tree['pending']}</b> ❄\n\n"
        f"🌨 Снежки: {items.get('snowball', 0)} | 💫 Пыль: {items.get('dust', 0)} | 🧝 Эльфы: {items.get('elf', 0)}"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text=f"🎁 Собрать ({tree['pending']} ❄)", callback_data="ny:collect")
    builder.button(text="🎄 Моя ёлка", callback_data="ny:tree")
    builder.button(text="📋 Задания", callback_data="ny:tasks")
    builder.button(text="🛒 Лавка", callback_data="ny:shop")
    builder.button(text="📦 Кейсы", callback_data="ny:cases")
    builder.button(text="🌨 Снежки", callback_data="ny:snow")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1, 2, 2, 1, 1)
    await _send(target, text, builder)


@router.callback_query(F.data == "ny:hub")
async def cb_hub(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_ny_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "ny:collect")
async def cb_collect(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    amount = await ny_tree_collect(uid)
    if amount <= 0:
        await callback.answer("🎁 Пока нечего собирать", show_alert=True)
        return
    if await ny_task_done(uid, 'ny_collect_tree'):
        await ny_after_task(uid)
    await callback.answer(f"✅ Собрано {amount} ❄")
    await show_ny_hub(callback, uid)


# === Ёлка ===
async def show_tree(target, uid: int):
    tree = await ny_tree_view(uid)
    text = f"🎄 <b>Моя ёлка</b>\n\n📈 {tree['rate']} ❄/час | 🎁 {tree['pending']} ❄\n\n"
    builder = InlineKeyboardBuilder()
    for i, s in enumerate(tree['slots']):
        if s:
            name = NY_ITEM_NAMES.get(s, s)
            text += f"{i + 1}. {name}\n"
            builder.button(text=f"{i + 1}. {name} ⚙️", callback_data=f"ny:slot:{i}")
        else:
            text += f"{i + 1}. — пусто —\n"
            builder.button(text=f"{i + 1}. Повесить шар", callback_data=f"ny:slot:{i}")
    gar = '✅' if tree['garland'] else f"⬜ ({NY_GARLAND_TASKS} заданий)"
    star = '✅' if tree['star'] else '⬜ (все 6 NG-карт)'
    text += f"\n🎆 Гирлянда: {gar}\n⭐ Звезда: {star}"
    builder.button(text="⬅️ Назад", callback_data="ny:hub")
    builder.adjust(1)
    await _send(target, text, builder)


@router.callback_query(F.data == "ny:tree")
async def cb_tree(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_tree(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("ny:slot:"))
async def cb_slot(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    idx = int(callback.data.split(":")[2])
    tree = await ny_tree_view(uid)
    if idx < 0 or idx >= len(tree['slots']):
        await callback.answer("❌ Неверный слот", show_alert=True)
        return
    cur = tree['slots'][idx]
    items = await ny_get_items(uid)
    text = (
        f"🎄 <b>Слот {idx + 1}</b>\n\n"
        f"Сейчас: {NY_ITEM_NAMES.get(cur, '— пусто —')}\n\nВыбери шар, чтобы повесить:"
    )
    builder = InlineKeyboardBuilder()
    for key in ('ball_common', 'ball_color', 'ball_magic'):
        n = items.get(key, 0)
        if n > 0:
            builder.button(text=f"{NY_ITEM_NAMES[key]} ({n})", callback_data=f"ny:hang:{idx}:{key}")
    if cur:
        builder.button(text="📤 Снять шар", callback_data=f"ny:take:{idx}")
    builder.button(text="⬅️ К ёлке", callback_data="ny:tree")
    builder.adjust(1)
    await _send(callback, text, builder)
    await callback.answer()


@router.callback_query(F.data.startswith("ny:hang:"))
async def cb_hang(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    parts = callback.data.split(":")
    idx, key = int(parts[2]), parts[3]
    res = await ny_tree_hang(uid, idx, key)
    if res == 'no_item':
        await callback.answer("❌ У тебя нет такого шара", show_alert=True)
        return
    if res != 'ok':
        await callback.answer("❌ Не удалось повесить", show_alert=True)
        return
    if await ny_task_done(uid, 'ny_hang_first'):
        await ny_after_task(uid)
    await callback.answer("✅ Шар повешен")
    await show_tree(callback, uid)


@router.callback_query(F.data.startswith("ny:take:"))
async def cb_take(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    idx = int(callback.data.split(":")[2])
    if await ny_tree_take(uid, idx) != 'ok':
        await callback.answer("❌ Слот пуст", show_alert=True)
        return
    await callback.answer("📤 Шар снят в инвентарь")
    await show_tree(callback, uid)


# === Задания ===
async def show_tasks(target, uid: int):
    await ny_check_streak_task(uid)
    st = await ny_tasks_status(uid)
    items = await ny_get_items(uid)
    text = "📋 <b>Новогодние задания</b>\n\n<b>Ежедневные:</b>\n"
    for k, info in NY_DAILY_TASKS.items():
        mark = "✅" if st['daily'].get(k) else "⬜"
        text += f"{mark} {info['name']} — {_reward_text(info['reward'])}\n"
    text += "\n<b>Разовые:</b>\n"
    for k, info in NY_ONCE_TASKS.items():
        mark = "✅" if st['once'].get(k) else "⬜"
        text += f"{mark} {info['name']} — {_reward_text(info['reward'])}\n"
    builder = InlineKeyboardBuilder()
    if items.get('glintwein', 0) > 0:
        builder.button(text=f"🍷 Глинтвейн — сброс заданий ({items['glintwein']})", callback_data="ny:glintwein")
    builder.button(text="⬅️ Назад", callback_data="ny:hub")
    builder.adjust(1)
    await _send(target, text, builder)


@router.callback_query(F.data == "ny:tasks")
async def cb_tasks(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_tasks(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "ny:glintwein")
async def cb_glintwein(callback: CallbackQuery):
    if not await _gate(callback):
        return
    if not await ny_use_glintwein(callback.from_user.id):
        await callback.answer("❌ Нет глинтвейна", show_alert=True)
        return
    await callback.answer("🍷 Ежедневные задания сброшены")
    await show_tasks(callback, callback.from_user.id)


# === Лавка ===
async def show_shop(target, uid: int):
    snow = await ny_get_snow(uid)
    items = await ny_get_items(uid)
    gloves = '✅ куплены' if items.get('gloves') else '— не куплены —'
    bell = '✅ куплен (автосбор)' if items.get('bell') else '— не куплен —'
    text = (
        f"🛒 <b>Новогодняя лавка</b>\n❄️ Баланс: <b>{snow}</b>\n\n"
        f"🍷 Глинтвейн — {NY_GLINTWEIN_PRICE} ❄ (сброс ежедневных заданий)\n"
        f"  В наличии: {items.get('glintwein', 0)}\n"
        f"🧤 Перчатки — {NY_GLOVES_PRICE} ❄ (разово, открывают снежки)\n"
        f"  {gloves}\n"
        f"🔔 Колокольчик — {NY_BELL_PRICE} ❄ (разово, автосбор с ёлки)\n"
        f"  {bell}\n"
        f"🧝 Эльф-наёмник — {NY_ELF_PRICE} ❄ (залп из {NY_ELF_SNOWBALLS} снежков)\n"
        f"  В наличии: {items.get('elf', 0)}\n"
        f"🌨 Снежки — 1 ❄ = {NY_SNOWBALL_RATE} шт\n"
        f"  В наличии: {items.get('snowball', 0)}\n\n"
        f"💫 Пыль: {items.get('dust', 0)} — {NY_DUST_UPGRADE} пыли = апгрейд шара"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text=f"🍷 Глинтвейн ({NY_GLINTWEIN_PRICE})", callback_data="ny:buy:glintwein:1")
    if not items.get('gloves'):
        builder.button(text=f"🧤 Перчатки ({NY_GLOVES_PRICE})", callback_data="ny:buy:gloves:1")
    if not items.get('bell'):
        builder.button(text=f"🔔 Колокольчик ({NY_BELL_PRICE})", callback_data="ny:buy:bell:1")
    builder.button(text=f"🧝 Эльф-наёмник ({NY_ELF_PRICE})", callback_data="ny:buy:elf:1")
    builder.button(text=f"🌨 Снежки ×{NY_SNOWBALL_RATE} (1 ❄)", callback_data="ny:buy:snowball:1")
    builder.button(text=f"🌨 Снежки ×{NY_SNOWBALL_RATE * 10} (10 ❄)", callback_data="ny:buy:snowball:10")
    for key in ('ball_common', 'ball_color'):
        if items.get(key, 0) > 0 and items.get('dust', 0) >= NY_DUST_UPGRADE:
            builder.button(text=f"💫 Апгрейд: {NY_ITEM_NAMES[key]}", callback_data=f"ny:upgrade:{key}")
    builder.button(text="⬅️ Назад", callback_data="ny:hub")
    builder.adjust(1)
    await _send(target, text, builder)


@router.callback_query(F.data == "ny:shop")
async def cb_shop(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_shop(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("ny:buy:"))
async def cb_buy(callback: CallbackQuery):
    if not await _gate(callback):
        return
    parts = callback.data.split(":")
    item = parts[2]
    packs = int(parts[3]) if len(parts) > 3 else 1
    res = await ny_buy(callback.from_user.id, item, packs)
    if res == 'no_snow':
        await callback.answer("❌ Не хватает снежинок", show_alert=True)
        return
    if res == 'have':
        await callback.answer("❌ Уже куплено", show_alert=True)
        return
    if res != 'ok':
        await callback.answer("❌ Покупка недоступна", show_alert=True)
        return
    await callback.answer("✅ Куплено")
    await show_shop(callback, callback.from_user.id)


@router.callback_query(F.data.startswith("ny:upgrade:"))
async def cb_upgrade(callback: CallbackQuery):
    if not await _gate(callback):
        return
    key = callback.data.split(":")[2]
    res = await ny_upgrade_ball(callback.from_user.id, key)
    if res == 'no_dust':
        await callback.answer(f"❌ Нужно {NY_DUST_UPGRADE} пыли", show_alert=True)
        return
    if res != 'ok':
        await callback.answer("❌ Апгрейд невозможен", show_alert=True)
        return
    await callback.answer("✨ Шар улучшен!")
    await show_shop(callback, callback.from_user.id)


# === Кейсы ===
async def show_cases(target, uid: int):
    snow = await ny_get_snow(uid)
    text = f"📦 <b>Новогодние кейсы</b>\n❄️ Баланс: <b>{snow}</b>\n\n"
    builder = InlineKeyboardBuilder()
    for key, cfg in NY_CASES.items():
        text += f"{cfg['name']} — <b>{cfg['price']}</b> ❄\n  Шанс NG-карты: {cfg['ng_chance']}%\n"
        builder.button(text=f"Открыть {cfg['name']} ({cfg['price']})", callback_data=f"ny:opencase:{key}")
    builder.button(text="⬅️ Назад", callback_data="ny:hub")
    builder.adjust(1)
    await _send(target, text, builder)


@router.callback_query(F.data == "ny:cases")
async def cb_cases(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_cases(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("ny:opencase:"))
async def cb_opencase(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    key = callback.data.split(":")[2]
    res = await ny_open_case(uid, key)
    if not res['ok']:
        await callback.answer("❌ Не хватает снежинок", show_alert=True)
        return
    name = NY_CASES[key]['name']
    text = f"📦 <b>{name}</b> открыт!\n\n" + ("\n".join(res['lines']) or "— пусто —")
    if res['card']:
        text += "\n\n" + res['card']
    await callback.message.answer(text, parse_mode="HTML")
    card = res.get('new_card')
    if card:
        cid, artist, artwork, image_url, rarity, _ = card
        rd = f"{RARITY_EMOJI.get(rarity, '⚪')} {RARITY_NAMES.get(rarity, rarity)}"
        try:
            await callback.message.answer_photo(
                photo=image_url,
                caption=f"🎴 <b>{html.escape(artwork)}</b>\n🎨 {html.escape(artist)}\n{rd}",
                parse_mode="HTML"
            )
        except Exception:
            pass
    await callback.answer()
    await show_cases(callback, uid)


# === Снежки ===
@router.callback_query(F.data == "ny:snow")
async def cb_snow(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    items = await ny_get_items(uid)
    text = (
        "🌨 <b>Снежки</b>\n\n"
        f"Снежков: <b>{items.get('snowball', 0)}</b>\n"
        f"Эльфов-наёмников: <b>{items.get('elf', 0)}</b>\n"
        f"Перчатки: {'✅' if items.get('gloves') else '❌ купи в лавке'}\n\n"
        "Обычный бросок: <b>+1 ❄ тебе и +1 ❄ цели</b>.\n"
        f"Эльф-наёмник: залп из {NY_ELF_SNOWBALLS} снежков "
        f"(<b>+{NY_ELF_SNOWBALLS} ❄ тебе и +{NY_ELF_SNOWBALLS} ❄ цели</b>).\n"
        "Лимит: 3 в одного человека (для обычных бросков) и 30 в сутки."
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🌨 Бросить снежок", callback_data="ny:throw")
    builder.button(text=f"🧝 Отправить эльфа ({NY_ELF_SNOWBALLS} снежков)", callback_data="ny:elf_throw")
    builder.button(text="🎁 Подарить шар", callback_data="ny:gift")
    builder.button(text="⬅️ Назад", callback_data="ny:hub")
    builder.adjust(1)
    await _send(callback, text, builder)
    await callback.answer()


@router.callback_query(F.data == "ny:throw")
async def cb_throw(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    items = await ny_get_items(uid)
    if not items.get('gloves'):
        await callback.answer("❌ Сначала купи перчатки в лавке", show_alert=True)
        return
    if not items.get('snowball'):
        await callback.answer("❌ Нет снежков, купи в лавке", show_alert=True)
        return
    await state.update_data(throw_mode='single')
    await state.set_state(NyThrow.target)
    await callback.message.answer("🌨 Введи @username или ID того, в кого бросить снежок:\n/cancel — отмена")
    await callback.answer()


@router.callback_query(F.data == "ny:elf_throw")
async def cb_elf_throw(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    items = await ny_get_items(uid)
    if not items.get('gloves'):
        await callback.answer("❌ Сначала купи перчатки в лавке", show_alert=True)
        return
    if items.get('elf', 0) < 1:
        await callback.answer("❌ У тебя нет эльфа-наёмника, купи в лавке", show_alert=True)
        return
    if items.get('snowball', 0) < NY_ELF_SNOWBALLS:
        await callback.answer(
            f"❌ Нужно минимум {NY_ELF_SNOWBALLS} снежков для залпа эльфа",
            show_alert=True
        )
        return
    await state.update_data(throw_mode='elf')
    await state.set_state(NyThrow.target)
    await callback.message.answer(
        f"🧝 Введи @username или ID цели для залпа эльфа ({NY_ELF_SNOWBALLS} снежков):\n/cancel — отмена"
    )
    await callback.answer()


@router.message(NyThrow.target, F.text)
async def process_throw(message: Message, state: FSMContext, bot: Bot):
    uid = message.from_user.id
    data = await state.get_data()
    mode = data.get('throw_mode', 'single')

    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Игрок не найден. Введи ещё раз или /cancel")
        return

    target = user[0]
    await state.clear()

    if mode == 'elf':
        res, total = await ny_throw_elf(uid, target)
        reasons = {
            'self': "❌ В себя эльфа отправлять нельзя",
            'no_gloves': "❌ Нужны перчатки",
            'no_elf': "❌ У тебя нет эльфа-наёмника",
            'no_snowball': f"❌ Нужно минимум {NY_ELF_SNOWBALLS} снежков",
            'day_limit': "❌ Не хватает дневного лимита бросков (макс. 30 в сутки)",
        }
        if res != 'ok':
            await message.answer(reasons.get(res, "❌ Не удалось отправить эльфа"))
            return

        await ny_task_done(uid, 'ny_throw1')
        if total >= 10:
            await ny_task_done(uid, 'ny_throw10')
        if total >= 50:
            await ny_task_done(uid, 'ny_throw50')
        await ny_after_task(uid)

        await message.answer(
            f"🧝 Эльф-наёмник обрушил залп из {NY_ELF_SNOWBALLS} снежков на {user[2]}!\n"
            f"Вы оба получили <b>+{NY_ELF_SNOWBALLS} ❄</b>",
            parse_mode="HTML"
        )
        try:
            await bot.send_message(
                target,
                f"🧝 В тебя прилетел залп из {NY_ELF_SNOWBALLS} снежков от эльфа {message.from_user.first_name}!\n"
                f"Ты получил <b>+{NY_ELF_SNOWBALLS} ❄</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass
        return

    res = await ny_throw_snowball(uid, target)
    reasons = {
        'self': "❌ В себя бросать нельзя",
        'no_gloves': "❌ Нужны перчатки",
        'no_snowball': "❌ Нет снежков",
        'day_limit': "❌ Лимит 30 бросков в сутки",
        'target_limit': "❌ В этого игрока уже 3 броска сегодня",
    }
    if res != 'ok':
        await message.answer(reasons.get(res, "❌ Не удалось бросить"))
        return

    total = await ny_inc_throws(uid)
    await ny_task_done(uid, 'ny_throw1')
    if total >= 10:
        await ny_task_done(uid, 'ny_throw10')
    if total >= 50:
        await ny_task_done(uid, 'ny_throw50')
    await ny_after_task(uid)

    await message.answer(f"🌨 Снежок полетел в {user[2]}! Вы оба получили <b>+1 ❄</b>", parse_mode="HTML")
    try:
        await bot.send_message(
            target,
            f"🌨 В тебя прилетел снежок от {message.from_user.first_name}!\nТы получил <b>+1 ❄</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass


@router.message(NyThrow.target)
async def process_throw_invalid(message: Message):
    await message.answer("❌ Введи @username или ID текстом.")


# === Дарение шара ===
@router.callback_query(F.data == "ny:gift")
async def cb_gift(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    items = await ny_get_items(callback.from_user.id)
    if not any(items.get(k) for k in ('ball_common', 'ball_color', 'ball_magic')):
        await callback.answer("❌ У тебя нет шаров", show_alert=True)
        return
    await state.set_state(NyGift.target)
    await callback.message.answer("🎁 Введи @username или ID, кому подарить шар:\n/cancel — отмена")
    await callback.answer()


@router.message(NyGift.target, F.text)
async def process_gift_target(message: Message, state: FSMContext):
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Игрок не найден. Введи ещё раз или /cancel")
        return
    if user[0] == message.from_user.id:
        await message.answer("❌ Себе дарить нельзя. Введи другого:")
        return
    await state.update_data(target=user[0], name=user[2])
    items = await ny_get_items(message.from_user.id)
    builder = InlineKeyboardBuilder()
    for key in ('ball_common', 'ball_color', 'ball_magic'):
        n = items.get(key, 0)
        if n > 0:
            builder.button(text=f"{NY_ITEM_NAMES[key]} ({n})", callback_data=f"ny:giftsend:{key}")
    builder.button(text="❌ Отмена", callback_data="ny:giftcancel")
    builder.adjust(1)
    await message.answer(f"🎁 Какой шар подарить {user[2]}?", reply_markup=builder.as_markup())


@router.message(NyGift.target)
async def process_gift_invalid(message: Message):
    await message.answer("❌ Введи @username или ID текстом.")


@router.callback_query(F.data.startswith("ny:giftsend:"))
async def cb_gift_send(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    target = data.get('target')
    if not target:
        await callback.answer("❌ Действие истекло", show_alert=True)
        return
    key = callback.data.split(":")[2]
    res = await ny_gift_ball(callback.from_user.id, target, key)
    await state.clear()
    if res != 'ok':
        await callback.answer("❌ Не удалось подарить", show_alert=True)
        return
    await callback.message.answer(f"✅ {NY_ITEM_NAMES[key]} подарен игроку {data.get('name')}")
    try:
        await bot.send_message(
            target,
            f"🎁 Тебе подарили {NY_ITEM_NAMES[key]}!\nПовесь его на свою ёлку 🎄",
            parse_mode="HTML"
        )
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data == "ny:giftcancel")
async def cb_gift_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("❌ Дарение отменено.")
    await callback.answer()


# === Админ: выдача / списание НГ-ресурсов ===
async def cb_ny_admin_start(callback: CallbackQuery, state: FSMContext, mode: str):
    await state.update_data(ny_mode=mode)
    await state.set_state(NyAdminState.identifier)
    title = "🎁 Выдача" if mode == 'give' else "➖ Списание"
    await callback.message.answer(
        f"{title} НГ-ресурсов\n\nВведи @username или ID игрока:\n/cancel — отмена"
    )
    await callback.answer()


@router.message(NyAdminState.identifier, F.text)
async def process_ny_admin_identifier(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Игрок не найден. Введи ещё раз или /cancel")
        return
    await state.update_data(target=user[0], target_name=user[2])
    await state.set_state(NyAdminState.item)
    snow = await ny_get_snow(user[0])
    items = await ny_get_items(user[0])
    text = f"✅ {user[2]} (@{user[1] or user[0]})\n\n❄️ Снежинки: <b>{snow}</b>\n"
    builder = InlineKeyboardBuilder()
    for key, label in NY_ADMIN_ITEMS:
        if key != 'snow':
            text += f"{label}: {items.get(key, 0)}\n"
        builder.button(text=label, callback_data=f"admin:ny_item:{key}")
    builder.button(text="❌ Отмена", callback_data="admin:ny_cancel")
    builder.adjust(1)
    text += "\nВыбери ресурс:"
    await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


async def cb_ny_admin_item(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    if await state.get_state() != NyAdminState.item.state:
        await callback.answer("❌ Действие истекло, начни заново", show_alert=True)
        return
    key = callback.data.split(":")[2]
    labels = dict(NY_ADMIN_ITEMS)
    if key not in labels:
        await callback.answer("❌ Неизвестный ресурс", show_alert=True)
        return
    await state.update_data(item=key)
    await state.set_state(NyAdminState.amount)
    await callback.message.answer(f"{labels[key]}\n\nВведи количество (число):")
    await callback.answer()


@router.message(NyAdminState.amount, F.text.isdigit())
async def process_ny_admin_amount(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    data = await state.get_data()
    await state.clear()
    target = data.get('target')
    key = data.get('item')
    mode = data.get('ny_mode', 'give')
    if not target or not key:
        await message.answer("❌ Действие истекло, начни заново.")
        return
    n = int(message.text.strip())
    if n <= 0:
        await message.answer("❌ Количество должно быть больше 0.")
        return
    label = dict(NY_ADMIN_ITEMS).get(key, key)
    if mode == 'give':
        if key == 'snow':
            await ny_add_snow(target, n)
        else:
            await ny_add_item(target, key, n)
        action = "Выдано"
    else:
        if key == 'snow':
            ok = await ny_spend_snow(target, n)
        else:
            ok = await ny_spend_item(target, key, n)
        if not ok:
            await message.answer(f"❌ У игрока #{target} недостаточно этого ресурса.")
            return
        action = "Списано"
    if key == 'snow':
        bal = await ny_get_snow(target)
    else:
        bal = await ny_get_item(target, key)
    await message.answer(
        f"✅ {action}: {label} ×<b>{n}</b>\n"
        f"Игрок: #{target} ({data.get('target_name')})\n"
        f"Остаток: <b>{bal}</b>",
        parse_mode="HTML"
    )


async def cb_ny_admin_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("❌ Операция отменена.")
    await callback.answer()


@router.message(NyAdminState.identifier)
async def process_ny_admin_identifier_invalid(message: Message):
    await message.answer("❌ Введи @username или ID текстом.")


@router.message(NyAdminState.item)
async def process_ny_admin_item_invalid(message: Message):
    await message.answer("❌ Выбери ресурс кнопкой выше или нажми Отмена.")


@router.message(NyAdminState.amount)
async def process_ny_admin_amount_invalid(message: Message):
    await message.answer("❌ Введи целое положительное число.")