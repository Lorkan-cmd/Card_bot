import json
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config import (
    PVP_SNOWMEN_CLASSES, PVP_TEAM_SIZE, PVP_FIELD_SIZE,
    PVP_REWARD_WIN, PVP_REWARD_LOSE, PVP_ATTACK_RANGE
)
from database.db import pvp_available, ny_add_snow, ny_add_chests
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()

CLASS_EMOJI = {
    'defender': '🛡️',
    'fighter': '⚔️',
    'worker': '🔨',
    'healer': '💚',
    'shooter': '🎯',
    'grenadier': '💣'
}


class BattleState(StatesGroup):
    in_battle = State()


active_battles = {}


def get_coord(x, y):
    """Преобразует координаты в формат A1, B2 и т.д."""
    return f"{chr(65 + x)}{y + 1}"


async def save_battle_to_db(battle: dict):
    """Сохраняет состояние боя в БД"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE pvp_matches SET field_state = ?, turn = ?, current_player = ?, winner_id = ?, status = ? WHERE attacker_id = ? AND defender_id = ? AND status = 'active'",
            (json.dumps(battle['field']), battle['round_number'], battle['current_turn'],
             battle.get('winner_id'), battle['status'], battle['attacker_id'], battle['defender_id'])
        )
        await db.commit()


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
    attacker_team, defender_team = [], []

    for i, row in enumerate(atk_rows):
        sm = {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4],
              'max_armor': row[5], 'damage': row[6], 'speed': row[7], 'level': row[8], 'name': row[9],
              'x': 0, 'y': i * 2, 'alive': True, 'has_moved': False, 'has_attacked': False, 'has_used_ability': False,
              'attack_range': PVP_ATTACK_RANGE.get(row[1], 1), 'stunned': 0}
        attacker_team.append(sm)
        field[sm['y']][sm['x']] = sm

    for i, row in enumerate(def_rows):
        sm = {'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3], 'armor': row[4],
              'max_armor': row[5], 'damage': row[6], 'speed': row[7], 'level': row[8], 'name': row[9],
              'x': PVP_FIELD_SIZE - 1, 'y': i * 2, 'alive': True, 'has_moved': False, 'has_attacked': False,
              'has_used_ability': False,
              'attack_range': PVP_ATTACK_RANGE.get(row[1], 1), 'stunned': 0}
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
        'log': [],
        'attacker_msg_id': None,
        'defender_msg_id': None,
    }
    active_battles[battle['match_id']] = battle

    # Создаём запись в БД
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO pvp_matches (attacker_id, defender_id, attacker_team, defender_team, field_state, turn, current_player, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'active')""",
            (attacker_id, defender_id, json.dumps([r[1] for r in atk_rows]), json.dumps([r[1] for r in def_rows]),
             json.dumps(field), 1, 'attacker')
        )
        await db.commit()

    return battle


def get_reachable_cells(battle: dict, sm: dict) -> list:
    reachable = []
    directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
    for dx, dy in directions:
        for step in range(1, sm['speed'] + 1):
            nx, ny = sm['x'] + dx * step, sm['y'] + dy * step
            if not (0 <= nx < PVP_FIELD_SIZE and 0 <= ny < PVP_FIELD_SIZE):
                break
            if battle['field'][ny][nx] is not None:
                break
            reachable.append((nx, ny))
    return reachable


def get_attack_targets(battle: dict, sm: dict, is_attacker: bool) -> list:
    targets = []
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']
    for i, enemy in enumerate(enemy_team):
        if not enemy['alive']:
            continue
        dist = abs(sm['x'] - enemy['x']) + abs(sm['y'] - enemy['y'])
        if dist <= sm['attack_range']:
            targets.append((i, enemy))
    return targets


