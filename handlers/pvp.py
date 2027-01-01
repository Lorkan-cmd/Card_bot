import json
import random
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config import (
    PVP_SNOWMEN_CLASSES, PVP_SNOWMAN_PRICES, PVP_TEAM_SIZE,
    PVP_REWARD_WIN, PVP_REWARD_LOSE, PVP_REWARD_PER_KILL, PVP_REWARD_PER_SURVIVE,
    PVP_CHEST_DROPS, PVP_UPGRADE_TOKEN_START_LEVEL, NY_ITEM_NAMES
)
from database.db import (
    get_user_by_identifier, ny_get_snow, ny_spend_snow, ny_add_snow,
    pvp_available, pvp_status,
    ny_get_winner_tokens, ny_add_winner_tokens, ny_spend_winner_tokens,
    ny_add_chests, ny_get_chests, ny_spend_chests,
    pvp_set_snowman_name, pvp_get_snowman_name,
    pvp_leaderboard_wins, pvp_leaderboard_streak, pvp_leaderboard_best_snowman
)
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()

# ВАЖНО: константы ДО их использования в функциях!
UPGRADE_COSTS = [10, 30, 60, 120, 200, 300, 400, 500, 600, 800]


class PvpChallenge(StatesGroup):
    target = State()


class PvpSnowmanName(StatesGroup):
    snowman_id = State()
    name = State()


# === Проверка доступа ===
async def _gate(target) -> bool:
    uid = target.from_user.id
    if not await pvp_available(uid):
        ny_st = await pvp_status()
        msg = (
            "⚔️ PvP сейчас недоступен.\n\n"
            "• НГ-ивент должен быть активен\n"
            f"• Статус PvP: {ny_st}"
        )
        if isinstance(target, Message):
            await target.answer(msg)
        else:
            await target.message.answer(msg)
        return False
    return True


# === Главное меню ===
@router.message(Command("pvp"))
@router.message(F.text == "⚔️ Снежная битва")
async def cmd_pvp(message: Message):
    if not await _gate(message):
        return
    await show_pvp_menu(message, message.from_user.id)


async def show_pvp_menu(target, uid: int):
    snow = await ny_get_snow(uid)
    tokens = await ny_get_winner_tokens(uid)
    chests = await ny_get_chests(uid)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM pvp_snowmen WHERE user_id = ?", (uid,)) as cur:
            owned = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM pvp_teams WHERE user_id = ?", (uid,)) as cur:
            team = (await cur.fetchone())[0]
        async with db.execute("SELECT wins, losses, win_streak FROM pvp_stats WHERE user_id = ?", (uid,)) as cur:
            row = await cur.fetchone()
    wins, losses, streak = row if row else (0, 0, 0)

    text = (
        "⚔️ <b>Снежная битва</b>\n\n"
        f"❄️ Снежинки: <b>{snow}</b>\n"
        f"🏅 Жетоны: <b>{tokens}</b>\n"
        f"🎁 Шкатулки: <b>{chests}</b>\n\n"
        f"🎴 Снеговиков: <b>{owned}</b>\n"
        f"👥 В команде: <b>{team}/{PVP_TEAM_SIZE}</b>\n\n"
        f"🏆 Победы: <b>{wins}</b> | 💀 Поражения: <b>{losses}</b>\n"
        f"🔥 Серия: <b>{streak}</b>"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Магазин снеговиков", callback_data="pvp:shop")
    builder.button(text="🎴 Моя коллекция", callback_data="pvp:collection")
    builder.button(text="👥 Команда", callback_data="pvp:team")
    builder.button(text="⚔️ Начать бой", callback_data="pvp:battle_start")
    builder.button(text="🎁 Открыть шкатулку", callback_data="pvp:chest_open")
    builder.button(text="🏆 Лидерборд", callback_data="pvp:leaderboard")
    builder.button(text="📊 Статистика", callback_data="pvp:stats")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(2)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        try:
            await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "pvp:menu")
async def cb_pvp_menu(callback: CallbackQuery):
    if not await _gate(callback):
        return
    await show_pvp_menu(callback, callback.from_user.id)
    await callback.answer()


