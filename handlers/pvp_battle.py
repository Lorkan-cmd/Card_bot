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
    PVP_SNOWMEN_CLASSES, PVP_TEAM_SIZE, PVP_FIELD_SIZE,
    PVP_REWARD_WIN, PVP_REWARD_LOSE
)
from database.db import (
    pvp_available, ny_add_snow, ny_add_chests
)
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()

active_battles = {}


class BattleState(StatesGroup):
    in_battle = State()
    battle_msg_id = State()
    selected_sm_idx = State()


# === Создание боя ===
async def create_battle(attacker_id: int, defender_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level, s.name
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot""",
                (attacker_id,)
        ) as cur:
            atk_rows = await cur.fetchall()
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor, s.damage, s.speed, s.level, s.name
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id WHERE t.user_id = ? ORDER BY t.slot""",
                (defender_id,)
        ) as cur:
            def_rows = await cur.fetchall()

    field = [[None for _ in range(PVP_FIELD_SIZE)] for _ in range(PVP_FIELD_SIZE)]

    attacker_team = []
    for i, row in enumerate(atk_rows):
        sm = {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4],
              'max_armor': row[5], 'damage': row[6], 'speed': row[7], 'level': row[8], 'name': row[9],
              'x': 0, 'y': i, 'alive': True, 'has_moved': False, 'has_attacked': False}
        attacker_team.append(sm)
        field[sm['y']][sm['x']] = sm

    defender_team = []
    for i, row in enumerate(def_rows):
        sm = {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4],
              'max_armor': row[5], 'damage': row[6], 'speed': row[7], 'level': row[8], 'name': row[9],
              'x': PVP_FIELD_SIZE - 1, 'y': i, 'alive': True, 'has_moved': False, 'has_attacked': False}
        defender_team.append(sm)
        field[sm['y']][sm['x']] = sm

    battle = {
        'match_id': len(active_battles) + 1,
        'attacker_id': attacker_id,
        'defender_id': defender_id,
        'field': field,
        'attacker_team': attacker_team,
        'defender_team': defender_team,
        'current_turn': 'attacker',
        'round_number': 1,
        'status': 'active',
        'log': []
    }
    active_battles[battle['match_id']] = battle
    return battle


# === Отрисовка поля с ВЫДЕЛЕНИЕМ ===
def render_field(battle: dict, viewer_id: int, selected_idx: int = -1) -> str:
    field = battle['field']
    is_attacker = viewer_id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']

    text = f"⚔️ <b>Раунд {battle['round_number']}</b> | Ход: "
    text += "<b>ТВОЙ</b>\n\n" if (is_attacker and battle['current_turn'] == 'attacker') or (
                not is_attacker and battle['current_turn'] == 'defender') else "СОПЕРНИКА\n\n"

    for y in range(PVP_FIELD_SIZE):
        row_text = ""
        for x in range(PVP_FIELD_SIZE):
            cell = field[y][x]
            if cell is None:
                row_text += "⬜"
            else:
                cfg = PVP_SNOWMEN_CLASSES[cell['class_key']]
                is_selected = (selected_idx != -1 and team[selected_idx]['x'] == x and team[selected_idx]['y'] == y)

                if is_selected:
                    row_text += f"🔹{cfg['emoji']}"
                elif (is_attacker and cell['x'] == 0) or (not is_attacker and cell['x'] == PVP_FIELD_SIZE - 1):
                    row_text += f"🟦{cfg['emoji']}"
                else:
                    row_text += f"🟥{cfg['emoji']}"
        text += row_text + "\n"

    text += "\n<b>Легенда:</b> 🔹 Выбран | 🟦 Твой | 🟥 Враг | ⬜ Пусто\n"
    text += "<b>Твоя команда:</b>\n"
    for i, sm in enumerate(team):
        if sm['alive']:
            cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            highlight = " 👈 <b>ВЫБРАН</b>" if i == selected_idx else ""
            text += f"{status} {cfg['emoji']} {cfg['name']}{name_text}: ❤️ {sm['hp']}/{sm['max_hp']} 🛡️ {sm['armor']}{highlight}\n"

    if battle['log']:
        text += f"\n📜 <i>Последнее действие: {battle['log'][-1]}</i>"

    return text


