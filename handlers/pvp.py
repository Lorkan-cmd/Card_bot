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
    PVP_REWARD_WIN, PVP_REWARD_LOSE
)
from database.db import (
    get_user_by_identifier, ny_get_snow, ny_spend_snow, ny_add_snow,
    pvp_available, pvp_status
)
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()


class PvpChallenge(StatesGroup):
    target = State()


# === Проверка доступа ===
async def _gate(target) -> bool:
    uid = target.from_user.id
    if not await pvp_available(uid):
        ny_st = await pvp_status()
        msg = (
                "⚔️ PvP сейчас недоступен.\n\n"
                "• НГ-ивент должен быть активен\n"
                "• Статус PvP: " + {
                    'off': 'выключен', 'test': 'тест (только админы)', 'live': 'работает у всех'
                }.get(ny_st, ny_st)
        )
        if isinstance(target, Message):
            await target.answer(msg)
        else:
            await target.message.answer(msg)
        return False
    return True


# === Главное меню ===
@router.message(Command("pvp"))
@router.message(F.text.lower().in_(["pvp", "⚔️ pvp", "снежная битва"]))
async def cmd_pvp(message: Message):
    if not await _gate(message):
        return
    await show_pvp_menu(message, message.from_user.id)


async def show_pvp_menu(target, uid: int):
    snow = await ny_get_snow(uid)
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
        f"🎴 Снеговиков: <b>{owned}</b>\n"
        f"👥 В команде: <b>{team}/{PVP_TEAM_SIZE}</b>\n\n"
        f"🏆 Победы: <b>{wins}</b>\n"
        f"💀 Поражения: <b>{losses}</b>\n"
        f"🔥 Серия: <b>{streak}</b>\n\n"
        f"Награда за победу: <b>{PVP_REWARD_WIN} ❄</b>\n"
        f"Утешение за поражение: <b>{PVP_REWARD_LOSE} ❄</b>"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Магазин снеговиков", callback_data="pvp:shop")
    builder.button(text="🎴 Моя коллекция", callback_data="pvp:collection")
    builder.button(text="👥 Команда", callback_data="pvp:team")
    builder.button(text="⚔️ Начать бой", callback_data="pvp:battle_start")
    builder.button(text="📊 Подробная статистика", callback_data="pvp:stats")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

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
    logger.info(f"🔥 PVP SHOP CLICKED by {callback.from_user.id}")
    if not await _gate(callback):
        return
    snow = await ny_get_snow(callback.from_user.id)
    text = f"🛒 <b>Магазин снеговиков</b>\n❄️ Баланс: <b>{snow}</b>\n\n"
    builder = InlineKeyboardBuilder()
    for key, cfg in PVP_SNOWMEN_CLASSES.items():
        price = PVP_SNOWMAN_PRICES[key]
        text += f"{cfg['emoji']} <b>{cfg['name']}</b> — {price} ❄\n"
        text += f"   ❤️ {cfg['hp']} | 🛡️ {cfg['armor']} | ⚔️ {cfg['damage']} | 👣 {cfg['speed']}\n"
        text += f"   Способность: {_ability_name(cfg['ability'])}\n\n"
        builder.button(text=f"Купить {cfg['name']} ({price} ❄)", callback_data=f"pvp:buy:{key}")
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


def _ability_name(key: str) -> str:
    return {
        'absolute_defense': 'Абсолютная защита',
        'circle_attack': 'Круговая атака',
        'repair': 'Ремонт брони',
        'mass_heal': 'Массовое лечение',
        'piercing_shot': 'Сквозной выстрел',
        'stun': 'Оглушение',
    }.get(key, key)


@router.callback_query(F.data.startswith("pvp:buy:"))
async def pvp_buy(callback: CallbackQuery):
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
    await callback.answer(f"✅ Куплен {cfg['name']}!")
    await pvp_shop(callback)