# === Магазин ===
@router.callback_query(F.data == "pvp:shop")
async def pvp_shop(callback: CallbackQuery):
    if not await _gate(callback):
        return
    snow = await ny_get_snow(callback.from_user.id)
    text = f"🛒 <b>Магазин снеговиков</b>\n❄️ Баланс: <b>{snow}</b>\n\n"
    builder = InlineKeyboardBuilder()
    for key, cfg in PVP_SNOWMEN_CLASSES.items():
        price = PVP_SNOWMAN_PRICES[key]
        text += f"{cfg['emoji']} <b>{cfg['name']}</b> — {price} ❄\n"
        text += f"   ❤️ {cfg['hp']} | 🛡️ {cfg['armor']} | ⚔️ {cfg['damage']}\n\n"
        builder.button(text=f"Купить {cfg['name']} ({price} ❄)", callback_data=f"pvp:buy:{key}")
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("pvp:buy:"))
async def pvp_buy(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    class_key = callback.data.split(":")[2]
    price = PVP_SNOWMAN_PRICES[class_key]
    cfg = PVP_SNOWMEN_CLASSES[class_key]

    if not await ny_spend_snow(callback.from_user.id, price):
        await callback.answer(f"❌ Не хватает снежинок (нужно {price})", show_alert=True)
        return

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO pvp_snowmen (user_id, class_key, hp, max_hp, armor, max_armor, damage, speed, level) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
            (callback.from_user.id, class_key, cfg['hp'], cfg['hp'], cfg['armor'], cfg['armor'], cfg['damage'],
             cfg['speed'])
        )
        await db.commit()
        async with db.execute("SELECT last_insert_rowid()") as cur:
            snowman_id = (await cur.fetchone())[0]

    await state.update_data(snowman_id=snowman_id, class_key=class_key)
    await state.set_state(PvpSnowmanName.name)
    await callback.message.answer(
        f"✅ Куплен {cfg['name']}!\n\n"
        f"Дай ему имя (до 20 символов):\n"
        f"Имя увидят все игроки в боях.\n"
        f"Или напиши /skip чтобы пропустить."
    )
    await callback.answer()


@router.message(PvpSnowmanName.name, F.text & ~F.text.startswith("/"))
async def process_snowman_name(message: Message, state: FSMContext):
    data = await state.get_data()
    snowman_id = data.get('snowman_id')
    name = message.text.strip()[:20]

    if await pvp_set_snowman_name(message.from_user.id, snowman_id, name):
        await message.answer(f"✅ Снеговик получил имя: <b>{name}</b>", parse_mode="HTML")
    else:
        await message.answer("❌ Не удалось установить имя")
    await state.clear()


@router.message(PvpSnowmanName.name, Command("skip"))
async def skip_snowman_name(message: Message, state: FSMContext):
    await message.answer("⏭️ Имя не установлено. Можно задать позже в коллекции.")
    await state.clear()


