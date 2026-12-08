import json
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import (
    get_active_tournament, get_all_tournaments, create_tournament,
    get_tournament_leaderboard, get_user_tournament_score,
    finalize_tournament, delete_tournament,
    get_finished_tournaments_to_finalize, add_tournament_score
)

router = Router()

TOURNAMENT_POINTS = {
    'collect': {'name': '🎴 Получить карточку', 'points': 1},
    'open_set': {'name': '🎁 Открыть набор', 'points': 3},
    'pawn_sell': {'name': '🏦 Продать в ломбард', 'points': 1},
    'buy_shop': {'name': '🛒 Купить в магазине', 'points': 2},
    'auction_bid': {'name': '🏆 Ставка на аукционе', 'points': 5},
}


class TournamentCreateState(StatesGroup):
    name = State()
    duration_hours = State()
    prize_1 = State()
    prize_2 = State()
    prize_3 = State()


@router.message(Command("tournament"))
@router.message(F.text.lower().in_(["турнир", "🏆 турнир"]))
async def cmd_tournament(message: Message):
    await show_tournament(message, message.from_user.id)


async def show_tournament(target, uid: int):
    tournament = await get_active_tournament()

    if not tournament:
        text = "🏆 <b>Турнир</b>\n\nСейчас нет активных турниров.\nСледи за анонсами!"
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ В меню", callback_data="market:menu")
        builder.adjust(1)
    else:
        tid, name, starts, ends, status, p1, p2, p3, points_config = tournament
        user_score = await get_user_tournament_score(tid, uid)
        leaderboard = await get_tournament_leaderboard(tid, 10)

        text = f"🏆 <b>Турнир: {name}</b>\n\n"
        text += f"⏰ До конца: {ends[:16]}\n\n"
        text += f"🏅 <b>Призы:</b>\n"
        text += f"   🥇 1 место: {p1} 🪙\n"
        text += f"   🥈 2 место: {p2} 🪙\n"
        text += f"   🥉 3 место: {p3} 🪙\n\n"
        text += f"📊 <b>Твой счёт: {user_score}</b>\n\n"
        text += f"🏆 <b>Таблица лидеров:</b>\n"

        for i, (uid_l, score, username, fname) in enumerate(leaderboard, 1):
            medals = ['🥇', '🥈', '🥉']
            medal = medals[i - 1] if i <= 3 else f'{i}.'
            uname = f"@{username}" if username else (fname or f"#{uid_l}")
            text += f"{medal} {uname}: <b>{score}</b>\n"

        text += "\n📋 <b>Очки за действия:</b>\n"
        for key, info in TOURNAMENT_POINTS.items():
            text += f"   {info['name']}: +{info['points']}\n"

        builder = InlineKeyboardBuilder()
        builder.button(text="🔄 Обновить", callback_data="tournament:refresh")
        builder.button(text="⬅️ В меню", callback_data="market:menu")
        builder.adjust(1)

    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "tournament:refresh")
async def cb_tournament_refresh(callback: CallbackQuery):
    await show_tournament(callback, callback.from_user.id)
    await callback.answer()


# === Админ ===

@router.callback_query(F.data == "admin:tournament")
async def cb_admin_tournament(callback: CallbackQuery):
    tournaments = await get_all_tournaments()
    text = "🏆 <b>Турниры</b>\n\n"
    builder = InlineKeyboardBuilder()

    if not tournaments:
        text += "— турниров нет —\n"
    else:
        for tid, name, starts, ends, status, p1, p2, p3 in tournaments:
            status_icon = {'active': '🟢', 'finished': '✅', 'cancelled': '⚫'}.get(status, '⚪')
            text += f"{status_icon} <b>{name}</b>\n"
            text += f"   🥇{p1} 🥈{p2} 🥉{p3}\n"
            text += f"   {starts[:10]} → {ends[:10]}\n\n"
            builder.button(text=f"🗑️ {name[:20]}", callback_data=f"admin:tournament_delete:{tid}")

    builder.button(text="➕ Создать турнир", callback_data="admin:tournament_create")
    builder.button(text="⬅️ Назад", callback_data="admin:events")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin:tournament_create")
async def cb_tournament_create(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TournamentCreateState.name)
    await callback.message.answer("🏆 Введи название турнира:")
    await callback.answer()


@router.message(TournamentCreateState.name, F.text)
async def process_tournament_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(TournamentCreateState.duration_hours)
    await message.answer("⏰ Введи длительность в часах (например, 168 = 7 дней):")


@router.message(TournamentCreateState.duration_hours, F.text.isdigit())
async def process_tournament_duration(message: Message, state: FSMContext):
    hours = int(message.text.strip())
    if hours < 1:
        await message.answer("❌ Минимум 1 час:")
        return
    await state.update_data(duration_hours=hours)
    await state.set_state(TournamentCreateState.prize_1)
    await message.answer("🥇 Введи приз за 1 место (в токенах):")


@router.message(TournamentCreateState.prize_1, F.text.isdigit())
async def process_tournament_prize1(message: Message, state: FSMContext):
    await state.update_data(prize_1=int(message.text.strip()))
    await state.set_state(TournamentCreateState.prize_2)
    await message.answer("🥈 Введи приз за 2 место:")


@router.message(TournamentCreateState.prize_2, F.text.isdigit())
async def process_tournament_prize2(message: Message, state: FSMContext):
    await state.update_data(prize_2=int(message.text.strip()))
    await state.set_state(TournamentCreateState.prize_3)
    await message.answer("🥉 Введи приз за 3 место:")


@router.message(TournamentCreateState.prize_3, F.text.isdigit())
async def process_tournament_prize3(message: Message, state: FSMContext):
    prize_3 = int(message.text.strip())
    data = await state.get_data()
    await state.clear()

    starts_at = datetime.now().isoformat()
    ends_at = (datetime.now() + timedelta(hours=data['duration_hours'])).isoformat()
    points_config = json.dumps(TOURNAMENT_POINTS)

    tid = await create_tournament(
        data['name'], starts_at, ends_at,
        data['prize_1'], data['prize_2'], prize_3,
        points_config
    )

    await message.answer(
        f"✅ <b>Турнир создан!</b>\n\n"
        f"🏆 Название: {data['name']}\n"
        f"⏰ Длительность: {data['duration_hours']} ч\n"
        f"🥇 1 место: {data['prize_1']} 🪙\n"
        f"🥈 2 место: {data['prize_2']} 🪙\n"
        f"🥉 3 место: {prize_3} 🪙\n"
        f"📅 Завершится: {ends_at[:16]}",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:tournament_delete:"))
async def cb_tournament_delete(callback: CallbackQuery):
    tid = int(callback.data.split(":")[2])
    await delete_tournament(tid)
    await callback.answer("✅ Турнир удалён")
    await cb_admin_tournament(callback)


# === Функция для начисления очков (вызывается из других хендлеров) ===

async def award_tournament_points(user_id: int, action: str):
    """Начислить очки турнира за действие"""
    tournament = await get_active_tournament()
    if not tournament:
        return
    tid = tournament[0]
    points = TOURNAMENT_POINTS.get(action, {}).get('points', 0)
    if points > 0:
        await add_tournament_score(tid, user_id, points)