def render_battle_ui(battle: dict, viewer_id: int, selected_idx: int = -1, mode: str = 'normal') -> tuple:
    is_attacker = viewer_id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']
    is_my_turn = (is_attacker and battle['current_turn'] == 'attacker') or (
                not is_attacker and battle['current_turn'] == 'defender')

    # 1. Текстовая сетка 10x10
    grid_lines = []
    reachable = get_reachable_cells(battle, my_team[selected_idx]) if selected_idx != -1 and mode == 'move' else []
    attack_targets = [t[1] for t in get_attack_targets(battle, my_team[selected_idx],
                                                       is_attacker)] if selected_idx != -1 and mode == 'attack' else []

    for y in range(PVP_FIELD_SIZE):
        row_chars = []
        for x in range(PVP_FIELD_SIZE):
            cell = battle['field'][y][x]
            if mode == 'move' and (x, y) in reachable:
                row_chars.append('🟩')
            elif mode == 'attack' and cell in attack_targets:
                row_chars.append('🎯')
            elif cell is None:
                row_chars.append('⬜')
            else:
                is_selected = (selected_idx != -1 and my_team[selected_idx] == cell)
                is_mine = cell in my_team
                emoji = CLASS_EMOJI.get(cell['class_key'], '❓')
                if is_selected:
                    row_chars.append(f'🟢{emoji}')
                elif is_mine:
                    row_chars.append(f'🔵{emoji}')
                else:
                    row_chars.append(f'🔴{emoji}')
        grid_lines.append(''.join(row_chars))

    grid_text = '\n'.join(grid_lines)

    # 2. Информационная панель
    info_lines = [
        f"❄️ <b>СНЕЖНОЕ PvP</b> | Раунд {battle['round_number']}",
        f"Ход: <b>{'ТВОЙ' if is_my_turn else 'ПРОТИВНИКА'}</b>\n",
        f"👤 Твой отряд: {sum(1 for s in my_team if s['alive'])}/{len(my_team)}",
        f"👤 Противник: {sum(1 for s in enemy_team if s['alive'])}/{len(enemy_team)}\n"
    ]

    if selected_idx != -1:
        sm = my_team[selected_idx]
        emoji = CLASS_EMOJI.get(sm['class_key'], '❓')
        name = sm['name'] or PVP_SNOWMEN_CLASSES[sm['class_key']]['name']
        status = "✅ Готов" if not sm['has_moved'] and not sm['has_attacked'] else "⏳ Действовал"
        if sm['stunned'] > 0:
            status = "💫 Оглушён"

        info_lines.extend([
            f"<b>{emoji} {name}</b> (Ур. {sm['level']}) - {status}",
            f"❤️ {sm['hp']}/{sm['max_hp']} | 🛡️ {sm['armor']}/{sm['max_armor']} | ⚔️ {sm['damage']}",
            f"👣 Скорость: {sm['speed']} | 🎯 Дальность: {sm['attack_range']}\n"
        ])
    else:
        info_lines.append("<i>Выбери снеговика на поле или через меню ниже</i>\n")

    if battle['log']:
        info_lines.append(f"📜 <i>{battle['log'][-1]}</i>")

    info_text = '\n'.join(info_lines)

    # 3. Клавиатура
    builder = InlineKeyboardBuilder()

    if mode == 'move' and selected_idx != -1:
        info_text += "\n<b>Выбери клетку для перемещения:</b>"
        for x, y in reachable:
            builder.button(text=f"🟩 {get_coord(x, y)}", callback_data=f"battle:move_exec:{x}:{y}")
        builder.button(text="❌ Отмена", callback_data="battle:deselect")
        builder.adjust(3)

    elif mode == 'attack' and selected_idx != -1:
        info_text += "\n<b>Выбери цель для атаки:</b>"
        for i, enemy in get_attack_targets(battle, my_team[selected_idx], is_attacker):
            emoji = CLASS_EMOJI.get(enemy['class_key'], '❓')
            name = enemy['name'] or PVP_SNOWMEN_CLASSES[enemy['class_key']]['name']
            builder.button(text=f"🎯 {get_coord(enemy['x'], enemy['y'])} {emoji} {name}",
                           callback_data=f"battle:attack_exec:{i}")
        builder.button(text="❌ Отмена", callback_data="battle:deselect")
        builder.adjust(2)

    elif selected_idx != -1:
        sm = my_team[selected_idx]
        if not sm['has_moved'] and sm['stunned'] == 0:
            builder.button(text="🚶 Передвинуть", callback_data="battle:action_move")
        if not sm['has_attacked'] and sm['damage'] > 0 and sm['stunned'] == 0:
            builder.button(text="⚔️ Атаковать", callback_data="battle:action_attack")
        # Здесь можно добавить кнопку "✨ Способность" для будущих расширений
        builder.button(text="↩️ Отменить выбор", callback_data="battle:deselect")
        builder.adjust(2)

    else:
        builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
        builder.button(text="⏭️ Закончить ход", callback_data="battle:end_turn")
        builder.adjust(2)

    return info_text + "\n\n" + grid_text, builder.as_markup()