# === Обновление интерфейса ===
async def update_battle_ui(battle: dict, state: FSMContext, user_id: int):
    data = await state.get_data()
    msg_id = data.get('battle_msg_id')
    selected_idx = data.get('selected_sm_idx', -1)

    text = render_field(battle, user_id, selected_idx)
    builder = InlineKeyboardBuilder()

    if selected_idx != -1:
        builder.button(text="⬆️ Вверх", callback_data="battle:move:up")
        builder.button(text="⬇️ Вниз", callback_data="battle:move:down")
        builder.button(text="⬅️ Влево", callback_data="battle:move:left")
        builder.button(text="➡️ Вправо", callback_data="battle:move:right")
        builder.button(text="⚔️ Атаковать", callback_data="battle:attack_select")
        builder.button(text="❌ Отмена выбора", callback_data="battle:deselect")
        builder.adjust(2)
    else:
        builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
        builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
        builder.adjust(2)

    try:
        if msg_id:
            await state.bot.edit_message_text(
                chat_id=user_id,
                message_id=msg_id,
                text=text,
                reply_markup=builder.as_markup(),
                parse_mode="HTML"
            )
        else:
            msg = await state.bot.send_message(user_id, text, reply_markup=builder.as_markup(), parse_mode="HTML")
            await state.update_data(battle_msg_id=msg.message_id)
    except Exception:
        pass


# === Запуск боя ===
@router.message(Command("testbattle"))
async def cmd_test_battle(message: Message, state: FSMContext):
    if not await pvp_available(message.from_user.id):
        await message.answer("⚔️ PvP сейчас недоступен.")
        return

    battle = await create_battle(message.from_user.id, 999999)
    await state.update_data(match_id=battle['match_id'], selected_sm_idx=-1)
    await state.set_state(BattleState.in_battle)

    await update_battle_ui(battle, state, message.from_user.id)


# === Выбор снеговика ===
@router.callback_query(BattleState.in_battle, F.data == "battle:select")
async def battle_select(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']

    text = "🎯 <b>Выбери снеговика для действия:</b>\n\n"
    builder = InlineKeyboardBuilder()

    for i, sm in enumerate(team):
        if sm['alive'] and not (sm['has_moved'] and sm['has_attacked']):
            cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
            name_text = f" ({sm['name']})" if sm['name'] else ""
            text += f"✅ {cfg['emoji']} {cfg['name']}{name_text}\n"
            builder.button(text=f"Выбрать {cfg['emoji']}", callback_data=f"battle:pick:{i}")

    builder.button(text="⬅️ К полю", callback_data="battle:deselect")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data.startswith("battle:pick:"))