# === Коллекция (С ЦЕНОЙ ПРОКАЧКИ!) ===
@router.callback_query(F.data == "pvp:collection")
async def pvp_collection(callback: CallbackQuery):
    if not await _gate(callback):
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                "SELECT id, class_key, hp, max_hp, armor, max_armor, damage, level, name FROM pvp_snowmen WHERE user_id = ? ORDER BY id",
                (callback.from_user.id,)
        ) as cur:
            snowmen = await cur.fetchall()

    if not snowmen:
        await callback.answer("❌ У тебя нет снеговиков. Купи в магазине!", show_alert=True)
        return

    text = "🎴 <b>Твоя коллекция</b>\n\n"
    builder = InlineKeyboardBuilder()
    for sm_id, class_key, hp, max_hp, armor, max_armor, damage, level, name in snowmen:
        cfg = PVP_SNOWMEN_CLASSES[class_key]
        name_text = f" — <i>{name}</i>" if name else ""
        text += f"{cfg['emoji']} <b>{cfg['name']}</b>{name_text} (ур. {level})\n"
        text += f"   ❤️ {hp}/{max_hp} | 🛡️ {armor}/{max_armor} | ⚔️ {damage}\n"

        if level < 10:
            snow_cost = UPGRADE_COSTS[level]
            token_cost = max(0,
                             level - PVP_UPGRADE_TOKEN_START_LEVEL + 1) if level >= PVP_UPGRADE_TOKEN_START_LEVEL else 0
            cost_text = f"{snow_cost} ❄"
            if token_cost > 0:
                cost_text += f" + {token_cost} 🏅"
            text += f"   💰 Прокачка: {cost_text}\n\n"
            builder.button(text=f"⬆️ Прокачать ({cost_text})", callback_data=f"pvp:upgrade:{sm_id}")
        else:
            text += f"   ✅ Максимальный уровень\n\n"

        builder.button(text=f"✏️ Переименовать", callback_data=f"pvp:rename:{sm_id}")
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(2)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Переименование ===
@router.callback_query(F.data.startswith("pvp:rename:"))
async def pvp_rename_start(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    sm_id = int(callback.data.split(":")[2])
    await state.update_data(snowman_id=sm_id)
    await state.set_state(PvpSnowmanName.name)
    await callback.message.answer("✏️ Введи новое имя (до 20 символов):\n/cancel — отмена")
    await callback.answer()


# === Прокачка ===
@router.callback_query(F.data.startswith("pvp:upgrade:"))
async def pvp_upgrade(callback: CallbackQuery):
    if not await _gate(callback):
        return
    sm_id = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                "SELECT class_key, level, hp, max_hp, armor, max_armor, damage FROM pvp_snowmen WHERE id = ? AND user_id = ?",
                (sm_id, callback.from_user.id)
        ) as cur:
            row = await cur.fetchone()

    if not row:
        await callback.answer("❌ Снеговик не найден", show_alert=True)
        return

    class_key, level, hp, max_hp, armor, max_armor, damage = row
    if level >= 10:
        await callback.answer("❌ Максимальный уровень (10)", show_alert=True)
        return

    snow_cost = UPGRADE_COSTS[level]
    token_cost = max(0, level - PVP_UPGRADE_TOKEN_START_LEVEL + 1) if level >= PVP_UPGRADE_TOKEN_START_LEVEL else 0

    if not await ny_spend_snow(callback.from_user.id, snow_cost):
        await callback.answer(f"❌ Нужно {snow_cost} ❄ для прокачки", show_alert=True)
        return

    if token_cost > 0:
        if not await ny_spend_winner_tokens(callback.from_user.id, token_cost):
            # Возвращаем снежинки
            await ny_add_snow(callback.from_user.id, snow_cost)
            await callback.answer(f"❌ Нужно {token_cost} 🏅 жетонов для прокачки", show_alert=True)
            return

    new_hp, new_armor, new_damage = max_hp, max_armor, damage
    if class_key in ('defender', 'worker', 'fighter', 'shooter', 'grenadier'):
        new_hp = int(max_hp * 1.10)
        new_armor = int(max_armor * 1.10)
        if class_key != 'defender' and class_key != 'worker':
            new_damage = int(damage * 1.10)
    elif class_key == 'healer':
        new_hp = int(max_hp * 1.10)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE pvp_snowmen SET level = level + 1, hp = ?, max_hp = ?, armor = ?, max_armor = ?, damage = ? WHERE id = ?",
            (new_hp, new_hp, new_armor, new_armor, new_damage, sm_id)
        )
        await db.commit()

    token_text = f" + {token_cost} 🏅" if token_cost > 0 else ""
    await callback.answer(f"✅ Уровень повышен до {level + 1}! ({snow_cost} ❄{token_text})")
    await pvp_collection(callback)


