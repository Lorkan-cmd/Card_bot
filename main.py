import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault, BotCommandScopeChat
from config import BOT_TOKEN, ADMIN_IDS
from database.db import init_db, get_expired_auctions, finalize_auction, reset_expired_premiums
from handlers import (
    start, collect, admin, collection, stats, market, trade, auction, daily,
    leaderboard, achievements, referral, trade_exchange, daily_tasks, gifts,
    profile, expedition, premium, premium_shop, promo, events, tournament,
    lottery, support, newyear
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

USER_COMMANDS = [
    BotCommand(command="start", description="Запуск / меню"),
    BotCommand(command="menu", description="Показать кнопки меню"),
    BotCommand(command="collect", description="Получить карточку"),
    BotCommand(command="collection", description="Моя коллекция"),
    BotCommand(command="stats", description="Моя статистика"),
    BotCommand(command="market", description="Рынок"),
    BotCommand(command="daily", description="Ежедневный бонус"),
    BotCommand(command="top", description="Топ игроков"),
    BotCommand(command="achievements", description="Достижения"),
    BotCommand(command="referral", description="Пригласить друга"),
    BotCommand(command="tasks", description="Ежедневные задания"),
    BotCommand(command="gifts", description="Подарки"),
    BotCommand(command="expedition", description="Экспедиция"),
    BotCommand(command="premium", description="Премиум"),
    BotCommand(command="promo", description="Промокод"),
    BotCommand(command="support", description="Поддержка"),
    BotCommand(command="cancel", description="Отменить действие"),
]
ADMIN_COMMANDS = USER_COMMANDS + [
    BotCommand(command="admin", description="Админ-панель"),
    BotCommand(command="add_card", description="Добавить карточку"),
    BotCommand(command="set_premium", description="Установить премиум"),
]


async def auction_checker(bot: Bot):
    while True:
        try:
            expired = await get_expired_auctions()
            for aid in expired:
                await finalize_auction(aid, bot=bot)
        except Exception as e:
            print(f"[auction_checker] error: {e}")
        await asyncio.sleep(60)


async def premium_checker():
    while True:
        try:
            await reset_expired_premiums()
        except Exception as e:
            print(f"[premium_checker] error: {e}")
        await asyncio.sleep(3600)


async def events_checker(bot: Bot):
    while True:
        try:
            from database.db import get_finished_tournaments_to_finalize, finalize_tournament
            finished_t = await get_finished_tournaments_to_finalize()
            for tid in finished_t:
                await finalize_tournament(tid, bot=bot)
            from database.db import get_finished_lotteries_to_finalize, finalize_lottery
            finished_l = await get_finished_lotteries_to_finalize()
            for lid in finished_l:
                await finalize_lottery(lid, bot=bot)
        except Exception as e:
            print(f"[events_checker] error: {e}")
        await asyncio.sleep(60)


async def set_commands_with_retry(bot: Bot, max_retries: int = 5):
    for attempt in range(max_retries):
        try:
            await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
            for admin_id in ADMIN_IDS:
                await bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
            logger.info("Команды бота установлены")
            return True
        except Exception as e:
            logger.warning(f"Попытка {attempt + 1}/{max_retries} установить команды не удалась: {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(5)
    logger.error("Не удалось установить команды после всех попыток")
    return False


async def main():
    logger.info("=== Запуск бота ===")
    await init_db()
    logger.info("База данных инициализирована")

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    await set_commands_with_retry(bot)

    dp.include_router(start.router)
    dp.include_router(support.router)
    dp.include_router(collect.router)
    dp.include_router(admin.router)
    dp.include_router(collection.router)
    dp.include_router(stats.router)
    dp.include_router(market.router)
    dp.include_router(trade.router)
    dp.include_router(auction.router)
    dp.include_router(daily.router)
    dp.include_router(leaderboard.router)
    dp.include_router(achievements.router)
    dp.include_router(referral.router)
    dp.include_router(trade_exchange.router)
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
    logger.info("Все роутеры подключены")

    asyncio.create_task(auction_checker(bot))
    asyncio.create_task(premium_checker())
    asyncio.create_task(events_checker(bot))

    logger.info("=== Бот запущен и готов к работе ===")
    await dp.start_polling(bot)
    


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("Бот остановлен")