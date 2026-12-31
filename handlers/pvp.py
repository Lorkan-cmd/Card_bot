import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config import PVP_SNOWMEN_CLASSES, PVP_SNOWMAN_PRICES, PVP_TEAM_SIZE, PVP_REWARD_WIN, PVP_REWARD_LOSE
from database.db import get_user_by_identifier, ny_get_snow, ny_spend_snow, ny_add_snow, pvp_available, pvp_status
import aiosqlite
from config import DATABASE_PATH

print("🔥 [PVP] МОДУЛЬ НАЧАЛ ЗАГРУЗКУ")

logger = logging.getLogger(__name__)
router = Router()


class PvpChallenge(StatesGroup):
    target = State()


print("🔥 [PVP] МОДУЛЬ УСПЕШНО ЗАГРУЖЕН. РОУТЕР СОЗДАН.")


async def _gate(target) -> bool:
    uid = target.from_user.id
    if not await pvp_available(uid):
        ny_st = await pvp_status()
        msg = f"⚔️ PvP недоступен. Статус НГ: {ny_st}. Включи НГ и PvP в админке."
        if isinstance(target, Message):
            await target.answer(msg)
        else:
            await target.message.answer(msg)
        print(f"🚫 [PVP] _gate ЗАБЛОКИРОВАЛ ДОСТУП для {uid}")
        return False
    print(f"✅ [PVP] _gate ПРОПУСТИЛ {uid}")
    return True


@router.message(Command("pvp"))
@router.message(F.text == "⚔️ Снежная битва")
async def cmd_pvp(message: Message):
    print(f"🔥 [PVP] ВЫЗВАН cmd_pvp для {message.from_user.id}")
    if not await _gate(message):
        return
    await show_pvp_menu(message, message.from_user.id)


async def show_pvp_menu(target, uid: int):
    snow = await ny_get_snow(uid)
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Магазин снеговиков", callback_data="pvp:shop")
    builder.button(text="📊 Статистика", callback_data="pvp:stats")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)

    text = f"⚔️ <b>Снежная битва</b>\n❄️ Снежинки: <b>{snow}</b>"
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "pvp:shop")
async def pvp_shop(callback: CallbackQuery):
    print(f"🔥🔥🔥 [PVP] НАЖАТА КНОПКА 'МАГАЗИН' (CALLBACK) ПОЛЬЗОВАТЕЛЕМ {callback.from_user.id}")
    if not await _gate(callback):
        return

    snow = await ny_get_snow(callback.from_user.id)
    text = f"🛒 <b>Магазин</b>\n❄️ Баланс: <b>{snow}</b>\n\n"
    builder = InlineKeyboardBuilder()

    for key, cfg in PVP_SNOWMEN_CLASSES.items():
        price = PVP_SNOWMAN_PRICES[key]
        text += f"{cfg['emoji']} {cfg['name']} — {price} ❄\n"
        builder.button(text=f"Купить {cfg['name']}", callback_data=f"pvp:buy:{key}")

    builder.button(text="⬅️ Назад", callback_data="pvp:menu")
    builder.adjust(1)

    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        await callback.answer()
        print(f"✅ [PVP] Магазин успешно отображен для {callback.from_user.id}")
    except Exception as e:
        print(f"❌ [PVP] ОШИБКА ПРИ EDIT_TEXT В МАГАЗИНЕ: {e}")
        await callback.answer("Ошибка отображения", show_alert=True)


@router.callback_query(F.data == "pvp:stats")
async def pvp_stats(callback: CallbackQuery):
    print(f"🔥 [PVP] НАЖАТА КНОПКА 'СТАТИСТИКА' ПОЛЬЗОВАТЕЛЕМ {callback.from_user.id}")
    if not await _gate(callback):
        return
    await callback.message.edit_text("📊 Статистика пока пуста (тестовый режим)",
                                     reply_markup=InlineKeyboardBuilder().button(text="⬅️ Назад",
                                                                                 callback_data="pvp:menu").as_markup())
    await callback.answer()


@router.callback_query(F.data == "pvp:menu")
async def cb_pvp_menu(callback: CallbackQuery):
    print(f"🔥 [PVP] НАЖАТА КНОПКА 'НАЗАД В МЕНЮ'")
    if not await _gate(callback):
        return
    await show_pvp_menu(callback, callback.from_user.id)
    await callback.answer()


# === ЖЕСТКИЙ ПЕРЕХВАТЧИК ВСЕХ ОСТАЛЬНЫХ CALLBACK'ОВ ===
@router.callback_query(F.data.startswith("pvp:"))
async def pvp_catch_unknown(callback: CallbackQuery):
    print(f"🚨🚨🚨 [PVP] ПОЙМАН НЕИЗВЕСТНЫЙ CALLBACK: {callback.data} от {callback.from_user.id}")
    await callback.answer(f"Эта функция в разработке: {callback.data}", show_alert=True)