# === Команда ===
@router.callback_query(F.data == "pvp:team")
async def pvp_team(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                "SELECT t.slot, s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.level, s.name FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot",
                (uid,)
        ) as cur:
            team = await cur.fetchall()
        async with db.execute(
                "SELECT id, class_key, hp, max_hp, level, name FROM pvp_snowmen WHERE user_id = ? AND id NOT IN (SELECT snowman_id FROM pvp_teams WHERE user_id = ?)",
                (uid, uid)
        ) as cur:
            available = await cur.fetchall()

    text = "👥 <b>Твоя команда</b>\n\n"
    builder = InlineKeyboardBuilder()
    for slot in range(PVP_TEAM_SIZE):
        slot_data = next((t for t in team if t[0] == slot), None)
        if slot_data:
            _, sm_id, class_key, hp, max_hp, armor, max_armor, damage, level, name = slot_data
            cfg = PVP_SNOWMEN_CLASSES[class_key]
            name_text = f" — <i>{name}</i>" if name else ""
            text += f"Слот {slot + 1}: {cfg['emoji']} {cfg['name']}{name_text} ур.{level} (❤️ {hp}/{max_hp})\n"
            builder.button(text=f"Убрать из слота {slot + 1}", callback_data=f"pvp:team_remove:{sm_id}")
        else:
            text += f"Слот {slot + 1}: — пусто —\n"

    if available:
        text += "\n<b>Доступные снеговики:</b>\n"
        for sm_id, class_key, hp, max_hp, level, name in available:
            cfg = PVP_SNOWMEN_CLASSES[class_key]
            name_text = f" — <i>{name}</i>" if name else ""
            text += f"{cfg['emoji']} {cfg['name']}{name_text} ур.{level} (❤️ {hp}/{max_hp})\n"
            builder.button(text=f"Добавить {cfg['name']}", callback_data=f"pvp:team_add:{sm_id}")

    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("pvp:team_add:"))
async def pvp_team_add(callback: CallbackQuery):
    if not await _gate(callback):
        return
    sm_id = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM pvp_teams WHERE user_id = ?", (callback.from_user.id,)) as cur:
            count = (await cur.fetchone())[0]
        if count >= PVP_TEAM_SIZE:
            await callback.answer("❌ Команда уже полная (макс. 4)", show_alert=True)
            return
        await db.execute("INSERT INTO pvp_teams (user_id, snowman_id, slot) VALUES (?, ?, ?)",
                         (callback.from_user.id, sm_id, count))
        await db.commit()
    await callback.answer("✅ Снеговик добавлен в команду!")
    await pvp_team(callback)


@router.callback_query(F.data.startswith("pvp:team_remove:"))
async def pvp_team_remove(callback: CallbackQuery):
    if not await _gate(callback):
        return
    sm_id = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM pvp_teams WHERE user_id = ? AND snowman_id = ?", (callback.from_user.id, sm_id))
        await db.commit()
    await callback.answer("✅ Снеговик убран из команды!")
    await pvp_team(callback)


# === Бой ===
@router.callback_query(F.data == "pvp:battle_start")
async def pvp_battle_start(callback: CallbackQuery, state: FSMContext):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM pvp_teams WHERE user_id = ?", (uid,)) as cur:
            team_size = (await cur.fetchone())[0]
    if team_size < 1:
        await callback.answer("❌ Сначала добавь снеговиков в команду!", show_alert=True)
        return
    await state.set_state(PvpChallenge.target)
    await callback.message.answer("⚔️ Введи @username или ID соперника:\n/cancel — отмена")
    await callback.answer()


@router.message(PvpChallenge.target, F.text)
async def process_challenge(message: Message, state: FSMContext, bot: Bot):
    uid = message.from_user.id
    user = await get_user_by_identifier(message.text.strip())
    if not user:
        await message.answer("❌ Игрок не найден. Введи ещё раз или /cancel")
        return
    target_id = user[0]
    if target_id == uid:
        await message.answer("❌ Нельзя вызывать себя!")
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM pvp_teams WHERE user_id = ?", (target_id,)) as cur:
            target_team = (await cur.fetchone())[0]
    if target_team < 1:
        await message.answer(f"❌ У {user[2]} нет команды — бой невозможен.")
        await state.clear()
        return

    # ВАЖНО: run_battle возвращает tuple (atk_text, def_text)
    atk_result, def_result = await run_battle(uid, target_id, bot)
    await state.clear()
    await message.answer(atk_result, parse_mode="HTML")
    try:
        await bot.send_message(target_id, f"⚔️ <b>На тебя напал {message.from_user.first_name}!</b>\n\n{def_result}",
                               parse_mode="HTML")
    except Exception:
        pass


@router.message(PvpChallenge.target)
async def challenge_invalid(message: Message):
    await message.answer("❌ Введи @username или ID текстом.")


