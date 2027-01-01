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
    PVP_REWARD_WIN, PVP_REWARD_LOSE, PVP_REWARD_PER_KILL, PVP_REWARD_PER_SURVIVE
)
from database.db import (
    pvp_available, pvp_status, get_user_by_identifier,
    ny_add_snow, ny_add_chests
)
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()

# Хранилище активных боёв (в памяти)
active_battles = {}


class BattleState(StatesGroup):
    in_battle = State()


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


# === Отрисовка поля ===
def render_field(battle: dict, viewer_id: int) -> str:
    field = battle['field']
    is_attacker = viewer_id == battle['attacker_id']

    text = f"⚔️ <b>Раунд {battle['round_number']}</b> | Ход: "
    text += "<b>Твой</b>\n" if (is_attacker and battle['current_turn'] == 'attacker') or (
                not is_attacker and battle['current_turn'] == 'defender') else "Соперника\n\n"

    for y in range(PVP_FIELD_SIZE):
        row_text = ""
        for x in range(PVP_FIELD_SIZE):
            cell = field[y][x]
            if cell is None:
                row_text += "⬜"
            else:
                cfg = PVP_SNOWMEN_CLASSES[cell['class_key']]
                hp_pct = cell['hp'] / cell['max_hp']
                bg = "🟩" if hp_pct > 0.7 else ("🟨" if hp_pct > 0.3 else "🟥")

                # Свои снеговики слева (для атакующего) или справа (для защитника)
                is_mine = (is_attacker and cell['x'] == 0) or (not is_attacker and cell['x'] == PVP_FIELD_SIZE - 1)
                row_text += f"{bg}{cfg['emoji']}" if is_mine else f"⬛{cfg['emoji']}"
        text += row_text + "\n"

    text += "\n<b>Твоя команда:</b>\n"
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    for sm in team:
        if sm['alive']:
            cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            text += f"{status} {cfg['emoji']} {cfg['name']}{name_text}: ❤️ {sm['hp']}/{sm['max_hp']} 🛡️ {sm['armor']}\n"
    return text


# === Запуск боя (для теста или вызова) ===
@router.message(Command("testbattle"))
async def cmd_test_battle(message: Message, state: FSMContext):
    if not await pvp_available(message.from_user.id):
        await message.answer("⚔️ PvP сейчас недоступен.")
        return

    # Для теста: игрок vs "бот" (ID 999999 с пустой командой, просто чтобы проверить механику)
    # В будущем здесь будет реальный вызов по @username
    battle = await create_battle(message.from_user.id, 999999)

    await state.update_data(match_id=battle['match_id'])
    await state.set_state(BattleState.in_battle)

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    await message.answer(render_field(battle, message.from_user.id), reply_markup=builder.as_markup(),
                         parse_mode="HTML")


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
        if sm['alive']:
            cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
            name_text = f" ({sm['name']})" if sm['name'] else ""
            status = "✅" if not sm['has_moved'] and not sm['has_attacked'] else "⏳"
            text += f"{status} {cfg['emoji']} {cfg['name']}{name_text}\n"
            builder.button(text=f"{cfg['emoji']} {cfg['name']}", callback_data=f"battle:sm_action:{i}")

    builder.button(text="⬅️ К полю", callback_data="battle:back")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Действия со снеговиком ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:sm_action:"))