async def update_battle_ui(battle: dict, bot: Bot, selected_idx: int = -1, mode: str = 'normal'):
    text_atk, kb_atk = render_battle_ui(battle, battle['attacker_id'], selected_idx, mode)
    text_def, kb_def = render_battle_ui(battle, battle['defender_id'], selected_idx, mode)

    if battle['attacker_id'] != 999999:
        try:
            if battle['attacker_msg_id']:
                await bot.edit_message_text(chat_id=battle['attacker_id'], message_id=battle['attacker_msg_id'],
                                            text=text_atk, reply_markup=kb_atk, parse_mode="HTML")
            else:
                msg = await bot.send_message(battle['attacker_id'], text_atk, reply_markup=kb_atk, parse_mode="HTML")
                battle['attacker_msg_id'] = msg.message_id
        except Exception as e:
            logger.error(f"UI Atk Error: {e}")

    if battle['defender_id'] != 999999:
        try:
            if battle['defender_msg_id']:
                await bot.edit_message_text(chat_id=battle['defender_id'], message_id=battle['defender_msg_id'],
                                            text=text_def, reply_markup=kb_def, parse_mode="HTML")
            else:
                msg = await bot.send_message(battle['defender_id'], text_def, reply_markup=kb_def, parse_mode="HTML")
                battle['defender_msg_id'] = msg.message_id
        except Exception as e:
            logger.error(f"UI Def Error: {e}")


@router.message(Command("testbattle"))
async def cmd_test_battle(message: Message, state: FSMContext):
    if not await pvp_available(message.from_user.id):
        await message.answer("⚔️ PvP недоступен. Включи в админке.")
        return

    battle = await create_battle(message.from_user.id, 999999)
    await state.update_data(match_id=battle['match_id'], selected_sm_idx=-1, battle_mode='normal')
    await state.set_state(BattleState.in_battle)

    text, kb = render_battle_ui(battle, message.from_user.id, -1, 'normal')
    msg = await message.answer(text, reply_markup=kb, parse_mode="HTML")
    battle['attacker_msg_id'] = msg.message_id


@router.callback_query(BattleState.in_battle, F.data == "battle:select")
async def battle_select(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle: return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']

    text = "<b>Выбери снеговика:</b>\n\n"
    builder = InlineKeyboardBuilder()
    for i, sm in enumerate(team):
        if sm['alive']:
            emoji = CLASS_EMOJI.get(sm['class_key'], '❓')
            name = sm['name'] or PVP_SNOWMEN_CLASSES[sm['class_key']]['name']
            text += f"{emoji} {name} (❤️{sm['hp']})\n"
            builder.button(text=f"Выбрать {emoji}", callback_data=f"battle:pick:{i}")
    builder.button(text="↩️ Назад", callback_data="battle:deselect")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data.startswith("battle:pick:"))
async def battle_pick(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle: return
    idx = int(callback.data.split(":")[2])
    await state.update_data(selected_sm_idx=idx, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=idx, mode='normal')
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data == "battle:deselect")
async def battle_deselect(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle: return
    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data == "battle:action_move")