# === Логика боя (возвращает tuple из двух текстов!) ===
async def run_battle(attacker_id: int, defender_id: int, bot: Bot) -> tuple:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                "SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level, s.name FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot",
                (attacker_id,)) as cur:
            atk_rows = await cur.fetchall()
        async with db.execute(
                "SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level, s.name FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot",
                (defender_id,)) as cur:
            def_rows = await cur.fetchall()

    atk_team = [_make_fighter(r) for r in atk_rows]
    def_team = [_make_fighter(r) for r in def_rows]
    log, round_num, stun_map = [], 0, {}

    while _has_alive(atk_team) and _has_alive(def_team):
        round_num += 1
        log.append(f"<b>Раунд {round_num}</b>")
        _round(atk_team, def_team, stun_map, log, 'atk')
        if not _has_alive(def_team): break
        _round(def_team, atk_team, stun_map, log, 'def')

    atk_alive = _has_alive(atk_team)
    winner_id = attacker_id if atk_alive else defender_id
    loser_id = defender_id if atk_alive else attacker_id

    # Подсчёт наград
    atk_survived = sum(1 for f in atk_team if f['alive'])
    def_survived = sum(1 for f in def_team if f['alive'])
    atk_killed = len(def_team) - def_survived
    def_killed = len(atk_team) - atk_survived

    # Награды победителю
    winner_survived = atk_survived if winner_id == attacker_id else def_survived
    winner_reward = PVP_REWARD_WIN + winner_survived * PVP_REWARD_PER_SURVIVE
    await ny_add_snow(winner_id, winner_reward)
    await ny_add_chests(winner_id, 1)

    # Награды проигравшему
    loser_killed = def_killed if loser_id == defender_id else atk_killed
    loser_reward = PVP_REWARD_LOSE + loser_killed * PVP_REWARD_PER_KILL
    await ny_add_snow(loser_id, loser_reward)

    # Статистика
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO pvp_stats (user_id, wins, losses, win_streak, best_streak) VALUES (?, 0, 0, 0, 0) ON CONFLICT(user_id) DO NOTHING",
            (winner_id,))
        await db.execute(
            "INSERT INTO pvp_stats (user_id, wins, losses, win_streak, best_streak) VALUES (?, 0, 0, 0, 0) ON CONFLICT(user_id) DO NOTHING",
            (loser_id,))
        await db.execute(
            "UPDATE pvp_stats SET wins = wins + 1, win_streak = win_streak + 1, best_streak = MAX(best_streak, win_streak + 1) WHERE user_id = ?",
            (winner_id,))
        await db.execute("UPDATE pvp_stats SET losses = losses + 1, win_streak = 0 WHERE user_id = ?", (loser_id,))
        await db.execute(
            "INSERT INTO pvp_matches (attacker_id, defender_id, attacker_team, defender_team, turn, winner_id, status) VALUES (?, ?, ?, ?, ?, ?, 'finished')",
            (attacker_id, defender_id, json.dumps([r[1] for r in atk_rows]), json.dumps([r[1] for r in def_rows]),
             round_num, winner_id))
        await db.commit()

    # ВАЖНО: формируем ДВА РАЗНЫХ текста — для атакующего и защитника
    # Текст для атакующего
    if winner_id == attacker_id:
        atk_text = (
                f"⚔️ <b>Бой завершён за {round_num} раунд(ов)!</b>\n\n"
                f"🏆 <b>Ты победил!</b>\n"
                f"   +{PVP_REWARD_WIN} ❄ базовая награда\n"
                f"   +{winner_survived * PVP_REWARD_PER_SURVIVE} ❄ за {winner_survived} выживших\n"
                f"   🎁 +1 шкатулка победителя\n"
                f"   💰 Итого: <b>{winner_reward} ❄</b>\n\n"
                f"<b>Ход боя:</b>\n" + "\n".join(log[-15:])
        )
    else:
        atk_text = (
                f"⚔️ <b>Бой завершён за {round_num} раунд(ов)!</b>\n\n"
                f"💀 <b>Ты проиграл!</b>\n"
                f"   +{PVP_REWARD_LOSE} ❄ базовое утешение\n"
                f"   +{loser_killed * PVP_REWARD_PER_KILL} ❄ за {loser_killed} убитых врагов\n"
                f"   💰 Итого: <b>{loser_reward} ❄</b>\n\n"
                f"<b>Ход боя:</b>\n" + "\n".join(log[-15:])
        )

    # Текст для защитника
    if winner_id == defender_id:
        def_text = (
                f"⚔️ <b>Бой завершён за {round_num} раунд(ов)!</b>\n\n"
                f"🏆 <b>Ты победил!</b>\n"
                f"   +{PVP_REWARD_WIN} ❄ базовая награда\n"
                f"   +{winner_survived * PVP_REWARD_PER_SURVIVE} ❄ за {winner_survived} выживших\n"
                f"   🎁 +1 шкатулка победителя\n"
                f"   💰 Итого: <b>{winner_reward} ❄</b>\n\n"
                f"<b>Ход боя:</b>\n" + "\n".join(log[-15:])
        )
    else:
        def_text = (
                f"⚔️ <b>Бой завершён за {round_num} раунд(ов)!</b>\n\n"
                f"💀 <b>Ты проиграл!</b>\n"
                f"   +{PVP_REWARD_LOSE} ❄ базовое утешение\n"
                f"   +{loser_killed * PVP_REWARD_PER_KILL} ❄ за {loser_killed} убитых врагов\n"
                f"   💰 Итого: <b>{loser_reward} ❄</b>\n\n"
                f"<b>Ход боя:</b>\n" + "\n".join(log[-15:])
        )

    return atk_text, def_text