async def battle_sm_action(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm_idx = int(callback.data.split(":")[2])
    sm = team[sm_idx]

    if not sm['alive']:
        await callback.answer("❌ Этот снеговик повержен", show_alert=True)
        return
    if sm['has_moved'] and sm['has_attacked']:
        await callback.answer("❌ Этот снеговик уже действовал в этот ход", show_alert=True)
        return

    cfg = PVP_SNOWMEN_CLASSES[sm['class_key']]
    name_text = f" ({sm['name']})" if sm['name'] else ""
    text = f"{cfg['emoji']} <b>{cfg['name']}{name_text}</b>\n"
    text += f"❤️ {sm['hp']}/{sm['max_hp']} | 🛡️ {sm['armor']} | ⚔️ {sm['damage']}\n\n<b>Действия:</b>\n"

    builder = InlineKeyboardBuilder()
    if not sm['has_moved']:
        builder.button(text="⬆️ Вверх", callback_data=f"battle:move:{sm_idx}:0:-1")
        builder.button(text="⬇️ Вниз", callback_data=f"battle:move:{sm_idx}:0:1")
        builder.button(text="⬅️ Влево", callback_data=f"battle:move:{sm_idx}:-1:0")
        builder.button(text="➡️ Вправо", callback_data=f"battle:move:{sm_idx}:1:0")

    if not sm['has_attacked'] and sm['damage'] > 0:
        builder.button(text="⚔️ Атаковать врага", callback_data=f"battle:attack_select:{sm_idx}")

    builder.button(text="⬅️ Назад", callback_data="battle:select")
    builder.adjust(2)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Перемещение ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:move:"))
async def battle_move(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    parts = callback.data.split(":")
    sm_idx = int(parts[2])
    dx = int(parts[3])
    dy = int(parts[4])

    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    sm = team[sm_idx]

    new_x = sm['x'] + dx
    new_y = sm['y'] + dy

    # Проверка границ
    if not (0 <= new_x < PVP_FIELD_SIZE and 0 <= new_y < PVP_FIELD_SIZE):
        await callback.answer("❌ Нельзя выйти за границы поля!", show_alert=True)
        return

    # Проверка занятости
    if battle['field'][new_y][new_x] is not None:
        await callback.answer("❌ Эта клетка занята!", show_alert=True)
        return

    # Выполнение перемещения
    battle['field'][sm['y']][sm['x']] = None
    sm['x'] = new_x
    sm['y'] = new_y
    battle['field'][new_y][new_x] = sm
    sm['has_moved'] = True

    battle['log'].append(f"🚶 {PVP_SNOWMEN_CLASSES[sm['class_key']]['emoji']} переместился")
    await notify_both_players(battle, state)
    await callback.answer("✅ Перемещение выполнено")


# === Выбор цели для атаки ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:attack_select:"))
async def battle_attack_select(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    sm_idx = int(callback.data.split(":")[2])
    is_attacker = callback.from_user.id == battle['attacker_id']

    # Цели - это противоположная команда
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
        text += f"{cfg['emoji']} {cfg['name']}{name_text} (❤️ {t['hp']})\n"
        builder.button(text=f"Атаковать {cfg['emoji']}", callback_data=f"battle:attack_exec:{sm_idx}:{i}")

    builder.button(text="⬅️ Отмена", callback_data=f"battle:sm_action:{sm_idx}")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


# === Выполнение атаки ===
@router.callback_query(BattleState.in_battle, F.data.startswith("battle:attack_exec:"))
async def battle_attack_exec(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    parts = callback.data.split(":")
    atk_idx = int(parts[2])
    target_idx = int(parts[3])

    is_attacker = callback.from_user.id == battle['attacker_id']
    atk_team = battle['attacker_team'] if is_attacker else battle['defender_team']
    def_team = battle['defender_team'] if is_attacker else battle['attacker_team']

    atk = atk_team[atk_idx]
    target = def_team[target_idx]

    dmg = atk['damage']
    armor_absorb = target['armor']
    actual_dmg = max(0, dmg - armor_absorb)

    target['armor'] = max(0, target['armor'] - armor_absorb)
    target['hp'] -= actual_dmg

    atk_cfg = PVP_SNOWMEN_CLASSES[atk['class_key']]
    tgt_cfg = PVP_SNOWMEN_CLASSES[target['class_key']]
    battle['log'].append(f"⚔️ {atk_cfg['emoji']} атакует {tgt_cfg['emoji']}: {actual_dmg} урона!")

    if target['hp'] <= 0:
        target['hp'] = 0
        target['alive'] = False
        battle['field'][target['y']][target['x']] = None
        battle['log'].append(f"💀 {tgt_cfg['emoji']} повержен!")

    atk['has_attacked'] = True

    # Проверка победы
    if await check_victory(battle, state):
        return

    await notify_both_players(battle, state)
    await callback.answer(f"⚔️ Нанесено {actual_dmg} урона!")


# === Завершение хода ===
@router.callback_query(BattleState.in_battle, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    if battle['current_turn'] == 'attacker':
        battle['current_turn'] = 'defender'
        for sm in battle['defender_team']:
            sm['has_moved'] = False
            sm['has_attacked'] = False
    else:
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        for sm in battle['attacker_team']:
            sm['has_moved'] = False
            sm['has_attacked'] = False

    battle['log'].append(f"🔄 Ход переходит к {'Атакующему' if battle['current_turn'] == 'attacker' else 'Защитнику'}")
    await notify_both_players(battle, state)
    await callback.answer("✅ Ход завершён")


# === Вспомогательные функции ===
async def check_victory(battle: dict, state: FSMContext) -> bool:
    atk_alive = sum(1 for sm in battle['attacker_team'] if sm['alive'])
    def_alive = sum(1 for sm in battle['defender_team'] if sm['alive'])

    if atk_alive == 0 or def_alive == 0:
        battle['status'] = 'finished'
        winner_id = battle['attacker_id'] if def_alive == 0 else battle['defender_id']
        loser_id = battle['defender_id'] if def_alive == 0 else battle['attacker_id']

        # Начисление наград (упрощенно)
        await ny_add_snow(winner_id, PVP_REWARD_WIN)
        await ny_add_chests(winner_id, 1)
        await ny_add_snow(loser_id, PVP_REWARD_LOSE)

        winner_text = "🏆 <b>ПОБЕДА!</b>\nТвоя команда уничтожила врага!\n+50 ❄ и 🎁 Шкатулка"
        loser_text = "💀 <b>ПОРАЖЕНИЕ...</b>\nТвоя команда разбита.\n+10 ❄ утешения"

        # Отправляем сообщения обоим (если это не тестовый бот 999999)
        if battle['attacker_id'] != 999999:
            await state.bot.send_message(battle['attacker_id'],
                                         winner_text if winner_id == battle['attacker_id'] else loser_text,
                                         parse_mode="HTML")
        if battle['defender_id'] != 999999:
            await state.bot.send_message(battle['defender_id'],
                                         winner_text if winner_id == battle['defender_id'] else loser_text,
                                         parse_mode="HTML")

        # Очистка FSM
        await state.clear()
        # Удаление из активных (опционально, можно оставить для истории на сессию)
        return True
    return False


async def notify_both_players(battle: dict, state: FSMContext):
    atk_text = render_field(battle, battle['attacker_id'])
    def_text = render_field(battle, battle['defender_id'])

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    try:
        if battle['attacker_id'] != 999999:
            await state.bot.edit_message_text(chat_id=battle['attacker_id'], message_id=state.bot.message_id,
                                              text=atk_text, reply_markup=builder.as_markup(), parse_mode="HTML")
            # Примечание: edit_message_text по message_id требует сохранения ID сообщения.
            # Для простоты MVP мы просто отправляем новое сообщение, если edit не сработает,
            # но лучше использовать FSM для хранения message_id. В данной реализации бот просто шлет обновленное поле.
            await state.bot.send_message(battle['attacker_id'], atk_text, reply_markup=builder.as_markup(),
                                         parse_mode="HTML")
    except:
        pass  # Игнорируем ошибки отправки боту-заглушке

    try:
        if battle['defender_id'] != 999999:
            await state.bot.send_message(battle['defender_id'], def_text, reply_markup=builder.as_markup(),
                                         parse_mode="HTML")
    except:
        pass


@router.callback_query(BattleState.in_battle, F.data == "battle:back")
async def battle_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    battle = active_battles.get(data.get('match_id'))
    if not battle: return

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    await callback.message.edit_text(render_field(battle, callback.from_user.id), reply_markup=builder.as_markup(),
                                     parse_mode="HTML")
    await callback.answer()