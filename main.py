import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault
from config import BOT_TOKEN, ADMIN_IDS
from database.db import init_db, get_expired_auctions, finalize_auction, reset_expired_premiums

# === ЖЕСТКАЯ ПРОВЕРКА ИМПОРТА ===
print("🔥 [MAIN] НАЧАЛО ЗАГРУЗКИ МОДУЛЕЙ")
try:
    from handlers import (
        start, collect, admin, collection, stats, market, trade, auction, daily,
        leaderboard, achievements, referral, trade_exchange, daily_tasks, gifts,
        profile, expedition, premium, premium_shop, promo, events, tournament,
        lottery, support, newyear, pvp,pvp_battle
    )

    print("✅ [MAIN] ИМПОРТ PVP УСПЕШЕН")
    print(f"🔥 [MAIN] В PVP.ROUTER ЗАРЕГИСТРИРОВАНО ОБРАБОТЧИКОВ: {len(pvp.router.handlers)}")
except Exception as e:
    print(f"❌ [MAIN] КРИТИЧЕСКАЯ ОШИБКА ИМПОРТА PVP: {e}")
print("🔥 [MAIN] КОНЕЦ ПРОВЕРКИ ИМПОРТА\n")

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

USER_COMMANDS = [
    BotCommand(command="start", description="Запуск / Меню"),
    BotCommand(command="menu", description="Показать кнопки меню"),
    BotCommand(command="collect", description="Получить карточку"),
    BotCommand(command="collection", description="Моя коллекция"),
    BotCommand(command="stats", description="Моя статистика"),
    BotCommand(command="market", description="Рынок"),
    BotCommand(command="daily", description="Ежедневный бонус"),
    BotCommand(command="top", description="Топ игроков"),
    BotCommand(command="achievements", description="Достижения"),
    BotCommand(command="referral", description="Пригласить друга"),
    BotCommand(command="promo", description="Промокод"),
    BotCommand(command="pvp", description="Снежная битва (PvP)"),
]


async def set_commands(bot: Bot):
    await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())


async def main():
    print("🚀 [MAIN] ЗАПУСК БОТА...")
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Подключение роутеров
    dp.include_router(start.router)
    dp.include_router(admin.router)
    dp.include_router(newyear.router)
    dp.include_router(pvp.router)  # <-- PVP РОУТЕР ПОДКЛЮЧЕН
    dp.include_router(collect.router)
    dp.include_router(collection.router)
    dp.include_router(stats.router)
    dp.include_router(market.router)
    dp.include_router(trade.router)
    dp.include_router(trade_exchange.router)
    dp.include_router(auction.router)
    dp.include_router(daily.router)
    dp.include_router(leaderboard.router)
    dp.include_router(achievements.router)
    dp.include_router(referral.router)
    dp.include_router(daily_tasks.router)
    dp.include_router(gifts.router)
    dp.include_router(profile.router)
    dp.include_router(expedition.router)
    dp.include_router(premium.router)
    dp.include_router(premium_shop.router)
    dp.include_router(promo.router)
    dp.include_router(events.router)
    dp.include_router(tournament.router)
    dp.include_router(lottery.router)
    dp.include_router(support.router)
    dp.include_router(pvp.router)
    dp.include_router(pvp_battle.router)

    await init_db()
    await set_commands(bot)

    # Фоновые задачи
    asyncio.create_task(background_watcher(bot))

    await bot.delete_webhook(drop_pending_updates=True)
    print("✅ [MAIN] БОТ ГОТОВ К РАБОТЕ. ОЖИДАНИЕ СООБЩЕНИЙ...\n")
    await dp.start_polling(bot)


async def background_watcher(bot: Bot):
    while True:
        await asyncio.sleep(60)
        try:
            for aid in await get_expired_auctions():
                await finalize_auction(aid, bot=bot)
            await reset_expired_premiums()
        except Exception as e:
            logger.error(f"Background watcher error: {e}")


if __name__ == "__main__":
    asyncio.run(main())