# === Коллекция ===
@router.callback_query(F.data == "pvp:collection")
async def pvp_collection(callback: CallbackQuery):
    if not await _gate(callback):
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                """SELECT id, class_key, hp, max_hp, armor, max_armor, damage, level
                   FROM pvp_snowmen WHERE user_id = ? ORDER BY id""",
                (callback.from_user.id,)
        ) as cur:
            snowmen = await cur.fetchall()
    if not snowmen:
        await callback.answer("❌ У тебя нет снеговиков. Купи в магазине!", show_alert=True)
        return
    text = "🎴 <b>Твоя коллекция</b>\n\n"
    builder = InlineKeyboardBuilder()
    for sm_id, class_key, hp, max_hp, armor, max_armor, damage, level in snowmen:
        cfg = PVP_SNOWMEN_CLASSES[class_key]
        text += f"{cfg['emoji']} <b>{cfg['name']}</b> (ур. {level})\n"
        text += f"   ❤️ {hp}/{max_hp} | 🛡️ {armor}/{max_armor} | ⚔️ {damage}\n\n"
        builder.button(text=f"⬆️ Прокачать {cfg['name']} (ур.{level})", callback_data=f"pvp:upgrade:{sm_id}")
    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Прокачка ===
UPGRADE_COSTS = [10, 30, 60, 120, 200, 300, 400, 500, 600, 800]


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
    cost = UPGRADE_COSTS[level]
    if not await ny_spend_snow(callback.from_user.id, cost):
        await callback.answer(f"❌ Нужно {cost} ❄ для прокачки", show_alert=True)
        return

    cfg = PVP_SNOWMEN_CLASSES[class_key]
    new_hp, new_armor, new_damage = max_hp, max_armor, damage
    if class_key in ('defender', 'worker'):
        new_hp = int(max_hp * 1.10)
        new_armor = int(max_armor * 1.10)
    elif class_key in ('fighter', 'shooter', 'grenadier'):
        new_hp = int(max_hp * 1.10)
        new_armor = int(max_armor * 1.10)
        new_damage = int(damage * 1.10)
    elif class_key == 'healer':
        new_hp = int(max_hp * 1.10)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """UPDATE pvp_snowmen SET level = level + 1, hp = ?, max_hp = ?, armor = ?, max_armor = ?, damage = ? WHERE id = ?""",
            (new_hp, new_hp, new_armor, new_armor, new_damage, sm_id)
        )
        await db.commit()
    await callback.answer(f"✅ Уровень повышен до {level + 1}!")
    await pvp_collection(callback)


# === Команда ===
@router.callback_query(F.data == "pvp:team")
async def pvp_team(callback: CallbackQuery):
    if not await _gate(callback):
        return
    uid = callback.from_user.id
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                """SELECT t.slot, s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.level
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot""",
                (uid,)
        ) as cur:
            team = await cur.fetchall()
        async with db.execute(
                """SELECT id, class_key, hp, max_hp, level FROM pvp_snowmen
                   WHERE user_id = ? AND id NOT IN (SELECT snowman_id FROM pvp_teams WHERE user_id = ?)""",
                (uid, uid)
        ) as cur:
            available = await cur.fetchall()

    text = "👥 <b>Твоя команда</b>\n\n"
    builder = InlineKeyboardBuilder()
    for slot in range(PVP_TEAM_SIZE):
        slot_data = next((t for t in team if t[0] == slot), None)
        if slot_data:
            _, sm_id, class_key, hp, max_hp, armor, max_armor, damage, level = slot_data
            cfg = PVP_SNOWMEN_CLASSES[class_key]
            text += f"Слот {slot + 1}: {cfg['emoji']} {cfg['name']} ур.{level} (❤️ {hp}/{max_hp})\n"
            builder.button(text=f"Убрать из слота {slot + 1}", callback_data=f"pvp:team_remove:{sm_id}")
        else:
            text += f"Слот {slot + 1}: — пусто —\n"

    if available:
        text += "\n<b>Доступные снеговики:</b>\n"
        for sm_id, class_key, hp, max_hp, level in available:
            cfg = PVP_SNOWMEN_CLASSES[class_key]
            text += f"{cfg['emoji']} {cfg['name']} ур.{level} (❤️ {hp}/{max_hp})\n"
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


# === Начало боя ===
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

    result = await run_battle(uid, target_id, bot)
    await state.clear()
    await message.answer(result, parse_mode="HTML")
    try:
        await bot.send_message(target_id, f"⚔️ <b>На тебя напал {message.from_user.first_name}!</b>\n\n{result}",
                               parse_mode="HTML")
    except Exception:
        pass


@router.message(PvpChallenge.target)
async def challenge_invalid(message: Message):
    await message.answer("❌ Введи @username или ID текстом.")


