from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import activate_promo_code, PROMO_REWARD_TYPES

router = Router()


class PromoActivateState(StatesGroup):
    code = State()


@router.message(Command("promo"))
@router.message(F.text.lower().in_(["промокод", "🎟️ промокод"]))
async def cmd_promo(message: Message):
    await show_promo_hub(message, message.from_user.id)


async def show_promo_hub(target, uid: int):
    text = "🎟️ <b>Промокоды</b>\n\nВведи промокод, чтобы получить награду!"
    builder = InlineKeyboardBuilder()
    builder.button(text="🎟️ Активировать промокод", callback_data="promo:activate")
    builder.button(text="⬅️ В меню", callback_data="market:menu")
    builder.adjust(1)
    if isinstance(target, Message):
        await target.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await target.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "promo:hub")
async def cb_promo_hub(callback: CallbackQuery):
    await show_promo_hub(callback, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "promo:activate")
async def cb_promo_activate(callback: CallbackQuery, state: FSMContext):
    await state.set_state(PromoActivateState.code)
    await callback.message.answer("🎟️ Введи промокод:")
    await callback.answer()


@router.message(PromoActivateState.code, F.text)
async def process_activate(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    result = await activate_promo_code(message.from_user.id, code)
    await state.clear()
    if result['success']:
        reward_type = result['reward_type']
        reward_value = result['reward_value']
        reward_name = PROMO_REWARD_TYPES.get(reward_type, reward_type)
        text = f"✅ <b>Промокод активирован!</b>\n\n"
        text += f"🎁 Награда: <b>{reward_name}</b>\n"
        if reward_type == 'tokens':
            text += f"   Количество: {reward_value} 🪙\n"
        elif reward_type in ('propusk', 'package'):
            text += f"   Количество: {reward_value} шт\n"
        elif reward_type in ('timer', 'golden_timer'):
            text += f"   ×1\n"
        elif reward_type.startswith('set_'):
            text += f"   Количество: {reward_value} шт\n"
        elif reward_type.startswith('case_'):
            text += f"   Количество: {reward_value} шт (добавлено в инвентарь)\n"
        elif reward_type.startswith('premium_'):
            days = reward_value if reward_value > 0 else "навсегда"
            text += f"   Срок: {days} дней\n"
        elif reward_type == 'random_card':
            text += f"   Случайная карточка добавлена в коллекцию!\n"
        await message.answer(text, parse_mode="HTML")
    else:
        reason = result['reason']
        if reason == 'not_found':
            await message.answer("❌ Промокод не найден.")
        elif reason == 'expired':
            await message.answer("❌ Срок действия промокода истёк.")
        elif reason == 'already_used':
            await message.answer("❌ Ты уже использовал этот промокод.")
        elif reason == 'limit':
            await message.answer("❌ Лимит использований промокода исчерпан.")