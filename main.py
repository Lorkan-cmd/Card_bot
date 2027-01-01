import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault
from config import BOT_TOKEN, ADMIN_IDS
from database.db import (
    init_db, get_expired_auctions, finalize_auction,
    get_finished_tournaments_to_finalize, finalize_tournament,
    get_finished_lotteries_to_finalize, finalize_lottery,
    reset_expired_premiums
)
from handlers import (
    start, collect, admin, collection, stats, market, trade, auction, daily,
    leaderboard, achievements, referral, trade_exchange, daily_tasks, gifts,
    profile, expedition, premium, premium_shop, promo, events, tournament,
    lottery, support, newyear, pvp, pvp_battle
)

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
    BotCommand(command="testbattle", description="Тестовый бой на поле"),
]

async def set_commands(bot: Bot):
    await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())

async def main():
    logger.info("=== Запуск бота ===")
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Подключение роутеров (каждый ТОЛЬКО ОДИН РАЗ)
    dp.include_router(start.router)
    dp.include_router(support.router)
    dp.include_router(collect.router)
    dp.include_router(admin.router)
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
    dp.include_router(newyear.router)
    dp.include_router(pvp.router)
    dp.include_router(pvp_battle.router)

    logger.info("Все роутеры подключены")
    await init_db()
    await set_commands(bot)
    logger.info("Команды бота установлены")

    # Фоновые задачи
    asyncio.create_task(auction_checker(bot))
    asyncio.create_task(tournament_checker(bot))
    asyncio.create_task(lottery_checker(bot))
    asyncio.create_task(premium_checker())

    logger.info("=== Бот запущен и готов к работе ===")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


async def auction_checker(bot: Bot):
    while True:
        try:
            expired = await get_expired_auctions()
            for aid in expired:
                try:
                    await finalize_auction(aid, bot=bot)
                except Exception as e:
                    logger.error(f"Ошибка завершения аукциона {aid}: {e}")
        except Exception as e:
            logger.error(f"Ошибка в auction_checker: {e}")
        await asyncio.sleep(60)


async def tournament_checker(bot: Bot):
    while True:
        try:
            finished = await get_finished_tournaments_to_finalize()
            for tid in finished:
                try:
                    await finalize_tournament(tid, bot=bot)
                except Exception as e:
                    logger.error(f"Ошибка завершения турнира {tid}: {e}")
        except Exception as e:
            logger.error(f"Ошибка в tournament_checker: {e}")
        await asyncio.sleep(60)


async def lottery_checker(bot: Bot):
    while True:
        try:
            finished = await get_finished_lotteries_to_finalize()
            for lid in finished:
                try:
                    await finalize_lottery(lid, bot=bot)
                except Exception as e:
                    logger.error(f"Ошибка завершения лотереи {lid}: {e}")
        except Exception as e:
            logger.error(f"Ошибка в lottery_checker: {e}")
        await asyncio.sleep(60)


async def premium_checker():
    while True:
        try:
            await reset_expired_premiums()
        except Exception as e:
            logger.error(f"Ошибка в premium_checker: {e}")
        await asyncio.sleep(3600)


if __name__ == "__main__":
    asyncio.run(main())