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
    PVP_REWARD_WIN, PVP_REWARD_LOSE, PVP_ATTACK_RANGE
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


# === Эмодзи ролей ===
ROLE_EMOJI = {
    'fighter': '⚔️',
    'defender': '🛡️',
    'worker': '🔧',
    'shooter': '🏹',
    'grenadier': '💣',
    'healer': '💚',
}


# === Создание боя ===
async def create_battle(attacker_id: int, defender_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor,
                          s.damage, s.speed, s.level, s.name
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id
                   WHERE t.user_id = ? ORDER BY t.slot""",
                (attacker_id,)
        ) as cur:
            atk_rows = await cur.fetchall()
        async with db.execute(
                """SELECT s.id, s.class_key, s.hp, s.max_hp, s.armor, s.max_armor,
                          s.damage, s.speed, s.level, s.name
                   FROM pvp_teams t JOIN pvp_snowmen s ON t.snowman_id = s.id
                   WHERE t.user_id = ? ORDER BY t.slot""",
                (defender_id,)
        ) as cur:
            def_rows = await cur.fetchall()

    field = [[None for _ in range(PVP_FIELD_SIZE)] for _ in range(PVP_FIELD_SIZE)]

    attacker_team = []
    for i, row in enumerate(atk_rows):
        sm = {
            'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3],
            'armor': row[4], 'max_armor': row[5], 'damage': row[6], 'speed': row[7],
            'level': row[8], 'name': row[9],
            'x': 0, 'y': i * 2,  # Размещаем через клетку
            'alive': True,
            'has_moved': False, 'has_attacked': False, 'has_used_ability': False,
            'attack_range': PVP_ATTACK_RANGE.get(row[1], 1),
            'stunned': 0,
        }
        attacker_team.append(sm)
        field[sm['y']][sm['x']] = sm

    defender_team = []
    for i, row in enumerate(def_rows):
        sm = {
            'db_id': row[0], 'class_key': row[1], 'hp': row[2], 'max_hp': row[3],
            'armor': row[4], 'max_armor': row[5], 'damage': row[6], 'speed': row[7],
            'level': row[8], 'name': row[9],
            'x': PVP_FIELD_SIZE - 1, 'y': i * 2,
            'alive': True,
            'has_moved': False, 'has_attacked': False, 'has_used_ability': False,
            'attack_range': PVP_ATTACK_RANGE.get(row[1], 1),
            'stunned': 0,
        }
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
        'status': 'active',  # active, draw_offer, finished
        'draw_offer_from': None,
        'log': [],
        'attacker_msg_id': None,
        'defender_msg_id': None,
    }
    active_battles[battle['match_id']] = battle
    return battle


# === Расстояние между клетками (манхэттенское) ===
def manhattan_distance(x1, y1, x2, y2):
    return abs(x1 - x2) + abs(y1 - y2)


# === Получить доступные клетки для перемещения ===
def get_reachable_cells(battle: dict, sm: dict) -> list:
    """Возвращает список (x, y) клеток, куда может переместиться снеговик."""
    reachable = []
    speed = sm['speed']

    # 4 направления
    directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
    for dx, dy in directions:
        for step in range(1, speed + 1):
            nx, ny = sm['x'] + dx * step, sm['y'] + dy * step
            # Проверка границ
            if not (0 <= nx < PVP_FIELD_SIZE and 0 <= ny < PVP_FIELD_SIZE):
                break
            # Проверка занятости
            if battle['field'][ny][nx] is not None:
                break
            reachable.append((nx, ny))

    return reachable


# === Получить цели в радиусе атаки ===
def get_attack_targets(battle: dict, sm: dict, is_attacker: bool) -> list:
    """Возвращает список индексов врагов в радиусе атаки."""
    targets = []
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    for i, enemy in enumerate(enemy_team):
        if not enemy['alive']:
            continue
        dist = manhattan_distance(sm['x'], sm['y'], enemy['x'], enemy['y'])
        if dist <= sm['attack_range']:
            targets.append(i)

    return targets


# === Отрисовка поля ===
def render_field(battle: dict, viewer_id: int, selected_idx: int = -1, mode: str = 'normal') -> str:
    field = battle['field']
    is_attacker = viewer_id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    is_my_turn = (is_attacker and battle['current_turn'] == 'attacker') or \
                 (not is_attacker and battle['current_turn'] == 'defender')

    # Подсветка доступных клеток
    highlighted_move = set()
    highlighted_attack = set()
    if selected_idx != -1 and mode == 'move':
        sm = my_team[selected_idx]
        for x, y in get_reachable_cells(battle, sm):
            highlighted_move.add((x, y))
    elif selected_idx != -1 and mode == 'attack':
        sm = my_team[selected_idx]
        for i in get_attack_targets(battle, sm, is_attacker):
            enemy = enemy_team[i]
            highlighted_attack.add((enemy['x'], enemy['y']))

    text = f"⚔️ <b>Раунд {battle['round_number']}</b> | Ход: "
    text += "<b>ТВОЙ</b>\n\n" if is_my_turn else "СОПЕРНИКА\n\n"

    # Рендер поля
    for y in range(PVP_FIELD_SIZE):
        row_text = ""
        for x in range(PVP_FIELD_SIZE):
            cell = field[y][x]

            if (x, y) in highlighted_move:
                row_text += "🟩"  # Доступно для перемещения
                continue
            if (x, y) in highlighted_attack:
                row_text += "🎯"  # Цель для атаки
                continue

            if cell is None:
                row_text += "⬜"
            else:
                role = ROLE_EMOJI.get(cell['class_key'], '?')
                is_selected = (selected_idx != -1 and
                               my_team[selected_idx]['x'] == x and
                               my_team[selected_idx]['y'] == y)
                is_mine = cell in my_team

                if is_selected:
                    row_text += f"🔹{role}"
                elif is_mine:
                    row_text += f"🟦{role}"
                else:
                    # Враг: стикер снеговика + роль
                    row_text += f"🟥⛄{role}"
        text += row_text + "\n"

    # Легенда
    text += "\n🔹 Выбран | 🟦 Свой | 🟥⛄ Враг | 🟩 Ход | 🎯 Цель\n"

    # Моя команда с HP
    text += "\n<b>Твоя команда:</b>\n"
    for i, sm in enumerate(my_team):
        if sm['alive']:
            role = ROLE_EMOJI.get(sm['class_key'], '?')
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            if sm['stunned'] > 0:
                status = "💫"
            highlight = " 👈" if i == selected_idx else ""
            text += f"{status} {role}{name_text}: ❤️{sm['hp']}/{sm['max_hp']} 🛡️{sm['armor']} ⚡{sm['speed']}{highlight}\n"

    # Вражеская команда (роль без HP)
    text += "\n<b>Вражеская команда:</b>\n"
    for sm in enemy_team:
        if sm['alive']:
            role = ROLE_EMOJI.get(sm['class_key'], '?')
            name_text = f" ({sm['name']})" if sm['name'] else ""
            text += f"⛄{role}{name_text}\n"

    if battle['log']:
        text += f"\n📜 <i>{battle['log'][-1]}</i>"

    return text


# === Построение кнопок ===
def build_battle_keyboard(selected_idx: int, mode: str = 'normal', my_team: list = None) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()

    if mode == 'move' and selected_idx != -1 and my_team:
        # Режим выбора клетки для перемещения
        sm = my_team[selected_idx]
        # Здесь нужны reachable_cells, но они зависят от battle.
        # Поэтому этот режим обрабатывается отдельно в battle_action_move
        builder.button(text="❌ Отмена", callback_data="battle:deselect")
        builder.adjust(1)
    elif mode == 'attack' and selected_idx != -1:
        builder.button(text="❌ Отмена", callback_data="battle:deselect")
        builder.adjust(1)
    elif selected_idx != -1:
        # Снеговик выбран — меню действий
        sm = my_team[selected_idx] if my_team else None
        if sm and not sm['has_moved'] and sm['stunned'] == 0:
            builder.button(text="🚶 Переместить", callback_data="battle:action_move")
        if sm and not sm['has_attacked'] and sm['damage'] > 0 and sm['stunned'] == 0:
            builder.button(text="⚔️ Атаковать", callback_data="battle:action_attack")
        builder.button(text="❌ Отмена выбора", callback_data="battle:deselect")
        builder.adjust(2)
    else:
        # Снеговик не выбран — главное меню
        builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
        builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
        builder.button(text="🤝 Предложить ничью", callback_data="battle:draw_offer")
        builder.button(text="🏳️ Сдаться", callback_data="battle:surrender")
        builder.adjust(2)

    return builder


# === Обновление UI ===
async def update_battle_ui(battle: dict, bot: Bot, selected_idx: int = -1, mode: str = 'normal'):
    text_atk = render_field(battle, battle['attacker_id'], selected_idx, mode)
    text_def = render_field(battle, battle['defender_id'], selected_idx, mode)

    my_team_atk = battle['attacker_team']
    my_team_def = battle['defender_team']

    kb_atk = build_battle_keyboard(selected_idx, mode, my_team_atk).as_markup()
    kb_def = build_battle_keyboard(selected_idx, mode, my_team_def).as_markup()

    if battle['attacker_id'] != 999999:
        try:
            if battle['attacker_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['attacker_id'],
                    message_id=battle['attacker_msg_id'],
                    text=text_atk,
                    reply_markup=kb_atk,
                    parse_mode="HTML"
                )
            else:
                msg = await bot.send_message(
                    battle['attacker_id'], text_atk,
                    reply_markup=kb_atk, parse_mode="HTML"
                )
                battle['attacker_msg_id'] = msg.message_id
        except Exception as e:
            logger.error(f"Ошибка обновления UI атакующего: {e}")

    if battle['defender_id'] != 999999:
        try:
            if battle['defender_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['defender_id'],
                    message_id=battle['defender_msg_id'],
                    text=text_def,
                    reply_markup=kb_def,
                    parse_mode="HTML"
                )
            else:
                msg = await bot.send_message(
                    battle['defender_id'], text_def,
                    reply_markup=kb_def, parse_mode="HTML"
                )
                battle['defender_msg_id'] = msg.message_id
        except Exception as e:
            logger.error(f"Ошибка обновления UI защитника: {e}")


# === Запуск теста ===
@router.message(Command("testbattle"))
async def cmd_test_battle(message: Message, state: FSMContext):
    if not await pvp_available(message.from_user.id):
        await message.answer("⚔️ PvP сейчас недоступен. Включи в админке.")
        return

    battle = await create_battle(message.from_user.id, 999999)
    await state.update_data(match_id=battle['match_id'], selected_sm_idx=-1, battle_mode='normal')
    await state.set_state(BattleState.in_battle)

    text = render_field(battle, message.from_user.id, -1, 'normal')
    kb = build_battle_keyboard(-1, 'normal', battle['attacker_team']).as_markup()
    msg = await message.answer(text, reply_markup=kb, parse_mode="HTML")
    battle['attacker_msg_id'] = msg.message_id


# === Выбор снеговика (список) ===
@router.callback_query(BattleState.in_battle, F.data == "battle:select")
async def battle_select(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']

    text = "🎯 <b>Выбери снеговика:</b>\n\n"
    builder = InlineKeyboardBuilder()

    for i, sm in enumerate(team):
        if sm['alive']:
            role = ROLE_EMOJI.get(sm['class_key'], '?')
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            if sm['stunned'] > 0:
                status = "💫"
            text += f"{status} {role}{name_text}: ❤️{sm['hp']}/{sm['max_hp']}\n"
            builder.button(text=f"{role} {sm['name'] or PVP_SNOWMEN_CLASSES[sm['class_key']]['name']}",
                           callback_data=f"battle:pick:{i}")

    builder.button(text="⬅️ К полю", callback_data="battle:deselect")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


# === Конкретный выбор ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:pick:"))
async def battle_pick(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    idx = int(callback.data.split(":")[2])
    await state.update_data(selected_sm_idx=idx, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=idx, mode='normal')
    await callback.answer()


# === Отмена выбора ===
@router.callback_query(BattleState.in_battle, F.data == "battle:deselect")
async def battle_deselect(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer()


# === Переместить (показать список клеток) ===
@router.callback_query(BattleState.in_battle, F.data == "battle:action_move")
async def battle_action_move(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1:
        await callback.answer("❌ Сначала выбери снеговика", show_alert=True)
        return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    if sm['has_moved']:
        await callback.answer("❌ Этот снеговик уже перемещался", show_alert=True)
        return
    if sm['stunned'] > 0:
        await callback.answer("❌ Снеговик оглушён!", show_alert=True)
        return

    reachable = get_reachable_cells(battle, sm)

    if not reachable:
        await callback.answer("❌ Нет доступных клеток для перемещения", show_alert=True)
        return

    # Показываем поле с подсветкой и список кнопок направлений
    text = render_field(battle, callback.from_user.id, selected_idx, 'move')
    text += "\n\n<b>Куда переместить?</b>\n"

    builder = InlineKeyboardBuilder()

    # Группируем по направлениям
    dirs = {
        'up': [(x, y) for x, y in reachable if y < sm['y'] and x == sm['x']],
        'down': [(x, y) for x, y in reachable if y > sm['y'] and x == sm['x']],
        'left': [(x, y) for x, y in reachable if x < sm['x'] and y == sm['y']],
        'right': [(x, y) for x, y in reachable if x > sm['x'] and y == sm['y']],
    }

    dir_names = {'up': '⬆️', 'down': '⬇️', 'left': '⬅️', 'right': '➡️'}

    for dir_key, cells in dirs.items():
        if cells:
            # Сортируем по расстоянию
            if dir_key in ('up', 'left'):
                cells_sorted = sorted(cells, reverse=True)
            else:
                cells_sorted = sorted(cells)
            for x, y in cells_sorted:
                dist = abs(x - sm['x']) + abs(y - sm['y'])
                builder.button(
                    text=f"{dir_names[dir_key]} {dist} кл.",
                    callback_data=f"battle:move_exec:{x}:{y}"
                )

    builder.button(text="❌ Отмена", callback_data="battle:deselect")
    builder.adjust(2)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


# === Выполнение перемещения ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:move_exec:"))
async def battle_move_exec(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    parts = callback.data.split(":")
    new_x, new_y = int(parts[2]), int(parts[3])

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[selected_idx]

    # Проверка достижимости
    reachable = get_reachable_cells(battle, sm)
    if (new_x, new_y) not in reachable:
        await callback.answer("❌ Нельзя туда переместиться", show_alert=True)
        return

    # Выполняем перемещение
    battle['field'][sm['y']][sm['x']] = None
    sm['x'] = new_x
    sm['y'] = new_y
    battle['field'][new_y][new_x] = sm
    sm['has_moved'] = True

    role = ROLE_EMOJI.get(sm['class_key'], '?')
    battle['log'].append(f"🚶 {role} переместился на ({new_x}, {new_y})")

    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer("✅ Перемещено")


# === Атаковать (показать список целей) ===
@router.callback_query(BattleState.in_battle, F.data == "battle:action_attack")
async def battle_action_attack(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1:
        await callback.answer("❌ Сначала выбери снеговика", show_alert=True)
        return

    is_attacker = callback.from_user.id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']
    sm = my_team[selected_idx]

    if sm['has_attacked']:
        await callback.answer("❌ Этот снеговик уже атаковал", show_alert=True)
        return
    if sm['damage'] == 0:
        await callback.answer("❌ Этот снеговик не может атаковать", show_alert=True)
        return
    if sm['stunned'] > 0:
        await callback.answer("❌ Снеговик оглушён!", show_alert=True)
        return

    targets = get_attack_targets(battle, sm, is_attacker)

    if not targets:
        await callback.answer("❌ Нет целей в радиусе атаки", show_alert=True)
        return

    text = render_field(battle, callback.from_user.id, selected_idx, 'attack')
    text += f"\n\n<b>Выбери цель (радиус: {sm['attack_range']}):</b>\n"

    builder = InlineKeyboardBuilder()
    for i in targets:
        enemy = enemy_team[i]
        role = ROLE_EMOJI.get(enemy['class_key'], '?')
        name_text = f" ({enemy['name']})" if enemy['name'] else ""
        dist = manhattan_distance(sm['x'], sm['y'], enemy['x'], enemy['y'])
        builder.button(
            text=f"⛄{role}{name_text} (📏{dist})",
            callback_data=f"battle:attack_exec:{i}"
        )

    builder.button(text="❌ Отмена", callback_data="battle:deselect")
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
    battle = active_battles.get(int(data.get('match_id', 0)))
    selected_idx = int(data.get('selected_sm_idx', -1))
    if not battle or selected_idx == -1:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    target_idx = int(callback.data.split(":")[2])
    is_attacker = callback.from_user.id == battle['attacker_id']

    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    atk = my_team[selected_idx]
    target = enemy_team[target_idx]

    # Проверка радиуса
    dist = manhattan_distance(atk['x'], atk['y'], target['x'], target['y'])
    if dist > atk['attack_range']:
        await callback.answer("❌ Цель слишком далеко", show_alert=True)
        return

    dmg = atk['damage']
    armor_absorb = target['armor']
    actual_dmg = max(0, dmg - armor_absorb)

    target['armor'] = max(0, target['armor'] - armor_absorb)
    target['hp'] -= actual_dmg

    atk_role = ROLE_EMOJI.get(atk['class_key'], '?')
    tgt_role = ROLE_EMOJI.get(target['class_key'], '?')
    battle['log'].append(f"⚔️ {atk_role} → ⛄{tgt_role}: {actual_dmg} урона!")

    if target['hp'] <= 0:
        target['hp'] = 0
        target['alive'] = False
        battle['field'][target['y']][target['x']] = None
        battle['log'].append(f"💀 ⛄{tgt_role} повержен!")

    atk['has_attacked'] = True

    if await check_victory(battle, callback.bot, state):
        return

    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer(f"⚔️ Нанесено {actual_dmg} урона!")


# === Сдаться ===
@router.callback_query(BattleState.in_battle, F.data == "battle:surrender")
async def battle_surrender(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, сдаться", callback_data="battle:surrender_confirm")
    builder.button(text="❌ Нет, продолжить", callback_data="battle:deselect")
    builder.adjust(2)

    await callback.message.edit_text(
        "🏳️ <b>Ты точно хочешь сдаться?</b>\n\n"
        "Противник победит, ты не получишь наград.",
        reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(BattleState.in_battle, F.data == "battle:surrender_confirm")
async def battle_surrender_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    surrender_id = callback.from_user.id
    winner_id = battle['defender_id'] if surrender_id == battle['attacker_id'] else battle['attacker_id']

    battle['status'] = 'finished'

    # Победитель получает награды
    await ny_add_snow(winner_id, PVP_REWARD_WIN)
    await ny_add_chests(winner_id, 1)
    # Проигравший (сдавшийся) не получает ничего

    surrender_text = "🏳️ <b>ТЫ СДАЛСЯ</b>\n\nПротивник побеждает без наград для тебя."
    win_text = f"🏆 <b>ПОБЕДА!</b>\n\nПротивник сдался!\n\n💰 +{PVP_REWARD_WIN} ❄\n🎁 +1 шкатулка"

    try:
        if battle['attacker_msg_id'] and battle['attacker_id'] != 999999:
            await callback.bot.edit_message_text(
                chat_id=battle['attacker_id'],
                message_id=battle['attacker_msg_id'],
                text=surrender_text if surrender_id == battle['attacker_id'] else win_text,
                parse_mode="HTML"
            )
    except Exception:
        pass

    await state.clear()
    await callback.answer()


# === Предложить ничью ===
@router.callback_query(BattleState.in_battle, F.data == "battle:draw_offer")
async def battle_draw_offer(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    if battle['status'] != 'active':
        await callback.answer("❌ Бой уже завершён", show_alert=True)
        return

    battle['status'] = 'draw_offer'
    battle['draw_offer_from'] = callback.from_user.id

    opponent_id = battle['defender_id'] if callback.from_user.id == battle['attacker_id'] else battle['attacker_id']

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять ничью", callback_data="battle:draw_accept")
    builder.button(text="❌ Отклонить", callback_data="battle:draw_decline")
    builder.adjust(2)

    try:
        if opponent_id != 999999:
            await callback.bot.send_message(
                opponent_id,
                "🤝 <b>Противник предлагает ничью!</b>\n\n"
                "Оба получат по 15 ❄ утешения.\n"
                "Принять?",
                reply_markup=builder.as_markup(),
                parse_mode="HTML"
            )
    except Exception as e:
        logger.error(f"Ошибка отправки предложения ничьи: {e}")

    await callback.message.edit_text(
        "🤝 <b>Ты предложил ничью</b>\n\nОжидание ответа противника...",
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "battle:draw_accept")
async def battle_draw_accept(callback: CallbackQuery, state: FSMContext):
    # Ищем бой, где этот пользователь - opponent
    battle = None
    for b in active_battles.values():
        if b['status'] == 'draw_offer' and \
                (b['attacker_id'] == callback.from_user.id or b['defender_id'] == callback.from_user.id):
            battle = b
            break

    if not battle:
        await callback.answer("❌ Предложение не найдено", show_alert=True)
        return

    battle['status'] = 'finished'

    # Оба получают утешительные награды
    await ny_add_snow(battle['attacker_id'], 15)
    await ny_add_snow(battle['defender_id'], 15)

    draw_text = "🤝 <b>НИЧЬЯ!</b>\n\nОба игрока получили по 15 ❄."

    try:
        if battle['attacker_msg_id'] and battle['attacker_id'] != 999999:
            await callback.bot.edit_message_text(
                chat_id=battle['attacker_id'],
                message_id=battle['attacker_msg_id'],
                text=draw_text, parse_mode="HTML"
            )
    except Exception:
        pass

    await callback.message.edit_text(draw_text, parse_mode="HTML")
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "battle:draw_decline")
async def battle_draw_decline(callback: CallbackQuery, state: FSMContext):
    battle = None
    for b in active_battles.values():
        if b['status'] == 'draw_offer' and \
                (b['attacker_id'] == callback.from_user.id or b['defender_id'] == callback.from_user.id):
            battle = b
            break

    if not battle:
        await callback.answer("❌ Предложение не найдено", show_alert=True)
        return

    battle['status'] = 'active'
    battle['draw_offer_from'] = None
    battle['log'].append("❌ Ничья отклонена")

    opponent_id = battle['attacker_id'] if callback.from_user.id == battle['defender_id'] else battle['defender_id']

    try:
        if opponent_id != 999999 and battle['attacker_msg_id'] if opponent_id == battle['attacker_id'] else battle[
            'defender_msg_id']:
            msg_id = battle['attacker_msg_id'] if opponent_id == battle['attacker_id'] else battle['defender_msg_id']
            await callback.bot.send_message(
                opponent_id,
                "❌ <b>Противник отклонил ничью</b>\n\nБой продолжается!",
                parse_mode="HTML"
            )
    except Exception:
        pass

    await callback.message.edit_text("❌ Ты отклонил ничью. Бой продолжается!")
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer()


# === Завершить ход ===
@router.callback_query(BattleState.in_battle, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    # Сбрасываем действия и оглушение
    if battle['current_turn'] == 'attacker':
        for sm in battle['attacker_team']:
            if sm['stunned'] > 0:
                sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
            sm['has_used_ability'] = False
        battle['current_turn'] = 'defender'
        battle['log'].append("🔄 Ход переходит к Защитнику")
    else:
        for sm in battle['defender_team']:
            if sm['stunned'] > 0:
                sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
            sm['has_used_ability'] = False
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        battle['log'].append(f"🔄 Раунд {battle['round_number']}, ход Атакующего")

    await state.update_data(selected_sm_idx=-1, battle_mode='normal')
    await update_battle_ui(battle, callback.bot, selected_idx=-1, mode='normal')
    await callback.answer("✅ Ход завершён")


# === Проверка победы ===
async def check_victory(battle: dict, bot: Bot, state: FSMContext) -> bool:
    atk_alive = sum(1 for sm in battle['attacker_team'] if sm['alive'])
    def_alive = sum(1 for sm in battle['defender_team'] if sm['alive'])

    if atk_alive == 0 or def_alive == 0:
        battle['status'] = 'finished'
        winner_id = battle['attacker_id'] if def_alive == 0 else battle['defender_id']
        loser_id = battle['defender_id'] if def_alive == 0 else battle['attacker_id']

        await ny_add_snow(winner_id, PVP_REWARD_WIN)
        await ny_add_chests(winner_id, 1)
        await ny_add_snow(loser_id, PVP_REWARD_LOSE)

        winner_text = (
            f"🏆 <b>ПОБЕДА!</b>\n\n"
            f"Твоя команда уничтожила врага!\n\n"
            f"💰 +{PVP_REWARD_WIN} ❄\n"
            f"🎁 +1 шкатулка победителя"
        )
        loser_text = (
            f"💀 <b>ПОРАЖЕНИЕ...</b>\n\n"
            f"Твоя команда разбита.\n\n"
            f"💰 +{PVP_REWARD_LOSE} ❄ утешения"
        )

        try:
            if battle['attacker_id'] != 999999 and battle['attacker_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['attacker_id'],
                    message_id=battle['attacker_msg_id'],
                    text=winner_text if winner_id == battle['attacker_id'] else loser_text,
                    parse_mode="HTML"
                )
        except Exception as e:
            logger.error(f"Ошибка финального сообщения: {e}")

        await state.clear()
        return True
    return False