async def battle_action_move(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1: return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    if sm['has_moved'] or sm['stunned'] > 0:
        await callback.answer("❌ Нельзя переместиться", show_alert=True)
        return

    reachable = get_reachable_cells(battle, sm)
    if not reachable:
        await callback.answer("❌ Нет доступных клеток", show_alert=True)
        return

    await state.update_data(battle_mode='move')
    await update_battle_ui(battle, callback.bot, selected_idx=selected_idx, mode='move')
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data.startswith("battle:move_exec:"))
async def battle_move_exec(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1: return

    parts = callback.data.split(":")
    new_x, new_y = int(parts[2]), int(parts[3])

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    reachable = get_reachable_cells(battle, sm)
    if (new_x, new_y) not in reachable:
        await callback.answer("❌ Сюда нельзя", show_alert=True)
        return

    battle['field'][sm['y']][sm['x']] = None
    sm['x'], sm['y'] = new_x, new_y
    battle['field'][new_y][new_x] = sm
    sm['has_moved'] = True

    emoji = CLASS_EMOJI.get(sm['class_key'], '❓')
    battle['log'].append(f"🚶 {emoji} переместился на {get_coord(new_x, new_y)}")

    await save_battle_to_db(battle)
    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer("✅ Перемещено")


@router.callback_query(BattleState.in_battle, F.data == "battle:action_attack")
async def battle_action_attack(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1: return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    if sm['has_attacked'] or sm['damage'] == 0 or sm['stunned'] > 0:
        await callback.answer("❌ Нельзя атаковать", show_alert=True)
        return

    targets = get_attack_targets(battle, sm, is_attacker)
    if not targets:
        await callback.answer("❌ Нет целей в радиусе атаки", show_alert=True)
        return

    await state.update_data(battle_mode='attack')
    await update_battle_ui(battle, callback.bot, selected_idx=selected_idx, mode='attack')
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data.startswith("battle:attack_exec:"))
async def battle_attack_exec(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1: return

    target_idx = int(callback.data.split(":")[2])
    is_attacker = callback.from_user.id == battle['attacker_id']

    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    atk = my_team[selected_idx]
    target = enemy_team[target_idx]

    dist = abs(atk['x'] - target['x']) + abs(atk['y'] - target['y'])
    if dist > atk['attack_range']:
        await callback.answer("❌ Цель слишком далеко", show_alert=True)
        return

    dmg = atk['damage']
    armor_absorb = min(target['armor'], dmg)
    actual_dmg = dmg - armor_absorb

    target['armor'] -= armor_absorb
    target['hp'] -= actual_dmg

    atk_emoji = CLASS_EMOJI.get(atk['class_key'], '❓')
    tgt_emoji = CLASS_EMOJI.get(target['class_key'], '❓')
    battle['log'].append(f"⚔️ {atk_emoji} нанёс {actual_dmg} урона по {tgt_emoji}!")

    if target['hp'] <= 0:
        target['hp'] = 0
        target['alive'] = False
        battle['field'][target['y']][target['x']] = None
        battle['log'].append(f"💀 {tgt_emoji} повержен!")

    atk['has_attacked'] = True

    if await check_victory(battle, callback.bot, state):
        return

    await save_battle_to_db(battle)
    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer(f"⚔️ Нанесено {actual_dmg} урона!")


@router.callback_query(BattleState.in_battle, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle: return

    if battle['current_turn'] == 'attacker':
        for sm in battle['attacker_team']:
            if sm['stunned'] > 0: sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
            sm['has_used_ability'] = False
        battle['current_turn'] = 'defender'
        battle['log'].append("🔄 Ход переходит к Защитнику")
    else:
        for sm in battle['defender_team']:
            if sm['stunned'] > 0: sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
            sm['has_used_ability'] = False
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        battle['log'].append(f"🔄 Раунд {battle['round_number']}, ход Атакующего")

    await save_battle_to_db(battle)
    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer("✅ Ход завершён")


async def check_victory(battle: dict, bot: Bot, state: FSMContext) -> bool:
    atk_alive = sum(1 for sm in battle['attacker_team'] if sm['alive'])
    def_alive = sum(1 for sm in battle['defender_team'] if sm['alive'])

    if atk_alive == 0 or def_alive == 0:
        battle['status'] = 'finished'
        winner_id = battle['attacker_id'] if def_alive == 0 else battle['defender_id']

        await ny_add_snow(winner_id, PVP_REWARD_WIN)
        await ny_add_chests(winner_id, 1)
        await save_battle_to_db(battle)

        text = f"🏆 <b>ПОБЕДА!</b>\n\nТвой отряд уничтожил врага!\n💰 +{PVP_REWARD_WIN} ❄\n🎁 +1 шкатулка"
        try:
            if battle['attacker_id'] != 999999 and battle['attacker_msg_id']:
                await bot.edit_message_text(chat_id=battle['attacker_id'], message_id=battle['attacker_msg_id'],
                                            text=text, parse_mode="HTML")
        except Exception:
            pass
        await state.clear()
        return True
    return False