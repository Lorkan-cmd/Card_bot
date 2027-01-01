import json
import random
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton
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
            'x': 0, 'y': i * 2,
            'alive': True,
            'has_moved': False, 'has_attacked': False,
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
            'has_moved': False, 'has_attacked': False,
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
        'status': 'active',
        'log': [],
        'attacker_msg_id': None,
        'defender_msg_id': None,
    }
    active_battles[battle['match_id']] = battle
    return battle


# === Расстояние между клетками ===
def manhattan_distance(x1, y1, x2, y2):
    return abs(x1 - x2) + abs(y1 - y2)


# === Получить доступные клетки для перемещения ===
def get_reachable_cells(battle: dict, sm: dict) -> set:
    reachable = set()
    speed = sm['speed']

    directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
    for dx, dy in directions:
        for step in range(1, speed + 1):
            nx, ny = sm['x'] + dx * step, sm['y'] + dy * step
            if not (0 <= nx < PVP_FIELD_SIZE and 0 <= ny < PVP_FIELD_SIZE):
                break
            if battle['field'][ny][nx] is not None:
                break
            reachable.add((nx, ny))

    return reachable


# === Получить цели в радиусе атаки ===
def get_attack_targets(battle: dict, sm: dict, is_attacker: bool) -> list:
    targets = []
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    for i, enemy in enumerate(enemy_team):
        if not enemy['alive']:
            continue
        dist = manhattan_distance(sm['x'], sm['y'], enemy['x'], enemy['y'])
        if dist <= sm['attack_range']:
            targets.append((i, enemy))

    return targets


# === Построение поля из кнопок ===
def build_field_keyboard(battle: dict, viewer_id: int, selected_idx: int) -> InlineKeyboardBuilder:
    is_attacker = viewer_id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    # Подсветка доступных клеток
    reachable = set()
    attack_targets = set()

    if selected_idx != -1:
        sm = my_team[selected_idx]
        if not sm['has_moved'] and sm['stunned'] == 0:
            reachable = get_reachable_cells(battle, sm)
        if not sm['has_attacked'] and sm['damage'] > 0 and sm['stunned'] == 0:
            for i, enemy in get_attack_targets(battle, sm, is_attacker):
                attack_targets.add((enemy['x'], enemy['y']))

    builder = InlineKeyboardBuilder()

    # Создаём сетку 10x10
    for y in range(PVP_FIELD_SIZE):
        row_buttons = []
        for x in range(PVP_FIELD_SIZE):
            cell = battle['field'][y][x]

            if cell is None:
                # Пустая клетка
                if (x, y) in reachable:
                    text = "🟩"  # Доступно для перемещения
                else:
                    text = "⬜"  # Пусто
            else:
                # Клетка с снеговиком
                role = ROLE_EMOJI.get(cell['class_key'], '?')
                is_selected = (selected_idx != -1 and
                               my_team[selected_idx]['x'] == x and
                               my_team[selected_idx]['y'] == y)
                is_mine = cell in my_team

                if is_selected:
                    text = f"🔹{role}"  # Выбранный
                elif is_mine:
                    text = f"🟦{role}"  # Свой
                else:
                    if (x, y) in attack_targets:
                        text = f"🎯{role}"  # Цель для атаки
                    else:
                        text = f"🟥⛄{role}"  # Враг

            row_buttons.append(
                InlineKeyboardButton(text=text, callback_data=f"battle:cell:{x}:{y}")
            )

        builder.row(*row_buttons)

    return builder