# === Логика боя ===
async def run_battle(attacker_id: int, defender_id: int, bot: Bot) -> str:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot""",
                (attacker_id,)
        ) as cur:
            atk_rows = await cur.fetchall()
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot""",
                (defender_id,)
        ) as cur:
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

    await ny_add_snow(winner_id, PVP_REWARD_WIN)
    await ny_add_snow(loser_id, PVP_REWARD_LOSE)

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
            """INSERT INTO pvp_matches (attacker_id, defender_id, attacker_team, defender_team, turn, winner_id, status)
               VALUES (?, ?, ?, ?, ?, ?, 'finished')""",
            (attacker_id, defender_id, json.dumps([r[1] for r in atk_rows]), json.dumps([r[1] for r in def_rows]),
             round_num, winner_id)
        )
        await db.commit()

    winner_name = "Ты" if winner_id == attacker_id else "Соперник"
    return (
            f"⚔️ <b>Бой завершён за {round_num} раунд(ов)!</b>\n\n"
            f"🏆 Победитель: <b>{winner_name}</b>\n   +{PVP_REWARD_WIN} ❄\n"
            f"💀 Проигравший: +{PVP_REWARD_LOSE} ❄\n\n<b>Ход боя:</b>\n" + "\n".join(log[-15:])
    )


def _make_fighter(row):
    return {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4], 'max_armor': row[5],
            'damage': row[6], 'speed': row[7], 'level': row[8], 'alive': True}


def _has_alive(team): return any(f['alive'] for f in team)


def _round(attackers, defenders, stun_map, log, side_tag):
    for atk in attackers:
        if not atk['alive']: continue
        if stun_map.get(atk['db_id'], 0) > 0:
            stun_map[atk['db_id']] -= 1
            log.append(
                f"  {PVP_SNOWMEN_CLASSES[atk['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[atk['class_key']]['name']} оглушён")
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
            log.append(
                f"  {PVP_SNOWMEN_CLASSES[atk['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[atk['class_key']]['name']} лечит команду на {healed} ❤️")
            continue

        if ability == 'repair':
            damaged = [a for a in attackers if a['alive'] and a['armor'] < a['max_armor']]
            if damaged:
                ally = random.choice(damaged)
                repair = 40 + ally['level'] * 5
                old = ally['armor']
                ally['armor'] = min(ally['max_armor'], ally['armor'] + repair)
                log.append(
                    f"  {PVP_SNOWMEN_CLASSES[atk['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[atk['class_key']]['name']} чинит броню: {old}→{ally['armor']} 🛡️")
            continue

        dmg = atk['damage']
        if dmg == 0:
            log.append(
                f"  {PVP_SNOWMEN_CLASSES[atk['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[atk['class_key']]['name']} не атакует (урон 0)")
            continue

        armor_absorb = int(target['armor'] * 0.5) if ability == 'piercing_shot' else target['armor']
        actual_dmg = max(0, dmg - armor_absorb)
        target['armor'] = max(0, target['armor'] - armor_absorb)
        target['hp'] -= actual_dmg

        log.append(
            f"  {PVP_SNOWMEN_CLASSES[atk['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[atk['class_key']]['name']} → {PVP_SNOWMEN_CLASSES[target['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[target['class_key']]['name']}: {actual_dmg} урона")

        if ability == 'circle_attack':
            extra = [d for d in defenders if d['alive'] and d['db_id'] != target['db_id']]
            if extra:
                e2 = random.choice(extra)
                extra_dmg = max(0, int(dmg * 0.5) - e2['armor'])
                e2['armor'] = max(0, e2['armor'] - min(e2['armor'], int(dmg * 0.5)))
                e2['hp'] -= extra_dmg
                log.append(
                    f"    ↪ круговая: {PVP_SNOWMEN_CLASSES[e2['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[e2['class_key']]['name']} -{extra_dmg}")

        if ability == 'stun' and target['hp'] > 0:
            stun_map[target['db_id']] = 1
            log.append(f"    ↪ {PVP_SNOWMEN_CLASSES[target['class_key']]['emoji']} оглушён на 1 ход")

        if target['hp'] <= 0:
            target['hp'], target['alive'] = 0, False
            log.append(
                f"  💀 {PVP_SNOWMEN_CLASSES[target['class_key']]['emoji']} {PVP_SNOWMEN_CLASSES[target['class_key']]['name']} повержен!")


# === Статистика (ИСПРАВЛЕНО) ===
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

# === ЖЕСТКИЙ ТЕСТ: ЛОВИМ ВСЁ ===
@router.callback_query()
async def catch_everything(callback: CallbackQuery):
    print(f"🚨 PVP CAUGHT CALLBACK: {callback.data}")
    await callback.answer(f"Поймал: {callback.data}", show_alert=True)