def _make_fighter(row):
    return {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4], 'max_armor': row[5],
            'damage': row[6], 'speed': row[7], 'level': row[8], 'name': row[9], 'alive': True}


def _has_alive(team): return any(f['alive'] for f in team)


def _round(attackers, defenders, stun_map, log, side_tag):
    for atk in attackers:
        if not atk['alive']: continue
        if stun_map.get(atk['db_id'], 0) > 0:
            stun_map[atk['db_id']] -= 1
            cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
            name_text = f" ({atk['name']})" if atk.get('name') else ""
            log.append(f"  {cfg['emoji']} {cfg['name']}{name_text} оглушён")
            continue

        ability = PVP_SNOWMEN_CLASSES[atk['class_key']]['ability']
        alive_def = [d for d in defenders if d['alive']]
        if not alive_def: break
        target = random.choice(alive_def)

        if ability == 'mass_heal':
            healed = sum(min(ally['max_hp'], ally['hp'] + 30 + ally['level'] * 5) - ally['hp'] for ally in attackers if
                         ally['alive'] and ally['hp'] < ally['max_hp'])
            for ally in attackers:
                if ally['alive'] and ally['hp'] < ally['max_hp']:
                    ally['hp'] = min(ally['max_hp'], ally['hp'] + 30 + ally['level'] * 5)
            cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
            name_text = f" ({atk['name']})" if atk.get('name') else ""
            log.append(f"  {cfg['emoji']} {cfg['name']}{name_text} лечит команду на {healed} ❤️")
            continue

        if ability == 'repair':
            damaged = [a for a in attackers if a['alive'] and a['armor'] < a['max_armor']]
            if damaged:
                ally = random.choice(damaged)
                repair = 40 + ally['level'] * 5
                old = ally['armor']
                ally['armor'] = min(ally['max_armor'], ally['armor'] + repair)
                cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
                name_text = f" ({atk['name']})" if atk.get('name') else ""
                log.append(f"  {cfg['emoji']} {cfg['name']}{name_text} чинит броню: {old}→{ally['armor']} 🛡️")
            continue

        dmg = atk['damage']
        if dmg == 0:
            cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
            name_text = f" ({atk['name']})" if atk.get('name') else ""
            log.append(f"  {cfg['emoji']} {cfg['name']}{name_text} не атакует (урон 0)")
            continue

        armor_absorb = int(target['armor'] * 0.5) if ability == 'piercing_shot' else target['armor']
        actual_dmg = max(0, dmg - armor_absorb)
        target['armor'] = max(0, target['armor'] - armor_absorb)
        target['hp'] -= actual_dmg

        cfg_atk = PVP_SNOWMEN_CLASSES[atk['class_key']]
        cfg_def = PVP_SNOWMEN_CLASSES[target['class_key']]
        atk_name = f" ({atk['name']})" if atk.get('name') else ""
        def_name = f" ({target['name']})" if target.get('name') else ""
        log.append(
            f"  {cfg_atk['emoji']} {cfg_atk['name']}{atk_name} → {cfg_def['emoji']} {cfg_def['name']}{def_name}: {actual_dmg} урона")

        if ability == 'circle_attack':
            extra = [d for d in defenders if d['alive'] and d['db_id'] != target['db_id']]
            if extra:
                e2 = random.choice(extra)
                extra_dmg = max(0, int(dmg * 0.5) - e2['armor'])
                e2['armor'] = max(0, e2['armor'] - min(e2['armor'], int(dmg * 0.5)))
                e2['hp'] -= extra_dmg
                cfg_e2 = PVP_SNOWMEN_CLASSES[e2['class_key']]
                e2_name = f" ({e2['name']})" if e2.get('name') else ""
                log.append(f"    ↪ круговая: {cfg_e2['emoji']} {cfg_e2['name']}{e2_name} -{extra_dmg}")

        if ability == 'stun' and target['hp'] > 0:
            stun_map[target['db_id']] = 1
            cfg_def = PVP_SNOWMEN_CLASSES[target['class_key']]
            def_name = f" ({target['name']})" if target.get('name') else ""
            log.append(f"    ↪ {cfg_def['emoji']} {cfg_def['name']}{def_name} оглушён на 1 ход")

        if target['hp'] <= 0:
            target['hp'], target['alive'] = 0, False
            cfg_def = PVP_SNOWMEN_CLASSES[target['class_key']]
            def_name = f" ({target['name']})" if target.get('name') else ""
            log.append(f"  💀 {cfg_def['emoji']} {cfg_def['name']}{def_name} повержен!")


