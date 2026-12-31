import json
import random
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config import PVP_SNOWMEN_CLASSES, PVP_TEAM_SIZE, PVP_FIELD_SIZE
from database.db import pvp_available, pvp_status
import aiosqlite
from config import DATABASE_PATH

logger = logging.getLogger(__name__)
router = Router()

# Хранилище активных боёв (в памяти)
active_battles = {}


class BattleState(StatesGroup):
    waiting_for_action = State()  # Ожидание действия игрока


# === Проверка доступа ===
async def _gate(target) -> bool:
    uid = target.from_user.id
    if not await pvp_available(uid):
        ny_st = await pvp_status()
        msg = f"⚔️ PvP сейчас недоступен. Статус: {ny_st}"
        if isinstance(target, Message):
            await target.answer(msg)
        else:
            await target.message.answer(msg)
        return False
    return True


# === Создание нового боя ===
async def create_battle(attacker_id: int, defender_id: int) -> dict:
    """Создаёт новый бой и возвращает его структуру."""

    # Загружаем команды из БД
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

    # Создаём пустое поле 10x10
    field = [[None for _ in range(PVP_FIELD_SIZE)] for _ in range(PVP_FIELD_SIZE)]

    # Размещаем команду атакующего (слева, строки 0-3)
    attacker_team = []
    for i, row in enumerate(atk_rows):
        snowman = {
            'db_id': row[0],
            'class_key': row[1],
            'hp': row[2],
            'max_hp': row[3],
            'armor': row[4],
            'max_armor': row[5],
            'damage': row[6],
            'speed': row[7],
            'level': row[8],
            'name': row[9],
            'x': 0,  # колонка
            'y': i,  # строка
            'alive': True,
            'has_moved': False,
            'has_attacked': False
        }
        attacker_team.append(snowman)
        field[snowman['y']][snowman['x']] = snowman

    # Размещаем команду защитника (справа, строки 0-3)
    defender_team = []
    for i, row in enumerate(def_rows):
        snowman = {
            'db_id': row[0],
            'class_key': row[1],
            'hp': row[2],
            'max_hp': row[3],
            'armor': row[4],
            'max_armor': row[5],
            'damage': row[6],
            'speed': row[7],
            'level': row[8],
            'name': row[9],
            'x': PVP_FIELD_SIZE - 1,  # колонка
            'y': i,  # строка
            'alive': True,
            'has_moved': False,
            'has_attacked': False
        }
        defender_team.append(snowman)
        field[snowman['y']][snowman['x']] = snowman

    # Создаём структуру боя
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


# === Отображение поля ===
def render_field(battle: dict, viewer_id: int) -> str:
    """Рендерит поле в текстовый вид для Telegram."""
    field = battle['field']
    is_attacker = viewer_id == battle['attacker_id']

    text = f"⚔️ <b>Раунд {battle['round_number']}</b>\n"
    text += f"Ход: {'<b>Твой</b>' if (is_attacker and battle['current_turn'] == 'attacker') or (not is_attacker and battle['current_turn'] == 'defender') else 'Соперника'}\n\n"

    # Рендерим поле построчно
    for y in range(PVP_FIELD_SIZE):
        row_text = ""
        for x in range(PVP_FIELD_SIZE):
            cell = field[y][x]
            if cell is None:
                row_text += "⬜"  # Пустая клетка
            else:
                cfg = PVP_SNOWMEN_CLASSES[cell['class_key']]
                emoji = cfg['emoji']
                # Показываем HP в виде цвета
                hp_percent = cell['hp'] / cell['max_hp']
                if hp_percent > 0.7:
                    bg = "🟩"  # Зелёный
                elif hp_percent > 0.3:
                    bg = "🟨"  # Жёлтый
                else:
                    bg = "🟥"  # Красный

                if is_attacker and cell['x'] == 0:
                    row_text += f"{bg}{emoji}"  # Свой снеговик
                elif not is_attacker and cell['x'] == PVP_FIELD_SIZE - 1:
                    row_text += f"{bg}{emoji}"  # Свой снеговик
                else:
                    row_text += f"⬛{emoji}"  # Враг
        text += row_text + "\n"

    # Легенда
    text += "\n<b>Легенда:</b>\n"
    text += "🟩 >70% HP | 🟨 >30% HP | 🟥 <30% HP\n"

    # Список снеговиков с HP
    text += "\n<b>Твоя команда:</b>\n"
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    for snowman in team:
        if snowman['alive']:
            cfg = PVP_SNOWMEN_CLASSES[snowman['class_key']]
            name_text = f" ({snowman['name']})" if snowman['name'] else ""
            text += f"{cfg['emoji']} {cfg['name']}{name_text}: ❤️ {snowman['hp']}/{snowman['max_hp']} 🛡️ {snowman['armor']}\n"

    return text