# === Отрисовка текста под полем ===
def render_info(battle: dict, viewer_id: int, selected_idx: int) -> str:
    is_attacker = viewer_id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    is_my_turn = (is_attacker and battle['current_turn'] == 'attacker') or \
                 (not is_attacker and battle['current_turn'] == 'defender')

    text = f"⚔️ <b>Раунд {battle['round_number']}</b> | Ход: "
    text += "<b>ТВОЙ</b>\n\n" if is_my_turn else "СОПЕРНИКА\n\n"

    # Легенда
    text += "🔹 Выбран | 🟦 Свой | 🟥⛄ Враг | 🟩 Ход | 🎯 Цель\n\n"

    # Моя команда
    text += "<b>Твоя команда:</b>\n"
    for i, sm in enumerate(my_team):
        if sm['alive']:
            role = ROLE_EMOJI.get(sm['class_key'], '?')
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            if sm['stunned'] > 0:
                status = "💫"
            highlight = " 👈" if i == selected_idx else ""
            text += f"{status} {role}{name_text}: ❤️{sm['hp']}/{sm['max_hp']} 🛡️{sm['armor']} ⚡{sm['speed']}{highlight}\n"

    # Вражеская команда
    text += "\n<b>Вражеская команда:</b>\n"
    for sm in enemy_team:
        if sm['alive']:
            role = ROLE_EMOJI.get(sm['class_key'], '?')
            name_text = f" ({sm['name']})" if sm['name'] else ""
            text += f"⛄{role}{name_text}\n"

    if battle['log']:
        text += f"\n📜 <i>{battle['log'][-1]}</i>"

    return text