# === Шкатулка ===
@router.callback_query(F.data == "pvp:chest_open")
async def pvp_chest_open(callback: CallbackQuery):
    if not await _gate(callback):
        return
    chests = await ny_get_chests(callback.from_user.id)
    if chests < 1:
        await callback.answer("❌ У тебя нет шкатулок", show_alert=True)
        return

    if not await ny_spend_chests(callback.from_user.id, 1):
        await callback.answer("❌ Не удалось открыть шкатулку", show_alert=True)
        return

    rewards = []
    for drop in PVP_CHEST_DROPS:
        drop_type = drop[0]
        item_key = drop[1]
        min_count = drop[2]
        max_count = drop[3]

        if drop_type == 'fixed':
            count = random.randint(min_count, max_count)
            if count > 0:
                rewards.append((item_key, count))
        elif drop_type == 'chance':
            chance = drop[4] if len(drop) > 4 else 50
            if random.randint(1, 100) <= chance:
                count = random.randint(min_count, max_count)
                if count > 0:
                    rewards.append((item_key, count))

    async with aiosqlite.connect(DATABASE_PATH) as db:
        for item_key, count in rewards:
            if item_key == 'ball_common':
                await db.execute("UPDATE ny_users SET ball_common = ball_common + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
            elif item_key == 'ball_color':
                await db.execute("UPDATE ny_users SET ball_color = ball_color + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
            elif item_key == 'ball_magic':
                await db.execute("UPDATE ny_users SET ball_magic = ball_magic + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
            elif item_key == 'snowball':
                await db.execute("UPDATE ny_users SET snowballs = snowballs + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
            elif item_key == 'glintwein':
                await db.execute("UPDATE ny_users SET glintwein = glintwein + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
            elif item_key == 'elf':
                await db.execute("UPDATE ny_users SET elf = elf + ? WHERE user_id = ?", (count, callback.from_user.id))
            elif item_key == 'dust':
                await db.execute("UPDATE ny_users SET dust = dust + ? WHERE user_id = ?",
                                 (count, callback.from_user.id))
        await db.commit()

    text = "🎁 <b>Шкатулка победителя открыта!</b>\n\n"
    if rewards:
        for item_key, count in rewards:
            item_name = NY_ITEM_NAMES.get(item_key, item_key)
            text += f"{item_name} × {count}\n"
    else:
        text += "Пусто... В следующий раз повезёт больше!"

    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Лидерборд ===
@router.callback_query(F.data == "pvp:leaderboard")
async def pvp_leaderboard(callback: CallbackQuery):
    if not await _gate(callback):
        return
    builder = InlineKeyboardBuilder()
    builder.button(text="🏆 По победам", callback_data="pvp:lb:wins")
    builder.button(text="🔥 По сериям", callback_data="pvp:lb:streak")
    builder.button(text="⭐ Лучшие снеговики", callback_data="pvp:lb:snowmen")
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text("🏆 <b>Лидерборд</b>\n\nВыбери категорию:", reply_markup=builder.as_markup(),
                                     parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "pvp:lb:wins")
async def pvp_lb_wins(callback: CallbackQuery):
    if not await _gate(callback):
        return
    top = await pvp_leaderboard_wins(10)
    text = "🏆 <b>Топ по победам</b>\n\n"
    if not top:
        text += "Пока никто не побеждал"
    else:
        for i, (uid, username, fname, wins) in enumerate(top, 1):
            name = f"@{username}" if username else fname
            text += f"{i}. {name} — <b>{wins}</b> побед\n"
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="pvp:leaderboard")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "pvp:lb:streak")
async def pvp_lb_streak(callback: CallbackQuery):
    if not await _gate(callback):
        return
    top = await pvp_leaderboard_streak(10)
    text = "🔥 <b>Топ по сериям побед</b>\n\n"
    if not top:
        text += "Пока никто не достиг серии"
    else:
        for i, (uid, username, fname, streak) in enumerate(top, 1):
            name = f"@{username}" if username else fname
            text += f"{i}. {name} — <b>{streak}</b> побед подряд\n"
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="pvp:leaderboard")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "pvp:lb:snowmen")
async def pvp_lb_snowmen(callback: CallbackQuery):
    if not await _gate(callback):
        return
    top = await pvp_leaderboard_best_snowman(10)
    text = "⭐ <b>Лучшие снеговики</b>\n\n"
    if not top:
        text += "Пока нет снеговиков"
    else:
        for i, (uid, username, fname, class_key, level, name) in enumerate(top, 1):
            cfg = PVP_SNOWMEN_CLASSES.get(class_key, {})
            owner = f"@{username}" if username else fname
            name_text = f" — <i>{name}</i>" if name else ""
            text += f"{i}. {cfg.get('emoji', '?')} {cfg.get('name', class_key)}{name_text} ур.{level}\n   Владелец: {owner}\n"
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="pvp:leaderboard")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Статистика ===
@router.callback_query(F.data == "pvp:stats")
async def pvp_stats(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT wins, losses, win_streak, best_streak FROM pvp_stats WHERE user_id = ?",
                              (uid,)) as cur:
            row = await cur.fetchone()
        async with db.execute(
                "SELECT COUNT(*) FROM pvp_matches WHERE (attacker_id = ? OR defender_id = ?) AND winner_id = ?",
                (uid, uid, uid)) as cur:
            total_wins = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM pvp_matches WHERE attacker_id = ? OR defender_id = ?",
                              (uid, uid)) as cur:
            total_battles = (await cur.fetchone())[0]

    wins, losses, streak, best = row if row else (0, 0, 0, 0)
    text = (
        f"📊 <b>Статистика PvP</b>\n\n"
        f"⚔️ Всего боёв: <b>{total_battles}</b>\n"
        f"🏆 Побед: <b>{wins}</b>\n"
        f"💀 Поражений: <b>{losses}</b>\n"
        f"📈 Винрейт: <b>{(wins * 100 // max(1, total_battles))}%</b>\n"
        f"🔥 Текущая серия: <b>{streak}</b>\n"
        f"👑 Лучшая серия: <b>{best}</b>"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Отмена FSM ===
@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if await state.get_state() is None: return
    await state.clear()
    await message.answer("❌ Действие отменено.")


@router.message(PvpChallenge.target)
async def pvp_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Вызов отменён.")


@router.message(PvpSnowmanName.name)
async def snowman_name_fallback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Установка имени отменена.")