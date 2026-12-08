import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.db import get_premium_level, set_premium
from config import PREMIUM_PRICES_STARS, PREMIUM_DURATION_DAYS

logger = logging.getLogger(__name__)

router = Router()


@router.callback_query(F.data == "premium:shop")
async def cb_premium_shop(callback: CallbackQuery):
    level = await get_premium_level(callback.from_user.id)

    text = "💎 <b>Купить премиум за Stars</b>\n\n"
    if level > 0:
        text += f"🌟 У тебя уже есть уровень <b>{level}</b>\n"
        text += "Можно повысить уровень — разница не возвращается.\n\n"

    text += "Выбери уровень:\n\n"

    builder = InlineKeyboardBuilder()
    for lvl in (1, 2, 3):
        stars = PREMIUM_PRICES_STARS[lvl]
        mark = "✅" if level >= lvl else "⬜"
        text += f"{mark} <b>Уровень {lvl}</b> — {stars} ⭐\n"
        text += f"   • Без комиссии\n"
        text += f"   • +{lvl * 2 if lvl < 3 else 7}% к редким карточкам\n"
        text += f"   • +{lvl * 200} токенов/день\n"
        text += f"   • Экспедиция: {24 - lvl * 7}ч кулдаун\n\n"
        builder.button(
            text=f"💎 Купить уровень {lvl} ({stars} ⭐)",
            callback_data=f"premium:buy:{lvl}"
        )

    builder.button(text="⬅️ Назад", callback_data="market:shop")
    builder.adjust(1)

    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("premium:buy:"))
async def cb_premium_buy(callback: CallbackQuery, bot: Bot):
    lvl = int(callback.data.split(":")[2])
    stars = PREMIUM_PRICES_STARS[lvl]
    uid = callback.from_user.id

    # Создаём инвойс в Stars
    await bot.send_invoice(
        chat_id=uid,
        title=f"Премиум уровень {lvl}",
        description=f"Подписка на {PREMIUM_DURATION_DAYS} дней.\n"
                    f"• Без комиссии на витрине/аукционе\n"
                    f"• +{lvl * 2 if lvl < 3 else 7}% к шансу редких карт\n"
                    f"• +{lvl * 200} токенов/день\n"
                    f"• Сниженный кулдаун экспедиции",
        payload=f"premium_{lvl}_{uid}",
        provider_token="",  # для Stars пустой
        currency="XTR",
        prices=[LabeledPrice(label=f"Премиум {lvl}", amount=stars)],
    )
    await callback.answer()


@router.pre_checkout_query(F.invoice_payload.startswith("premium_"))
async def pre_checkout_premium(pre_checkout: PreCheckoutQuery):
    await pre_checkout.answer(ok=True)


@router.message(F.successful_payment)
async def successful_premium_payment(message: Message):
    uid = message.from_user.id
    payload = message.successful_payment.invoice_payload

    if not payload.startswith("premium_"):
        return

    try:
        _, lvl_str, user_str = payload.split("_")
        lvl = int(lvl_str)
        payload_uid = int(user_str)
    except (ValueError, IndexError):
        await message.answer("❌ Ошибка обработки платежа.")
        return

    if payload_uid != uid:
        await message.answer("❌ Платёж не принадлежит тебе.")
        return

    # Начисляем премиум
    await set_premium(uid, lvl, PREMIUM_DURATION_DAYS)

    await message.answer(
        f"🎉 <b>Поздравляем!</b>\n\n"
        f"Ты получил <b>Премиум уровень {lvl}</b> на {PREMIUM_DURATION_DAYS} дней!\n\n"
        f"Преимущества уже активны:\n"
        f"✅ Без комиссии\n"
        f"✅ Повышенные шансы на редкие карты\n"
        f"✅ Ежедневный бонус токенов\n"
        f"✅ Сниженный кулдаун экспедиции\n\n"
        f"Проверь: /premium",
        parse_mode="HTML"
    )
    logger.info(f"✅ Пользователь {uid} купил премиум уровень {lvl} за {message.successful_payment.total_amount} Stars")