# === Обновление UI ===
async def update_battle_ui(battle: dict, bot: Bot, selected_idx: int = -1):
    # Атакующий
    if battle['attacker_id'] != 999999:
        text_atk = render_info(battle, battle['attacker_id'], selected_idx)
        kb_atk = build_field_keyboard(battle, battle['attacker_id'], selected_idx)

        # Добавляем кнопки управления под полем
        kb_atk.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
        kb_atk.button(text="🤝 Ничья", callback_data="battle:draw_offer")
        kb_atk.button(text="🏳️ Сдаться", callback_data="battle:surrender")
        kb_atk.adjust(3)

        try:
            if battle['attacker_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['attacker_id'],
                    message_id=battle['attacker_msg_id'],
                    text=text_atk,
                    reply_markup=kb_atk.as_markup(),
                    parse_mode="HTML"
                )
            else:
                msg = await bot.send_message(
                    battle['attacker_id'], text_atk,
                    reply_markup=kb_atk.as_markup(), parse_mode="HTML"
                )
                battle['attacker_msg_id'] = msg.message_id
        except Exception as e:
            logger.error(f"Ошибка обновления UI атакующего: {e}")

    # Защитник
    if battle['defender_id'] != 999999:
        text_def = render_info(battle, battle['defender_id'], selected_idx)
        kb_def = build_field_keyboard(battle, battle['defender_id'], selected_idx)

        kb_def.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
        kb_def.button(text="🤝 Ничья", callback_data="battle:draw_offer")
        kb_def.button(text="🏳️ Сдаться", callback_data="battle:surrender")
        kb_def.adjust(3)

        try:
            if battle['defender_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['defender_id'],
                    message_id=battle['defender_msg_id'],
                    text=text_def,
                    reply_markup=kb_def.as_markup(),
                    parse_mode="HTML"
                )
            else:
                msg = await bot.send_message(
                    battle['defender_id'], text_def,
                    reply_markup=kb_def.as_markup(), parse_mode="HTML"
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
    await state.update_data(match_id=battle['match_id'], selected_sm_idx=-1)
    await state.set_state(BattleState.in_battle)

    text = render_info(battle, message.from_user.id, -1)
    kb = build_field_keyboard(battle, message.from_user.id, -1)
    kb.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    kb.button(text="🤝 Ничья", callback_data="battle:draw_offer")
    kb.button(text="🏳️ Сдаться", callback_data="battle:surrender")
    kb.adjust(3)

    msg = await message.answer(text, reply_markup=kb.as_markup(), parse_mode="HTML")
    battle['attacker_msg_id'] = msg.message_id


# === Нажатие на клетку поля ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:cell:"))
async def battle_cell_click(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    parts = callback.data.split(":")
    x, y = int(parts[2]), int(parts[3])

    is_attacker = callback.from_user.id == battle['attacker_id']
    my_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    enemy_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    selected_idx = int(data.get('selected_sm_idx', -1))
    cell = battle['field'][y][x]

    # Если клетка со своим снеговиком — выбираем его
    if cell and cell in my_team:
        idx = my_team.index(cell)
        if not cell['alive']:
            await callback.answer("❌ Этот снеговик повержен", show_alert=True)
            return
        await state.update_data(selected_sm_idx=idx)
        await update_battle_ui(battle, callback.bot, selected_idx=idx)
        await callback.answer()
        return

    # Если снеговик выбран
    if selected_idx != -1:
        sm = my_team[selected_idx]

        # Если клетка пустая и в радиусе перемещения
        if cell is None and not sm['has_moved'] and sm['stunned'] == 0:
            reachable = get_reachable_cells(battle, sm)
            if (x, y) in reachable:
                # Перемещаем
                battle['field'][sm['y']][sm['x']] = None
                sm['x'] = x
                sm['y'] = y
                battle['field'][y][x] = sm
                sm['has_moved'] = True

                role = ROLE_EMOJI.get(sm['class_key'], '?')
                battle['log'].append(f"🚶 {role} переместился")

                await state.update_data(selected_sm_idx=-1)
                await update_battle_ui(battle, callback.bot, selected_idx=-1)
                await callback.answer("✅ Перемещено")
                return
            else:
                await callback.answer("❌ Слишком далеко для перемещения", show_alert=True)
                return

        # Если клетка с врагом и в радиусе атаки
        if cell and cell in enemy_team and cell['alive']:
            if not sm['has_attacked'] and sm['damage'] > 0 and sm['stunned'] == 0:
                dist = manhattan_distance(sm['x'], sm['y'], cell['x'], cell['y'])
                if dist <= sm['attack_range']:
                    # Атакуем
                    target = cell
                    dmg = sm['damage']
                    armor_absorb = target['armor']
                    actual_dmg = max(0, dmg - armor_absorb)

                    target['armor'] = max(0, target['armor'] - armor_absorb)
                    target['hp'] -= actual_dmg

                    atk_role = ROLE_EMOJI.get(sm['class_key'], '?')
                    tgt_role = ROLE_EMOJI.get(target['class_key'], '?')
                    battle['log'].append(f"⚔️ {atk_role} → ⛄{tgt_role}: {actual_dmg} урона!")

                    if target['hp'] <= 0:
                        target['hp'] = 0
                        target['alive'] = False
                        battle['field'][target['y']][target['x']] = None
                        battle['log'].append(f"💀 ⛄{tgt_role} повержен!")

                    sm['has_attacked'] = True

                    if await check_victory(battle, callback.bot, state):
                        return

                    await state.update_data(selected_sm_idx=-1)
                    await update_battle_ui(battle, callback.bot, selected_idx=-1)
                    await callback.answer(f"⚔️ Нанесено {actual_dmg} урона!")
                    return
                else:
                    await callback.answer(f"❌ Цель слишком далеко (нужно ≤{sm['attack_range']})", show_alert=True)
                    return
            else:
                if sm['has_attacked']:
                    await callback.answer("❌ Этот снеговик уже атаковал", show_alert=True)
                elif sm['damage'] == 0:
                    await callback.answer("❌ Этот снеговик не может атаковать", show_alert=True)
                elif sm['stunned'] > 0:
                    await callback.answer("❌ Снеговик оглушён", show_alert=True)
                return

    # Если ничего не подошло
    await callback.answer("⬜ Пустая клетка")


# === Завершить ход ===
@router.callback_query(BattleState.in_battle, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    if battle['current_turn'] == 'attacker':
        for sm in battle['attacker_team']:
            if sm['stunned'] > 0:
                sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
        battle['current_turn'] = 'defender'
        battle['log'].append("🔄 Ход переходит к Защитнику")
    else:
        for sm in battle['defender_team']:
            if sm['stunned'] > 0:
                sm['stunned'] -= 1
            sm['has_moved'] = False
            sm['has_attacked'] = False
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        battle['log'].append(f"🔄 Раунд {battle['round_number']}, ход Атакующего")

    await state.update_data(selected_sm_idx=-1)
    await update_battle_ui(battle, callback.bot, selected_idx=-1)
    await callback.answer("✅ Ход завершён")


# === Сдаться ===
@router.callback_query(BattleState.in_battle, F.data == "battle:surrender")
async def battle_surrender(callback: CallbackQuery, state: FSMContext):
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, сдаться", callback_data="battle:surrender_confirm")
    builder.button(text="❌ Нет", callback_data="battle:cancel_surrender")
    builder.adjust(2)

    await callback.message.edit_text(
        "🏳️ <b>Ты точно хочешь сдаться?</b>",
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
    await ny_add_snow(winner_id, PVP_REWARD_WIN)
    await ny_add_chests(winner_id, 1)

    surrender_text = "🏳️ <b>ТЫ СДАЛСЯ</b>\n\nПротивник побеждает."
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


@router.callback_query(BattleState.in_battle, F.data == "battle:cancel_surrender")
async def battle_cancel_surrender(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    await update_battle_ui(battle, callback.bot, selected_idx=-1)
    await callback.answer("❌ Сдача отменена")


# === Предложить ничью ===
@router.callback_query(BattleState.in_battle, F.data == "battle:draw_offer")
async def battle_draw_offer(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(int(data.get('match_id', 0)))
    if not battle:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    battle['status'] = 'draw_offer'
    opponent_id = battle['defender_id'] if callback.from_user.id == battle['attacker_id'] else battle['attacker_id']

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять", callback_data="battle:draw_accept")
    builder.button(text="❌ Отклонить", callback_data="battle:draw_decline")
    builder.adjust(2)

    try:
        if opponent_id != 999999:
            await callback.bot.send_message(
                opponent_id,
                "🤝 <b>Противник предлагает ничью!</b>\n\nОба получат по 15 ❄.",
                reply_markup=builder.as_markup(), parse_mode="HTML"
            )
    except Exception:
        pass

    await callback.message.edit_text("🤝 <b>Ты предложил ничью</b>\n\nОжидание ответа...")
    await callback.answer()


@router.callback_query(F.data == "battle:draw_accept")
async def battle_draw_accept(callback: CallbackQuery, state: FSMContext):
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
    await ny_add_snow(battle['attacker_id'], 15)
    await ny_add_snow(battle['defender_id'], 15)

    draw_text = "🤝 <b>НИЧЬЯ!</b>\n\nОба получили по 15 ❄."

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
    battle['log'].append("❌ Ничья отклонена")

    opponent_id = battle['attacker_id'] if callback.from_user.id == battle['defender_id'] else battle['defender_id']

    try:
        if opponent_id != 999999:
            await callback.bot.send_message(opponent_id, "❌ Противник отклонил ничью")
    except Exception:
        pass

    await callback.message.edit_text("❌ Ты отклонил ничью")
    await update_battle_ui(battle, callback.bot, selected_idx=-1)
    await callback.answer()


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

        winner_text = f"🏆 <b>ПОБЕДА!</b>\n\n💰 +{PVP_REWARD_WIN} ❄\n🎁 +1 шкатулка"
        loser_text = f"💀 <b>ПОРАЖЕНИЕ...</b>\n\n💰 +{PVP_REWARD_LOSE} ❄"

        try:
            if battle['attacker_id'] != 999999 and battle['attacker_msg_id']:
                await bot.edit_message_text(
                    chat_id=battle['attacker_id'],
                    message_id=battle['attacker_msg_id'],
                    text=winner_text if winner_id == battle['attacker_id'] else loser_text,
                    parse_mode="HTML"
                )
        except Exception:
            pass

        await state.clear()
        return True
    return False