async def battle_pick(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    idx = int(callback.data.split(":")[2])
    await state.update_data(selected_sm_idx=idx)
    await update_battle_ui(battle, state, callback.from_user.id)
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data == "battle:deselect")
async def battle_deselect(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    await state.update_data(selected_sm_idx=-1)
    await update_battle_ui(battle, state, callback.from_user.id)
    await callback.answer()


# === Перемещение ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:move:"))
async def battle_move(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    selected_idx = data.get('selected_sm_idx', -1)
    if not battle or selected_idx == -1:
        await callback.answer("❌ Сначала выбери снеговика", show_alert=True)
        return

    direction = callback.data.split(":")[2]
    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    if sm['has_moved']:
        await callback.answer("❌ Этот снеговик уже перемещался в этом ходу", show_alert=True)
        return

    dx, dy = 0, 0
    if direction == "up":
        dy = -1
    elif direction == "down":
        dy = 1
    elif direction == "left":
        dx = -1
    elif direction == "right":
        dx = 1

    new_x = sm['x'] + dx
    new_y = sm['y'] + dy

    if not (0 <= new_x < PVP_FIELD_SIZE and 0 <= new_y < PVP_FIELD_SIZE):
        await callback.answer("❌ Нельзя выйти за границы поля!", show_alert=True)
        return

    if battle['field'][new_y][new_x] is not None:
        await callback.answer("❌ Эта клетка занята!", show_alert=True)
        return

    battle['field'][sm['y']][sm['x']] = None
    sm['x'] = new_x
    sm['y'] = new_y
    battle['field'][new_y][new_x] = sm
    sm['has_moved'] = True

    cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
    battle['log'].append(f"🚶 {cfg['emoji']} переместился")

    await update_battle_ui(battle, state, callback.from_user.id)
    await callback.answer("✅ Перемещено")


# === Выбор цели для атаки ===
@router.callback_query(BattleState.in_battle, F.data == "battle:attack_select")
async def battle_attack_select(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    selected_idx = data.get('selected_sm_idx', -1)
    if not battle or selected_idx == -1:
        await callback.answer("❌ Сначала выбери снеговика", show_alert=True)
        return

    is_attacker = callback.from_user.id == battle['attacker_id']
    atk_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = atk_team[selected_idx]

    if sm['has_attacked']:
        await callback.answer("❌ Этот снеговик уже атаковал в этом ходу", show_alert=True)
        return

    if sm['damage'] == 0:
        await callback.answer("❌ Этот снеговик не может атаковать (урон 0)", show_alert=True)
        return

    targets = battle['defender_team'] if is_attacker else battle['attacker_team']
    alive_targets = [(i, t) for i, t in enumerate(targets) if t['alive']]

    if not alive_targets:
        await callback.answer("❌ Нет живых целей", show_alert=True)
        return

    text = "🎯 <b>Выбери цель для атаки:</b>\n\n"
    builder = InlineKeyboardBuilder()
    for i, t in alive_targets:
        cfg = PVP_SNOWMEN_CLASSES[t['class_key']]
        name_text = f" ({t['name']})" if t['name'] else ""
        text += f"🟥 {cfg['emoji']} {cfg['name']}{name_text} (❤️ {t['hp']})\n"
        builder.button(text=f"Атаковать {cfg['emoji']}", callback_data=f"battle:attack_exec:{i}")

    builder.button(text="⬅️ Отмена", callback_data="battle:deselect")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


# === Выполнение атаки ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:attack_exec:"))
async def battle_attack_exec(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    selected_idx = data.get('selected_sm_idx', -1)
    if not battle or selected_idx == -1:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    target_idx = int(callback.data.split(":")[2])
    is_attacker = callback.from_user.id == battle['attacker_id']

    atk_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    def_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    atk = atk_team[selected_idx]
    target = def_team[target_idx]

    dmg = atk['damage']
    armor_absorb = target['armor']
    actual_dmg = max(0, dmg - armor_absorb)

    target['armor'] = max(0, target['armor'] - armor_absorb)
    target['hp'] -= actual_dmg

    atk_cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
    tgt_cfg = PVP_SNOWMEN_CLASSES[target['class_key']]
    battle['log'].append(f"⚔️ {atk_cfg['emoji']} наносит {actual_dmg} урона по {tgt_cfg['emoji']}!")

    if target['hp'] <= 0:
        target['hp'] = 0
        target['alive'] = False
        battle['field'][target['y']][target['x']] = None
        battle['log'].append(f"💀 {tgt_cfg['emoji']} повержен!")

    atk['has_attacked'] = True

    if await check_victory(battle, state):
        return

    await state.update_data(selected_sm_idx=-1)
    await update_battle_ui(battle, state, callback.from_user.id)
    await callback.answer(f"⚔️ Нанесено {actual_dmg} урона!")


# === Завершение хода ===
@router.callback_query(BattleState.in_battle, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    if battle['current_turn'] == 'attacker':
        battle['current_turn'] = 'defender'
        for sm in battle['defender_team']:
            sm['has_moved'] = False
            sm['has_attacked'] = False
        battle['log'].append("🔄 Ход переходит к Защитнику")
    else:
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        for sm in battle['attacker_team']:
            sm['has_moved'] = False
            sm['has_attacked'] = False
        battle['log'].append("🔄 Ход переходит к Атакующему")

    await state.update_data(selected_sm_idx=-1)
    await update_battle_ui(battle, state, callback.from_user.id)
    await callback.answer("✅ Ход завершён")


# === Проверка победы ===
async def check_victory(battle: dict, state: FSMContext) -> bool:
    atk_alive = sum(1 for sm in battle['attacker_team'] if sm['alive'])
    def_alive = sum(1 for sm in battle['defender_team'] if sm['alive'])

    if atk_alive == 0 or def_alive == 0:
        battle['status'] = 'finished'
        winner_id = battle['attacker_id'] if def_alive == 0 else battle['defender_id']
        loser_id = battle['defender_id'] if def_alive == 0 else battle['attacker_id']

        await ny_add_snow(winner_id, PVP_REWARD_WIN)
        await ny_add_chests(winner_id, 1)
        await ny_add_snow(loser_id, PVP_REWARD_LOSE)

        data = await state.get_data()
        msg_id = data.get('battle_msg_id')

        winner_text = "🏆 <b>ПОБЕДА!</b>\n\nТвоя команда уничтожила врага!\n\n💰 Награда:\n+50 ❄ базовая награда\n🎁 +1 шкатулка победителя"
        loser_text = "💀 <b>ПОРАЖЕНИЕ...</b>\n\nТвоя команда разбита.\n\n💰 Утешение:\n+10 ❄"

        try:
            if battle['attacker_id'] != 999999 and msg_id:
                await state.bot.edit_message_text(
                    chat_id=battle['attacker_id'],
                    message_id=msg_id,
                    text=winner_text if winner_id == battle['attacker_id'] else loser_text,
                    parse_mode="HTML"
                )
        except Exception:
            pass

        await state.clear()
        return True
    return False