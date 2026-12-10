import html
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from config import ADMIN_IDS

router = Router()


class SupportWriteState(StatesGroup):
    message = State()


class SupportReplyState(StatesGroup):
    text = State()


@router.message(Command("support"))
@router.message(F.text.lower().in_(["поддержка", "🆘 поддержка"]))
async def cmd_support(message: Message, state: FSMContext):
    await state.set_state(SupportWriteState.message)
    await message.answer(
        "🆘 <b>Поддержка</b>\n\nНапиши сообщение — оно уйдёт администратору.\nДля отмены: /cancel",
        parse_mode="HTML"
    )


@router.message(SupportWriteState.message, F.text)
async def support_send(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    uid = message.from_user.id
    username = message.from_user.username or ""
    fname = message.from_user.first_name or ""
    header = (
        f"🆘 <b>Обращение в поддержку</b>\n\n"
        f"🆔 <code>{uid}</code>\n👤 {html.escape(fname)} (@{html.escape(username)})\n\n"
        f"💬 {html.escape(message.text)}"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="✉️ Ответить", callback_data=f"support:reply:{uid}")
    builder.adjust(1)
    sent = 0
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, header, reply_markup=builder.as_markup(), parse_mode="HTML")
            sent += 1
        except Exception:
            pass
    if sent:
        await message.answer("✅ Сообщение отправлено администратору. Ожидай ответа.")
    else:
        await message.answer("❌ Не удалось доставить сообщение. Попробуй позже.")


@router.message(SupportWriteState.message)
async def support_send_invalid(message: Message):
    await message.answer("❌ Отправь текстовое сообщение.")


@router.callback_query(F.data.startswith("support:reply:"))
async def support_reply_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    target = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=target)
    await state.set_state(SupportReplyState.text)
    await callback.message.answer(f"✉️ <b>Ответ пользователю #{target}</b>\n\nВведи текст ответа:", parse_mode="HTML")
    await callback.answer()


@router.message(SupportReplyState.text, F.text)
async def support_reply_send(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    target = data['target_user_id']
    await state.clear()
    try:
        await bot.send_message(target, f"💬 <b>Ответ поддержки</b>\n\n{html.escape(message.text)}", parse_mode="HTML")
        await message.answer(f"✅ Ответ отправлен пользователю #{target}")
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить: {e}")


@router.message(SupportReplyState.text)
async def support_reply_invalid(message: Message):
    await message.answer("❌ Отправь текстовый ответ.")