# === Команда для тестирования ===
@router.message(Command("testbattle"))
async def cmd_test_battle(message: Message, state: FSMContext):
    """Тестовая команда для создания боя с ботом."""
    if not await _gate(message):
        return

    # Создаём тестовый бой (игрок vs бот)
    battle = await create_battle(message.from_user.id, 999999)  # 999999 = бот

    await state.update_data(match_id=battle['match_id'])
    await state.set_state(BattleState.waiting_for_action)

    # Отправляем поле
    field_text = render_field(battle, message.from_user.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    await message.answer(field_text, reply_markup=builder.as_markup(), parse_mode="HTML")


# === Callback для выбора снеговика ===
@router.callback_query(BattleState.waiting_for_action, F.data == "battle:select")
async def battle_select_snowman(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    match_id = data.get('match_id')

    if match_id not in active_battles:
        await callback.answer("❌ Бой не найден", show_alert=True)
        return

    battle = active_battles[match_id]
    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']

    text = "🎯 <b>Выбери снеговика для действия:</b>\n\n"
    builder = InlineKeyboardBuilder()

    for i, snowman in enumerate(team):
        if snowman['alive']:
            cfg = PVP_SNOWMEN_CLASSES[snowman['class_key']]
            name_text = f" ({snowman['name']})" if snowman['name'] else ""
            status = "✅" if not snowman['has_moved'] and not snowman['has_attacked'] else "⏳"
            text += f"{status} {cfg['emoji']} {cfg['name']}{name_text}\n"
            builder.button(text=f"{cfg['emoji']} {cfg['name']}", callback_data=f"battle:snowman:{i}")

    builder.button(text="⬅️ Назад", callback_data="battle:back")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(BattleState.waiting_for_action, F.data.startswith("battle:snowman:"))
async def battle_snowman_action(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    match_id = data.get('match_id')
    snowman_idx = int(callback.data.split(":")[2])

    battle = active_battles[match_id]
    is_attacker = callback.from_user.id == battle['attacker_id']
    team = battle['attacker_team'] if is_attacker else battle['defender_team']
    snowman = team[snowman_idx]

    cfg = PVP_SNOWMEN_CLASSES[snowman['class_key']]
    name_text = f" ({snowman['name']})" if snowman['name'] else ""

    text = f"{cfg['emoji']} <b>{cfg['name']}{name_text}</b>\n"
    text += f"❤️ {snowman['hp']}/{snowman['max_hp']} | 🛡️ {snowman['armor']}/{snowman['max_armor']} | ⚔️ {snowman['damage']}\n\n"
    text += "<b>Доступные действия:</b>\n"

    builder = InlineKeyboardBuilder()

    if not snowman['has_moved']:
        builder.button(text="🚶 Переместить", callback_data=f"battle:move:{snowman_idx}")
    if not snowman['has_attacked'] and snowman['damage'] > 0:
        builder.button(text="⚔️ Атаковать", callback_data=f"battle:attack:{snowman_idx}")

    builder.button(text="⬅️ Назад", callback_data="battle:select")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(BattleState.waiting_for_action, F.data == "battle:back")
async def battle_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    match_id = data.get('match_id')
    battle = active_battles[match_id]

    field_text = render_field(battle, callback.from_user.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    await callback.message.edit_text(field_text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(BattleState.waiting_for_action, F.data == "battle:end_turn")
async def battle_end_turn(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    match_id = data.get('match_id')
    battle = active_battles[match_id]

    # Переключаем ход
    if battle['current_turn'] == 'attacker':
        battle['current_turn'] = 'defender'
        # Сбрасываем флаги действий для защитника
        for snowman in battle['defender_team']:
            snowman['has_moved'] = False
            snowman['has_attacked'] = False
    else:
        battle['current_turn'] = 'attacker'
        battle['round_number'] += 1
        # Сбрасываем флаги действий для атакующего
        for snowman in battle['attacker_team']:
            snowman['has_moved'] = False
            snowman['has_attacked'] = False

    # Отправляем обновлённое поле обоим игрокам
    field_text = render_field(battle, callback.from_user.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Выбрать снеговика", callback_data="battle:select")
    builder.button(text="⏭️ Завершить ход", callback_data="battle:end_turn")
    builder.adjust(2)

    await callback.message.edit_text(field_text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer("✅ Ход завершён")

    # TODO: Если ход перешёл к боту - автоматический ход бота