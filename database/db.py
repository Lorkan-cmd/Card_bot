import json
import random
import string
from datetime import datetime, timedelta, timezone

import aiosqlite

from config import (
    DATABASE_PATH, RARITY_CHANCES, CARD_PRICES,
    ALLOWED_AUCTION_RARITIES, COLLECT_ONLY_RARITIES
)

# === Премиум константы ===
PREMIUM_RARITY_BONUS = {
    0: {'epic': 0, 'legendary': 0, 'mythical': 0, 'divine': 0, 'secret': 0},
    1: {'epic': 2, 'legendary': 2, 'mythical': 2, 'divine': 2, 'secret': 0.5},
    2: {'epic': 4, 'legendary': 4, 'mythical': 4, 'divine': 4, 'secret': 1},
    3: {'epic': 7, 'legendary': 7, 'mythical': 7, 'divine': 7, 'secret': 1.9},
}
PREMIUM_DAILY_BONUS = {0: 0, 1: 200, 2: 400, 3: 600}
PREMIUM_EXPEDITION_HOURS = {0: 24, 1: 10, 2: 6, 3: 3}
PREMIUM_GIFT_HOURS = {0: 48, 1: 24, 2: 12, 3: 0}
PREMIUM_LISTING_LIMIT = {0: 5, 1: 5, 2: None, 3: None}


async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_premium INTEGER DEFAULT 0,
                last_collect_at TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS cards (
                card_id INTEGER PRIMARY KEY AUTOINCREMENT,
                artist_name TEXT NOT NULL,
                artwork_name TEXT NOT NULL,
                image_url TEXT NOT NULL,
                rarity TEXT DEFAULT 'common',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                card_id INTEGER NOT NULL,
                obtained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (card_id) REFERENCES cards(card_id)
            )
        """)
        await db.commit()
    await migrate_users_table()
    await migrate_market_columns()
    await migrate_set_columns()
    await migrate_case_columns()
    await migrate_trade_table()
    await migrate_auction_tables()
    await migrate_daily_achievements()
    await migrate_referrals()
    await migrate_trades()
    await migrate_daily_tasks()
    await migrate_gifts()
    await migrate_expedition()
    await migrate_premium()
    await migrate_forced_card()
    await migrate_promo()
    await migrate_events()
    await migrate_sales_type()
    await migrate_tournaments()
    await migrate_lotteries()
    await migrate_ny()
    await migrate_pvp()
    await migrate_pvp_event()

async def migrate_pvp():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pvp_snowmen (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                class_key TEXT NOT NULL,
                hp INTEGER NOT NULL,
                max_hp INTEGER NOT NULL,
                armor INTEGER NOT NULL,
                max_armor INTEGER NOT NULL,
                damage INTEGER NOT NULL,
                speed INTEGER NOT NULL,
                level INTEGER DEFAULT 0,
                name TEXT DEFAULT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pvp_teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                snowman_id INTEGER NOT NULL,
                slot INTEGER NOT NULL,
                FOREIGN KEY (snowman_id) REFERENCES pvp_snowmen(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pvp_matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attacker_id INTEGER NOT NULL,
                defender_id INTEGER NOT NULL,
                attacker_team TEXT NOT NULL,
                defender_team TEXT NOT NULL,
                field_state TEXT DEFAULT '{}',
                turn INTEGER DEFAULT 1,
                current_player INTEGER,
                winner_id INTEGER,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pvp_stats (
                user_id INTEGER PRIMARY KEY,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                win_streak INTEGER DEFAULT 0,
                best_streak INTEGER DEFAULT 0
            )
        """)
        # Добавляем поле name, если его нет (для существующих БД)
        async with db.execute("PRAGMA table_info(pvp_snowmen)") as cur:
            columns = [row[1] for row in await cur.fetchall()]
        if 'name' not in columns:
            await db.execute("ALTER TABLE pvp_snowmen ADD COLUMN name TEXT DEFAULT NULL")
        await db.commit()
# === Миграции ===
async def migrate_users_table():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for col in ("tokens", "is_banned"):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
            except aiosqlite.OperationalError:
                pass
        await db.commit()


async def migrate_market_columns():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for col in ("propusk_count", "has_timer", "has_golden_timer", "package_count"):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
            except aiosqlite.OperationalError:
                pass
        await db.commit()


async def migrate_set_columns():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for key in ("budget", "standard", "premium", "collection", "unique"):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN set_{key} INTEGER DEFAULT 0")
            except aiosqlite.OperationalError:
                pass
        await db.commit()


async def migrate_case_columns():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for key in ("wood", "iron", "bronze", "silver", "gold", "crystal"):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN case_{key} INTEGER DEFAULT 0")
            except aiosqlite.OperationalError:
                pass
        try:
            await db.execute("ALTER TABLE users ADD COLUMN streak_total INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_trade_table():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS market_listings (
                listing_id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                card_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def migrate_auction_tables():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS auctions (
                auction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                card_id INTEGER NOT NULL,
                min_bid INTEGER NOT NULL,
                current_bid INTEGER DEFAULT 0,
                current_bidder_id INTEGER DEFAULT 0,
                ends_at TIMESTAMP NOT NULL,
                status TEXT DEFAULT 'active'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS auction_bids (
                bid_id INTEGER PRIMARY KEY AUTOINCREMENT,
                auction_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def migrate_daily_achievements():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        for col in ("daily_streak", "last_daily_at", "sets_opened"):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
            except aiosqlite.OperationalError:
                pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_achievements (
                user_id INTEGER NOT NULL,
                achievement_key TEXT NOT NULL,
                unlocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, achievement_key)
            )
        """)
        await db.commit()


async def migrate_referrals():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_id INTEGER NOT NULL,
                referral_id INTEGER NOT NULL UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (referrer_id) REFERENCES users(user_id),
                FOREIGN KEY (referral_id) REFERENCES users(user_id)
            )
        """)
        try:
            await db.execute("ALTER TABLE users ADD COLUMN referral_bonus_received INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_trades():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                sender_card_id INTEGER NOT NULL,
                receiver_card_id INTEGER NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def migrate_daily_tasks():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS daily_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_key TEXT NOT NULL,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                task_date TEXT NOT NULL
            )
        """)
        try:
            await db.execute("ALTER TABLE users ADD COLUMN cards_today INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        try:
            await db.execute("ALTER TABLE users ADD COLUMN last_daily_task_reset TEXT DEFAULT ''")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_gifts():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS gifts (
                gift_id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                items TEXT DEFAULT '{}',
                tokens INTEGER DEFAULT 0,
                message TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await db.execute("ALTER TABLE users ADD COLUMN last_gift_sent_at TIMESTAMP DEFAULT ''")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_expedition():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        try:
            await db.execute("ALTER TABLE users ADD COLUMN last_expedition_at TIMESTAMP DEFAULT ''")
        except aiosqlite.OperationalError:
            pass
        try:
            await db.execute("ALTER TABLE users ADD COLUMN mage_boost INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_premium():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        try:
            await db.execute("ALTER TABLE users ADD COLUMN premium_level INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        try:
            await db.execute("ALTER TABLE users ADD COLUMN premium_until TIMESTAMP DEFAULT ''")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def migrate_forced_card():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        try:
            await db.execute("ALTER TABLE users ADD COLUMN forced_card_id INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


# === Пользователи ===
async def add_user(user_id: int, username: str, first_name: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
            (user_id, username, first_name)
        )
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()


async def update_last_collect(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET last_collect_at = ? WHERE user_id = ?",
            (datetime.now().isoformat(), user_id)
        )
        await db.commit()


# === Карточки ===
async def add_card(artist_name: str, artwork_name: str, image_url: str, rarity: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO cards (artist_name, artwork_name, image_url, rarity) VALUES (?, ?, ?, ?)",
            (artist_name, artwork_name, image_url, rarity)
        )
        await db.commit()
        return cursor.lastrowid


async def get_random_card():
    from config import NY_NG_NAMES
    ph = ",".join("?" * len(NY_NG_NAMES))
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            f"SELECT * FROM cards WHERE artwork_name NOT IN ({ph}) ORDER BY RANDOM() LIMIT 1",
            NY_NG_NAMES
        ) as cursor:
            return await cursor.fetchone()


async def get_random_card_by_rarity():
    from config import NY_NG_NAMES
    ph = ",".join("?" * len(NY_NG_NAMES))
    async with aiosqlite.connect(DATABASE_PATH) as db:
        rarities = [r for r in RARITY_CHANCES if r not in COLLECT_ONLY_RARITIES]
        weights = [RARITY_CHANCES[r] for r in rarities]
        chosen_rarity = random.choices(rarities, weights=weights, k=1)[0]
        async with db.execute(
            f"SELECT * FROM cards WHERE rarity = ? AND artwork_name NOT IN ({ph}) ORDER BY RANDOM() LIMIT 1",
            [chosen_rarity] + NY_NG_NAMES
        ) as cursor:
            card = await cursor.fetchone()
        if not card:
            async with db.execute(
                f"SELECT * FROM cards WHERE artwork_name NOT IN ({ph}) ORDER BY RANDOM() LIMIT 1",
                NY_NG_NAMES
            ) as cursor:
                card = await cursor.fetchone()
        return card


async def get_random_card_by_rarity_with_bonus(premium_level: int = 0):
    from config import NY_NG_NAMES
    ph = ",".join("?" * len(NY_NG_NAMES))
    weights = dict(RARITY_CHANCES)
    if premium_level > 0:
        weights = await apply_rarity_bonus(weights, premium_level)
    rarities = list(weights.keys())
    w = list(weights.values())
    chosen_rarity = random.choices(rarities, weights=w, k=1)[0]
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            f"SELECT * FROM cards WHERE rarity = ? AND artwork_name NOT IN ({ph}) ORDER BY RANDOM() LIMIT 1",
            [chosen_rarity] + NY_NG_NAMES
        ) as cursor:
            card = await cursor.fetchone()
        if not card:
            async with db.execute(
                f"SELECT * FROM cards WHERE artwork_name NOT IN ({ph}) ORDER BY RANDOM() LIMIT 1",
                NY_NG_NAMES
            ) as cursor:
                card = await cursor.fetchone()
        return card


async def get_card_by_id(card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM cards WHERE card_id = ?", (card_id,)) as cursor:
            return await cursor.fetchone()


async def add_card_to_user(user_id: int, card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (user_id, card_id)
        )
        await db.commit()


async def get_user_cards_count(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_total_cards_count():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM cards") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


# === Коллекция ===
async def get_user_collection(user_id: int, offset: int = 0, limit: int = 5):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT c.card_id, c.artist_name, c.artwork_name, c.image_url, c.rarity, COUNT(uc.id) as count
            FROM user_cards uc
            JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ?
            GROUP BY c.card_id
            ORDER BY c.rarity DESC, c.artwork_name
            LIMIT ? OFFSET ?
        """, (user_id, limit, offset)) as cursor:
            return await cursor.fetchall()


async def get_user_collection_total(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(DISTINCT card_id) FROM user_cards WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_card_full(card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM cards WHERE card_id = ?", (card_id,)) as cursor:
            return await cursor.fetchone()


async def get_user_card_count(user_id: int, card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM user_cards WHERE user_id = ? AND card_id = ?", (user_id, card_id)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


# === Статистика ===
async def get_user_stats_by_rarity(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT c.rarity, COUNT(uc.id)
            FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? GROUP BY c.rarity
        """, (user_id,)) as cursor:
            rows = await cursor.fetchall()
            return {rarity: count for rarity, count in rows}


async def get_user_total_cards(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_cards_by_rarity():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT rarity, COUNT(*) FROM cards GROUP BY rarity") as cursor:
            rows = await cursor.fetchall()
            return {rarity: count for rarity, count in rows}


# === Админ-статистика ===
async def get_total_users():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_premium_users():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users WHERE is_premium = 1") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_total_issued_cards():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM user_cards") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_unique_issued_cards():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(DISTINCT card_id) FROM user_cards") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_active_users_today():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM user_cards WHERE obtained_at >= datetime('now', '-1 day')"
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_users_list(offset: int = 0, limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT user_id, username, first_name, registered_at, is_premium FROM users ORDER BY registered_at DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ) as cursor:
            return await cursor.fetchall()


async def get_user_profile_stats(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            user = await cursor.fetchone()
        if not user:
            return None
        async with db.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ?", (user_id,)) as cursor:
            total_cards = (await cursor.fetchone())[0]
        async with db.execute("SELECT COUNT(DISTINCT card_id) FROM user_cards WHERE user_id = ?", (user_id,)) as cursor:
            unique_cards = (await cursor.fetchone())[0]
        async with db.execute("""
            SELECT c.rarity, COUNT(uc.id)
            FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? GROUP BY c.rarity
        """, (user_id,)) as cursor:
            rows = await cursor.fetchall()
            rarity_stats = {r: c for r, c in rows}
        async with db.execute("SELECT MAX(obtained_at) FROM user_cards WHERE user_id = ?", (user_id,)) as cursor:
            last_active = (await cursor.fetchone())[0]
        return {
            "user": user,
            "total_cards": total_cards,
            "unique_cards": unique_cards,
            "rarity_stats": rarity_stats,
            "last_active": last_active,
        }


async def get_cards_list(offset: int = 0, limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT card_id, artist_name, artwork_name, rarity FROM cards ORDER BY card_id DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ) as cursor:
            return await cursor.fetchall()


async def delete_card(card_id: int, keep_user_cards: bool = False):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if not keep_user_cards:
            await db.execute("DELETE FROM user_cards WHERE card_id = ?", (card_id,))
        await db.execute("DELETE FROM cards WHERE card_id = ?", (card_id,))
        await db.commit()


async def update_card(card_id: int, **kwargs):
    if not kwargs:
        return
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [card_id]
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(f"UPDATE cards SET {fields} WHERE card_id = ?", values)
        await db.commit()


# === Токены и рассылка ===
async def add_tokens(user_id: int, amount: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def get_user_by_identifier(identifier: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if identifier.isdigit():
            query = "SELECT user_id, username, first_name, tokens FROM users WHERE user_id = ?"
            params = (int(identifier),)
        else:
            username = identifier.lstrip('@')
            query = "SELECT user_id, username, first_name, tokens FROM users WHERE username = ?"
            params = (username,)
        async with db.execute(query, params) as cursor:
            return await cursor.fetchone()


async def get_all_users_for_broadcast():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT user_id FROM users WHERE is_banned = 0") as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]


# === Блокировка ===
async def toggle_user_ban(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        new_status = not bool(row[0])
        await db.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (int(new_status), user_id))
        await db.commit()
        return new_status


async def get_user_ban_status(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return bool(row[0]) if row else None


# === Рынок: инвентарь ===
async def get_market_state(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT tokens, propusk_count, has_timer, has_golden_timer, package_count FROM users WHERE user_id = ?",
            (user_id,)
        ) as cursor:
            return await cursor.fetchone()


async def get_effective_cooldown(user_id: int) -> int:
    from config import COLLECT_COOLDOWN, TIMER_REDUCTION, GOLDEN_TIMER_REDUCTION
    state = await get_market_state(user_id)
    cd = COLLECT_COOLDOWN
    if state:
        if state[2]:
            cd -= TIMER_REDUCTION
        if state[3]:
            cd -= GOLDEN_TIMER_REDUCTION
    return max(cd, 0)


async def spend_tokens(user_id: int, amount: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] < amount:
            return False
        await db.execute("UPDATE users SET tokens = tokens - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()
        return True


async def add_item(user_id: int, item: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if item in ("propusk", "package"):
            col = "propusk_count" if item == "propusk" else "package_count"
            await db.execute(f"UPDATE users SET {col} = {col} + 1 WHERE user_id = ?", (user_id,))
        else:
            col = "has_timer" if item == "timer" else "has_golden_timer"
            await db.execute(f"UPDATE users SET {col} = 1 WHERE user_id = ?", (user_id,))
        await db.commit()


async def get_item_count(user_id: int, item: str) -> int:
    state = await get_market_state(user_id)
    if not state:
        return 0
    idx = {'propusk': 1, 'timer': 2, 'golden_timer': 3, 'package': 4}[item]
    return state[idx]


async def use_propusk(user_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT propusk_count FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] <= 0:
            return False
        await db.execute(
            "UPDATE users SET propusk_count = propusk_count - 1, last_collect_at = NULL WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()
        return True


# === Наборы ===
async def get_set_price(user_id: int, key: str) -> int:
    from config import SETS, SETS_PREMIUM_PRICES
    level = await get_premium_level(user_id)
    if level >= 1:
        return SETS_PREMIUM_PRICES.get(key, SETS[key]['price'])
    return SETS[key]['price']


async def get_set_count(user_id: int, key: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(f"SELECT set_{key} FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def add_set(user_id: int, key: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(f"UPDATE users SET set_{key} = set_{key} + 1 WHERE user_id = ?", (user_id,))
        await db.commit()


async def spend_set(user_id: int, key: str) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(f"SELECT set_{key} FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] <= 0:
            return False
        await db.execute(f"UPDATE users SET set_{key} = set_{key} - 1 WHERE user_id = ?", (user_id,))
        await db.commit()
        return True


async def draw_set(key: str):
    from config import SETS, NY_NG_NAMES
    ng_ph = ",".join("?" * len(NY_NG_NAMES))
    cfg = SETS[key]
    allowed = cfg['rarities']
    bonus = cfg['bonus']
    count = random.randint(cfg['min'], cfg['max'])
    async with aiosqlite.connect(DATABASE_PATH) as db:
        placeholders = ",".join("?" * len(allowed))
        async with db.execute(
            f"SELECT rarity, COUNT(*) FROM cards WHERE rarity IN ({placeholders}) AND artwork_name NOT IN ({ng_ph}) GROUP BY rarity",
            allowed + NY_NG_NAMES
        ) as cur:
            counts = dict(await cur.fetchall())
        weights = [
            RARITY_CHANCES[r] * bonus.get(r, 1) if counts.get(r, 0) > 0 else 0
            for r in allowed
        ]
        if sum(weights) == 0:
            return []
        result = []
        for _ in range(count):
            chosen = random.choices(allowed, weights=weights, k=1)[0]
            async with db.execute(
                f"SELECT * FROM cards WHERE rarity = ? AND artwork_name NOT IN ({ng_ph}) ORDER BY RANDOM() LIMIT 1",
                [chosen] + NY_NG_NAMES
            ) as cur:
                card = await cur.fetchone()
            if card:
                result.append(card)
        return result


async def add_item_many(user_id: int, item: str, n: int):
    if n <= 0:
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if item in ("propusk", "package"):
            col = "propusk_count" if item == "propusk" else "package_count"
            await db.execute(f"UPDATE users SET {col} = {col} + ? WHERE user_id = ?", (n, user_id))
        else:
            col = "has_timer" if item == "timer" else "has_golden_timer"
            await db.execute(f"UPDATE users SET {col} = 1 WHERE user_id = ?", (user_id,))
        await db.commit()


async def add_set_many(user_id: int, key: str, n: int):
    if n <= 0:
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(f"UPDATE users SET set_{key} = set_{key} + ? WHERE user_id = ?", (n, user_id))
        await db.commit()


# === Кейсы (инвентарь) ===
async def get_case_count(user_id: int, key: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(f"SELECT case_{key} FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def add_case(user_id: int, key: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(f"UPDATE users SET case_{key} = case_{key} + 1 WHERE user_id = ?", (user_id,))
        await db.commit()


async def spend_case(user_id: int, key: str) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(f"SELECT case_{key} FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] <= 0:
            return False
        await db.execute(f"UPDATE users SET case_{key} = case_{key} - 1 WHERE user_id = ?", (user_id,))
        await db.commit()
        return True


async def increment_sets_opened(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET sets_opened = COALESCE(sets_opened, 0) + 1 WHERE user_id = ?", (user_id,)
        )
        await db.commit()


# === Торговля ===
async def get_user_sellable_cards(user_id: int, offset: int = 0, limit: int = 5):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT c.card_id, c.artist_name, c.artwork_name, c.rarity, COUNT(uc.id)
            FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? GROUP BY c.card_id ORDER BY c.card_id
            LIMIT ? OFFSET ?
        """, (user_id, limit, offset)) as cur:
            return await cur.fetchall()


async def get_user_sellable_total(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT COUNT(DISTINCT c.card_id) FROM user_cards uc
            JOIN cards c ON uc.card_id = c.card_id WHERE uc.user_id = ?
        """, (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def sell_to_pawnshop(user_id: int, card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT rarity FROM cards WHERE card_id = ?", (card_id,)) as cur:
            card = await cur.fetchone()
        if not card:
            return None
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT 1", (user_id, card_id)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        await db.execute("DELETE FROM user_cards WHERE id = ?", (row[0],))
        price = CARD_PRICES.get(card[0], 0) // 2
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (price, user_id))
        await db.commit()
        await unlock_achievement(user_id, 'pawn_sell')
        return price


async def sell_to_pawnshop_many(user_id: int, card_id: int, count: int):
    if count <= 0:
        return None
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT rarity FROM cards WHERE card_id = ?", (card_id,)) as cur:
            card = await cur.fetchone()
        if not card:
            return None
        async with db.execute(
            "SELECT COUNT(*) FROM user_cards WHERE user_id = ? AND card_id = ?", (user_id, card_id)
        ) as cur:
            owned = (await cur.fetchone())[0]
        if owned < count:
            return None
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT ?",
            (user_id, card_id, count)
        ) as cur:
            ids = [r[0] for r in await cur.fetchall()]
        if not ids:
            return None
        placeholders = ",".join("?" * len(ids))
        await db.execute(f"DELETE FROM user_cards WHERE id IN ({placeholders})", ids)
        price = (CARD_PRICES.get(card[0], 0) // 2) * count
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (price, user_id))
        await db.commit()
        await unlock_achievement(user_id, 'pawn_sell')
        return price


async def count_user_listings(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM market_listings WHERE seller_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def create_listing(user_id: int, card_id: int, price: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        limit = await get_listing_limit(user_id)
        if limit is not None:
            async with db.execute("SELECT COUNT(*) FROM market_listings WHERE seller_id = ?", (user_id,)) as cur:
                if (await cur.fetchone())[0] >= limit:
                    return 'slots'
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT 1", (user_id, card_id)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return 'nocard'
        await db.execute("DELETE FROM user_cards WHERE id = ?", (row[0],))
        cur = await db.execute(
            "INSERT INTO market_listings (seller_id, card_id, price) VALUES (?, ?, ?)",
            (user_id, card_id, price)
        )
        await db.commit()
        return cur.lastrowid


async def get_listings(offset: int = 0, limit: int = 5):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT l.listing_id, l.seller_id, l.card_id, l.price,
                   c.artist_name, c.artwork_name, c.rarity, u.username
            FROM market_listings l
            LEFT JOIN cards c ON l.card_id = c.card_id
            LEFT JOIN users u ON l.seller_id = u.user_id
            ORDER BY l.listing_id DESC LIMIT ? OFFSET ?
        """, (limit, offset)) as cur:
            return await cur.fetchall()


async def get_listings_total():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM market_listings") as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def get_user_listings(user_id: int, offset: int = 0, limit: int = 5):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT l.listing_id, l.card_id, l.price, c.artist_name, c.artwork_name, c.rarity
            FROM market_listings l LEFT JOIN cards c ON l.card_id = c.card_id
            WHERE l.seller_id = ? ORDER BY l.listing_id DESC LIMIT ? OFFSET ?
        """, (user_id, limit, offset)) as cur:
            return await cur.fetchall()


async def buy_listing(buyer_id: int, listing_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT seller_id, card_id, price FROM market_listings WHERE listing_id = ?", (listing_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return 'missing'
        seller_id, card_id, price = row
        if buyer_id == seller_id:
            return 'own'
        async with db.execute("SELECT tokens FROM users WHERE user_id = ?", (buyer_id,)) as cur:
            b = await cur.fetchone()
        if not b or b[0] < price:
            return 'money'
        await db.execute("UPDATE users SET tokens = tokens - ? WHERE user_id = ?", (price, buyer_id))
        await db.execute("DELETE FROM market_listings WHERE listing_id = ?", (listing_id,))
        await db.execute("INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (buyer_id, card_id))
        seller_level = await get_premium_level(seller_id)
        commission = get_premium_commission_rate(seller_level)
        seller_gets = int(price * (1 - commission))
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (seller_gets, seller_id))
        await db.commit()
        await unlock_achievement(buyer_id, 'first_buy')
        await unlock_achievement(seller_id, 'first_sell')
        return ('ok', seller_id, price)


async def cancel_listing(user_id: int, listing_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT seller_id, card_id FROM market_listings WHERE listing_id = ?", (listing_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[0] != user_id:
            return False
        await db.execute("DELETE FROM market_listings WHERE listing_id = ?", (listing_id,))
        await db.execute("INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (user_id, row[1]))
        await db.commit()
        return True


# === Аукцион ===
async def get_user_auctionable_cards(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        placeholders = ",".join("?" * len(ALLOWED_AUCTION_RARITIES))
        async with db.execute(f"""
            SELECT c.card_id, c.artist_name, c.artwork_name, c.rarity, COUNT(uc.id)
            FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? AND c.rarity IN ({placeholders})
            GROUP BY c.card_id
        """, [user_id] + ALLOWED_AUCTION_RARITIES) as cur:
            return await cur.fetchall()


async def create_auction(seller_id: int, card_id: int, min_bid: int, ends_at: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT 1", (seller_id, card_id)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return 'nocard'
        await db.execute("DELETE FROM user_cards WHERE id = ?", (row[0],))
        cur = await db.execute(
            "INSERT INTO auctions (seller_id, card_id, min_bid, ends_at) VALUES (?, ?, ?, ?)",
            (seller_id, card_id, min_bid, ends_at)
        )
        await db.commit()
        return cur.lastrowid


async def get_auction(auction_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT a.auction_id, a.seller_id, a.card_id, a.min_bid, a.current_bid,
                   a.current_bidder_id, a.ends_at, a.status,
                   c.artist_name, c.artwork_name, c.rarity, c.image_url, u.username
            FROM auctions a
            LEFT JOIN cards c ON a.card_id = c.card_id
            LEFT JOIN users u ON a.seller_id = u.user_id
            WHERE a.auction_id = ?
        """, (auction_id,)) as cur:
            return await cur.fetchone()


async def get_active_auctions(offset: int = 0, limit: int = 5):
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT a.auction_id, a.seller_id, a.card_id, a.min_bid, a.current_bid,
                   a.current_bidder_id, a.ends_at,
                   c.artist_name, c.artwork_name, c.rarity, u.username
            FROM auctions a
            LEFT JOIN cards c ON a.card_id = c.card_id
            LEFT JOIN users u ON a.seller_id = u.user_id
            WHERE a.status = 'active' AND a.ends_at > ?
            ORDER BY a.ends_at ASC LIMIT ? OFFSET ?
        """, (now, limit, offset)) as cur:
            return await cur.fetchall()


async def count_active_auctions():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM auctions WHERE status = 'active' AND ends_at > ?", (now,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def get_my_auctions(user_id: int, offset: int = 0, limit: int = 5):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT a.auction_id, a.card_id, a.min_bid, a.current_bid, a.current_bidder_id,
                   a.ends_at, a.status, c.artist_name, c.artwork_name, c.rarity
            FROM auctions a LEFT JOIN cards c ON a.card_id = c.card_id
            WHERE a.seller_id = ? ORDER BY a.auction_id DESC LIMIT ? OFFSET ?
        """, (user_id, limit, offset)) as cur:
            return await cur.fetchall()


async def count_my_auctions(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM auctions WHERE seller_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def place_bid(auction_id: int, user_id: int, amount: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT seller_id, current_bid, min_bid, current_bidder_id, ends_at, status FROM auctions WHERE auction_id = ?",
            (auction_id,)
        ) as cur:
            a = await cur.fetchone()
        if not a or a[5] != 'active':
            return 'missing'
        seller_id, current_bid, min_bid, prev_bidder, ends_at, _ = a
        if user_id == seller_id:
            return 'own'
        if datetime.fromisoformat(ends_at) <= datetime.now():
            return 'expired'
        required = max(min_bid, int(current_bid * 1.10) + 1) if current_bid > 0 else min_bid
        if amount < required:
            return ('low', required)
        async with db.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,)) as cur:
            bal = await cur.fetchone()
        if not bal or bal[0] < amount:
            return 'money'
        if current_bid > 0 and prev_bidder and prev_bidder != user_id:
            await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (current_bid, prev_bidder))
        await db.execute("UPDATE users SET tokens = tokens - ? WHERE user_id = ?", (amount, user_id))
        await db.execute(
            "UPDATE auctions SET current_bid = ?, current_bidder_id = ? WHERE auction_id = ?",
            (amount, user_id, auction_id)
        )
        await db.execute(
            "INSERT INTO auction_bids (auction_id, user_id, amount) VALUES (?, ?, ?)",
            (auction_id, user_id, amount)
        )
        await db.commit()
        return 'ok'


async def finalize_auction(auction_id: int, bot=None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT seller_id, current_bid, current_bidder_id, card_id, status FROM auctions WHERE auction_id = ?",
            (auction_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[4] != 'active':
            return None
        seller_id, final_bid, winner_id, card_id, _ = row
        async with db.execute("SELECT ends_at FROM auctions WHERE auction_id = ?", (auction_id,)) as cur:
            ends = (await cur.fetchone())[0]
        if datetime.fromisoformat(ends) > datetime.now():
            return None
        if winner_id and final_bid > 0:
            seller_level = await get_premium_level(seller_id)
            commission = get_premium_commission_rate(seller_level)
            seller_gets = int(final_bid * (1 - commission))
            await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (seller_gets, seller_id))
            await db.execute("INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (winner_id, card_id))
            await db.execute("UPDATE auctions SET status = 'sold' WHERE auction_id = ?", (auction_id,))
            await db.commit()
            await unlock_achievement(winner_id, 'win_auction')
            if final_bid > 10000 and await ny_available(seller_id):
                if await ny_task_done(seller_id, 'ny_auction10k'):
                    await ny_after_task(seller_id)
            if bot:
                try:
                    await bot.send_message(
                        seller_id,
                        f"🏆 Аукцион #{auction_id} завершён!\n"
                        f"Карточка продана за <b>{final_bid}</b> 🪙\n"
                        f"На счёт зачислено <b>{seller_gets}</b> 🪙",
                        parse_mode="HTML"
                    )
                    await bot.send_message(
                        winner_id,
                        f"🎉 Ты выиграл аукцион #{auction_id}!\nКарточка добавлена в твою коллекцию.",
                        parse_mode="HTML"
                    )
                except Exception:
                    pass
            return ('sold', seller_id, winner_id, final_bid, card_id)
        else:
            await db.execute("INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (seller_id, card_id))
            await db.execute("UPDATE auctions SET status = 'expired' WHERE auction_id = ?", (auction_id,))
            await db.commit()
            if bot:
                try:
                    await bot.send_message(
                        seller_id,
                        f"⏰ Аукцион #{auction_id} истёк без ставок.\nКарточка возвращена в твою коллекцию."
                    )
                except Exception:
                    pass
            return ('expired', seller_id, None, 0, card_id)


async def get_expired_auctions():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT auction_id FROM auctions WHERE status = 'active' AND ends_at <= ?", (now,)
        ) as cur:
            rows = await cur.fetchall()
            return [r[0] for r in rows]


# === Рефералы ===
async def process_referral(referral_id: int, referrer_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if referral_id == referrer_id:
            return {'success': False, 'reason': 'self'}
        async with db.execute(
            "SELECT referral_bonus_received FROM users WHERE user_id = ?", (referral_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return {'success': False, 'reason': 'no_user'}
        if row[0]:
            return {'success': False, 'reason': 'already_used'}
        async with db.execute("SELECT 1 FROM users WHERE user_id = ?", (referrer_id,)) as cur:
            if not await cur.fetchone():
                return {'success': False, 'reason': 'no_referrer'}
        referrer_bonus = 700
        referral_bonus = 300
        await db.execute(
            "UPDATE users SET tokens = tokens + ?, referral_bonus_received = 1 WHERE user_id = ?",
            (referral_bonus, referral_id)
        )
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (referrer_bonus, referrer_id))
        await db.execute(
            "INSERT INTO referrals (referrer_id, referral_id) VALUES (?, ?)", (referrer_id, referral_id)
        )
        await db.commit()
        return {'success': True, 'referrer_bonus': referrer_bonus, 'referral_bonus': referral_bonus}


async def get_referral_stats(user_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id = ?", (user_id,)) as cur:
            count = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) * 700 FROM referrals WHERE referrer_id = ?", (user_id,)) as cur:
            earned = (await cur.fetchone())[0]
        return {'count': count, 'earned': earned}


async def get_referral_list(user_id: int, offset: int = 0, limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.first_name, r.created_at
            FROM referrals r JOIN users u ON r.referral_id = u.user_id
            WHERE r.referrer_id = ?
            ORDER BY r.created_at DESC LIMIT ? OFFSET ?
        """, (user_id, limit, offset)) as cur:
            return await cur.fetchall()


# === Обмены ===
async def create_trade(sender_id: int, receiver_id: int, sender_card_id: int, receiver_card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM trades WHERE (sender_card_id = ? OR receiver_card_id = ?) AND status = 'pending'",
            (sender_card_id, sender_card_id)
        ) as cur:
            if await cur.fetchone():
                return 'sender_card_busy'
        async with db.execute(
            "SELECT 1 FROM trades WHERE (sender_card_id = ? OR receiver_card_id = ?) AND status = 'pending'",
            (receiver_card_id, receiver_card_id)
        ) as cur:
            if await cur.fetchone():
                return 'receiver_card_busy'
        cur = await db.execute(
            "INSERT INTO trades (sender_id, receiver_id, sender_card_id, receiver_card_id) VALUES (?, ?, ?, ?)",
            (sender_id, receiver_id, sender_card_id, receiver_card_id)
        )
        await db.commit()
        return cur.lastrowid


async def get_pending_trades_for_user(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT t.trade_id, t.sender_id, t.receiver_id, t.sender_card_id, t.receiver_card_id,
                   s.username as sender_username, s.first_name as sender_fname,
                   r.username as receiver_username, r.first_name as receiver_fname,
                   sc.artwork_name as sender_card_name, sc.rarity as sender_card_rarity,
                   rc.artwork_name as receiver_card_name, rc.rarity as receiver_card_rarity
            FROM trades t
            LEFT JOIN users s ON t.sender_id = s.user_id
            LEFT JOIN users r ON t.receiver_id = r.user_id
            LEFT JOIN cards sc ON t.sender_card_id = sc.card_id
            LEFT JOIN cards rc ON t.receiver_card_id = rc.card_id
            WHERE t.receiver_id = ? AND t.status = 'pending'
            ORDER BY t.created_at DESC
        """, (user_id,)) as cur:
            return await cur.fetchall()


async def accept_trade(trade_id: int, user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT sender_id, receiver_id, sender_card_id, receiver_card_id, status FROM trades WHERE trade_id = ?",
            (trade_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[4] != 'pending':
            return 'not_found'
        sender_id, receiver_id, sender_card_id, receiver_card_id, _ = row
        if user_id != receiver_id:
            return 'not_receiver'
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT 1", (sender_id, sender_card_id)
        ) as cur:
            if not await cur.fetchone():
                return 'sender_card_missing'
        async with db.execute(
            "SELECT id FROM user_cards WHERE user_id = ? AND card_id = ? LIMIT 1", (receiver_id, receiver_card_id)
        ) as cur:
            if not await cur.fetchone():
                return 'receiver_card_missing'
        await db.execute(
            "UPDATE user_cards SET user_id = ? WHERE user_id = ? AND card_id = ?",
            (receiver_id, sender_id, sender_card_id)
        )
        await db.execute(
            "UPDATE user_cards SET user_id = ? WHERE user_id = ? AND card_id = ?",
            (sender_id, receiver_id, receiver_card_id)
        )
        await db.execute("UPDATE trades SET status = 'accepted' WHERE trade_id = ?", (trade_id,))
        await db.commit()
        return 'ok'


async def decline_trade(trade_id: int, user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT receiver_id, status FROM trades WHERE trade_id = ?", (trade_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[1] != 'pending':
            return 'not_found'
        if user_id != row[0]:
            return 'not_receiver'
        await db.execute("UPDATE trades SET status = 'declined' WHERE trade_id = ?", (trade_id,))
        await db.commit()
        return True


async def cancel_trade(trade_id: int, user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT sender_id, status FROM trades WHERE trade_id = ?", (trade_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[1] != 'pending':
            return 'not_found'
        if user_id != row[0]:
            return 'not_sender'
        await db.execute("UPDATE trades SET status = 'cancelled' WHERE trade_id = ?", (trade_id,))
        await db.commit()
        return True


async def get_user_trades_sent(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT t.trade_id, t.receiver_id, t.sender_card_id, t.receiver_card_id, t.status,
                   r.username, r.first_name, sc.artwork_name, sc.rarity,
                   rc.artwork_name as receiver_card_name, rc.rarity as receiver_card_rarity
            FROM trades t
            LEFT JOIN users r ON t.receiver_id = r.user_id
            LEFT JOIN cards sc ON t.sender_card_id = sc.card_id
            LEFT JOIN cards rc ON t.receiver_card_id = rc.card_id
            WHERE t.sender_id = ? AND t.status = 'pending'
            ORDER BY t.created_at DESC
        """, (user_id,)) as cur:
            return await cur.fetchall()


async def get_user_by_username(username: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT user_id, username, first_name FROM users WHERE username = ?", (username,)) as cur:
            return await cur.fetchone()


# === Ежедневный бонус ===
DAILY_REWARDS = [100, 150, 200, 250, 300, 400, 500]  # legacy, не используется
DAILY_BASE_REWARD = 100
DAILY_GROWTH = 0.10


def get_daily_reward(streak: int) -> int:
    if streak < 1:
        streak = 1
    return int(round(DAILY_BASE_REWARD * (1 + DAILY_GROWTH * (streak - 1))))


async def claim_daily(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT daily_streak, last_daily_at, streak_total FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        streak, last, total = row
        streak = streak or 0
        total = total or 0
        if last:
            last_dt = datetime.fromisoformat(last)
            diff = datetime.now() - last_dt
            if diff < timedelta(hours=24):
                remaining = int((timedelta(hours=24) - diff).total_seconds())
                return ('cooldown', remaining)
            if diff < timedelta(hours=48):
                streak = streak + 1
                total = total + 1
            else:
                streak = 1
                total = 1
        else:
            streak = 1
            total = 1
        reward = get_daily_reward(streak)
        premium_bonus = await get_premium_daily_bonus(user_id)
        total_reward = await multiply_tokens_by_premium(user_id, reward + premium_bonus)
        await db.execute(
            "UPDATE users SET tokens = tokens + ?, daily_streak = ?, streak_total = ?, last_daily_at = ? WHERE user_id = ?",
            (total_reward, streak, total, datetime.now().isoformat(), user_id)
        )
        await db.commit()
        return ('ok', streak, total_reward)


async def get_daily_info(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT daily_streak, last_daily_at FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return (0, None)
        streak, last = row
        streak = streak or 0
        if last:
            last_dt = datetime.fromisoformat(last)
            diff = datetime.now() - last_dt
            if diff < timedelta(hours=24):
                remaining = int((timedelta(hours=24) - diff).total_seconds())
                return (streak, remaining)
        return (streak, None)


async def set_daily_streak(user_id: int, days: int) -> bool:
    if days < 0:
        return False
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT streak_total FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return False
        total = row[0] or 0
        await db.execute(
            "UPDATE users SET daily_streak = ?, streak_total = ?, last_daily_at = ? WHERE user_id = ?",
            (days, max(total, days), (datetime.now() - timedelta(hours=24)).isoformat(), user_id)
        )
        await db.commit()
        return True


# === Топ игроков ===
async def get_top_tokens(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT user_id, username, first_name, tokens FROM users ORDER BY tokens DESC LIMIT ?", (limit,)
        ) as cur:
            return await cur.fetchall()


async def get_top_cards(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.first_name, COUNT(DISTINCT uc.card_id) as unique_cards
            FROM users u LEFT JOIN user_cards uc ON u.user_id = uc.user_id
            GROUP BY u.user_id ORDER BY unique_cards DESC LIMIT ?
        """, (limit,)) as cur:
            return await cur.fetchall()


async def get_top_streak(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT user_id, username, first_name, daily_streak FROM users WHERE daily_streak > 0 ORDER BY daily_streak DESC LIMIT ?",
            (limit,)
        ) as cur:
            return await cur.fetchall()


async def get_user_rank(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) + 1 FROM users WHERE tokens > (SELECT tokens FROM users WHERE user_id = ?)", (user_id,)
        ) as cur:
            tokens_rank = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) + 1 FROM users u WHERE "
            "(SELECT COUNT(DISTINCT card_id) FROM user_cards WHERE user_id = u.user_id) > "
            "(SELECT COUNT(DISTINCT card_id) FROM user_cards WHERE user_id = ?)", (user_id,)
        ) as cur:
            cards_rank = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) + 1 FROM users WHERE daily_streak > (SELECT daily_streak FROM users WHERE user_id = ?)",
            (user_id,)
        ) as cur:
            streak_rank = (await cur.fetchone())[0]
        return tokens_rank, cards_rank, streak_rank


# === Достижения ===
ACHIEVEMENTS = {
    'first_card':  {'name': '🎴 Первая карточка', 'reward': 50},
    'unique_10':   {'name': '📚 10 уникальных', 'reward': 200},
    'unique_50':   {'name': '📚 50 уникальных', 'reward': 1000},
    'unique_100':  {'name': '📚 100 уникальных', 'reward': 3000},
    'first_buy':   {'name': '🛒 Первая покупка', 'reward': 50},
    'sets_20':     {'name': '🎁 20 наборов', 'reward': 200},
    'sets_100':    {'name': '🎁 100 наборов', 'reward': 1000},
    'sets_500':    {'name': '🎁 500 наборов', 'reward': 3000},
    'first_sell':  {'name': '🛍 Первая продажа', 'reward': 100},
    'win_auction': {'name': '🏆 Выигрыш аукциона', 'reward': 500},
    'pawn_sell':   {'name': '🏦 Продажа в ломбард', 'reward': 20},
    'all_cards':   {'name': '💎 Собрать всё', 'reward': 100000},
    'get_secret':  {'name': '⚫ Секретная карточка', 'reward': 2000},
    'streak_7':    {'name': '📅 7 дней подряд', 'reward': 500},
    'streak_30':   {'name': '📅 30 дней подряд', 'reward': 4000},
}


async def has_achievement(user_id: int, key: str) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM user_achievements WHERE user_id = ? AND achievement_key = ?", (user_id, key)
        ) as cur:
            return (await cur.fetchone()) is not None


async def unlock_achievement(user_id: int, key: str) -> bool:
    if await has_achievement(user_id, key):
        return False
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO user_achievements (user_id, achievement_key) VALUES (?, ?)", (user_id, key)
        )
        base_reward = ACHIEVEMENTS[key]['reward']
        reward = await multiply_tokens_by_premium(user_id, base_reward)
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (reward, user_id))
        await db.commit()
        return True


async def get_user_achievements(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT achievement_key, unlocked_at FROM user_achievements WHERE user_id = ? ORDER BY unlocked_at DESC",
            (user_id,)
        ) as cur:
            return await cur.fetchall()


async def check_achievements(user_id: int):
    unlocked = []
    if await get_user_cards_count(user_id) >= 1:
        if await unlock_achievement(user_id, 'first_card'):
            unlocked.append('first_card')
    unique = await get_user_collection_total(user_id)
    for key, threshold in (('unique_10', 10), ('unique_50', 50), ('unique_100', 100)):
        if unique >= threshold:
            if await unlock_achievement(user_id, key):
                unlocked.append(key)
    total = await get_total_cards_count()
    if total > 0 and unique >= total:
        if await unlock_achievement(user_id, 'all_cards'):
            unlocked.append('all_cards')
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT 1 FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? AND c.rarity = 'secret' LIMIT 1
        """, (user_id,)) as cur:
            has_secret = await cur.fetchone() is not None
        async with db.execute(
            "SELECT COALESCE(sets_opened, 0), COALESCE(streak_total, 0) FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        sets_opened, streak_total = row if row else (0, 0)
    if has_secret:
        if await unlock_achievement(user_id, 'get_secret'):
            unlocked.append('get_secret')
    for key, threshold in (('sets_20', 20), ('sets_100', 100), ('sets_500', 500)):
        if sets_opened >= threshold:
            if await unlock_achievement(user_id, key):
                unlocked.append(key)
    for key, threshold in (('streak_7', 7), ('streak_30', 30)):
        if streak_total >= threshold:
            if await unlock_achievement(user_id, key):
                unlocked.append(key)
    return unlocked


# === Ежедневные задания ===
DAILY_TASKS = {
    'first_card_today': {'name': '🎴 Получить первую карточку сегодня', 'reward': 50},
    'three_cards_today': {'name': '🎴 Получить 3 карточки сегодня', 'reward': 150},
    'open_set_today': {'name': '🎁 Открыть любой набор сегодня', 'reward': 70},
    'pawn_sell_today': {'name': '🏦 Продать карточку в ломбард', 'reward': 20},
    'buy_shop_today': {'name': '🛒 Купить что-то в магазине', 'reward': 50},
    'auction_bid_today': {'name': '🏆 Сделать ставку на аукционе', 'reward': 300},
    'invite_friend_today': {'name': '👥 Пригласить друга', 'reward': 500},
    'claim_daily_today': {'name': '🎁 Забрать ежедневную награду', 'reward': 20},
}
DAILY_ALL_TASKS_REWARD = 500


def get_msk_date():
    msk = timezone(timedelta(hours=3))
    return datetime.now(msk).strftime('%Y-%m-%d')


async def reset_daily_tasks_if_needed(user_id: int):
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_daily_task_reset FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] != today:
            await db.execute(
                "UPDATE users SET last_daily_task_reset = ?, cards_today = 0 WHERE user_id = ?", (today, user_id)
            )
            await db.commit()


async def complete_daily_task(user_id: int, task_key: str) -> bool:
    today = get_msk_date()
    await reset_daily_tasks_if_needed(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM daily_tasks WHERE user_id = ? AND task_key = ? AND task_date = ?",
            (user_id, task_key, today)
        ) as cur:
            if await cur.fetchone():
                return False
        await db.execute(
            "INSERT INTO daily_tasks (user_id, task_key, task_date) VALUES (?, ?, ?)", (user_id, task_key, today)
        )
        base_reward = DAILY_TASKS[task_key]['reward']
        reward = await multiply_tokens_by_premium(user_id, base_reward)
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (reward, user_id))
        await db.commit()
        return True


async def increment_cards_today(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET cards_today = COALESCE(cards_today, 0) + 1 WHERE user_id = ?", (user_id,)
        )
        await db.commit()


async def get_cards_today(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT cards_today FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else 0


async def get_daily_tasks_status(user_id: int):
    today = get_msk_date()
    await reset_daily_tasks_if_needed(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT task_key FROM daily_tasks WHERE user_id = ? AND task_date = ?", (user_id, today)
        ) as cur:
            completed = {row[0] for row in await cur.fetchall()}
        return {key: key in completed for key in DAILY_TASKS}


async def check_all_daily_tasks_completed(user_id: int) -> bool:
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(DISTINCT task_key) FROM daily_tasks WHERE user_id = ? AND task_date = ?", (user_id, today)
        ) as cur:
            count = (await cur.fetchone())[0]
        return count >= len(DAILY_TASKS)


async def claim_all_daily_bonus(user_id: int) -> bool:
    if await check_all_daily_tasks_completed(user_id):
        today = get_msk_date()
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT 1 FROM daily_tasks WHERE user_id = ? AND task_key = 'all_tasks_bonus' AND task_date = ?",
                (user_id, today)
            ) as cur:
                if await cur.fetchone():
                    return False
            await db.execute(
                "INSERT INTO daily_tasks (user_id, task_key, task_date) VALUES (?, ?, ?)",
                (user_id, 'all_tasks_bonus', today)
            )
            reward = await multiply_tokens_by_premium(user_id, DAILY_ALL_TASKS_REWARD)
            await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (reward, user_id))
            await db.commit()
            return True
    return False


# === Подарки ===
async def can_send_gift(user_id: int) -> bool:
    hours = await get_gift_cooldown_hours(user_id)
    if hours == 0:
        return True
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_gift_sent_at FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            return True
        last = datetime.fromisoformat(row[0])
        return datetime.now() - last >= timedelta(hours=hours)


async def get_gift_cooldown(user_id: int) -> int:
    hours = await get_gift_cooldown_hours(user_id)
    if hours == 0:
        return 0
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_gift_sent_at FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            return 0
        last = datetime.fromisoformat(row[0])
        diff = timedelta(hours=hours) - (datetime.now() - last)
        return max(0, int(diff.total_seconds()))


async def create_gift(sender_id: int, receiver_id: int, items: dict, tokens: int, message: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "INSERT INTO gifts (sender_id, receiver_id, items, tokens, message) VALUES (?, ?, ?, ?, ?)",
            (sender_id, receiver_id, json.dumps(items), tokens, message)
        )
        await db.execute(
            "UPDATE users SET last_gift_sent_at = ? WHERE user_id = ?", (datetime.now().isoformat(), sender_id)
        )
        await db.commit()
        return cur.lastrowid


async def get_pending_gifts_for_user(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT g.gift_id, g.sender_id, g.items, g.tokens, g.message, g.created_at, s.username, s.first_name
            FROM gifts g LEFT JOIN users s ON g.sender_id = s.user_id
            WHERE g.receiver_id = ? AND g.status = 'pending'
            ORDER BY g.created_at DESC
        """, (user_id,)) as cur:
            rows = await cur.fetchall()
        return [(gid, sid, json.loads(items), tokens, msg, created, uname, fname)
                for gid, sid, items, tokens, msg, created, uname, fname in rows]


async def accept_gift(gift_id: int, user_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT sender_id, receiver_id, items, tokens, status FROM gifts WHERE gift_id = ?", (gift_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[4] != 'pending':
            return {'success': False, 'reason': 'not_found'}
        sender_id, receiver_id, items_json, tokens, _ = row
        if user_id != receiver_id:
            return {'success': False, 'reason': 'not_receiver'}
        items = json.loads(items_json)
        for item, count in items.items():
            if item == 'tokens':
                await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (count, user_id))
            elif item in ('propusk', 'package'):
                col = 'propusk_count' if item == 'propusk' else 'package_count'
                await db.execute(f"UPDATE users SET {col} = {col} + ? WHERE user_id = ?", (count, user_id))
            elif item in ('timer', 'golden_timer'):
                col = 'has_timer' if item == 'timer' else 'has_golden_timer'
                await db.execute(f"UPDATE users SET {col} = 1 WHERE user_id = ?", (user_id,))
            elif item.startswith('set_'):
                await db.execute(f"UPDATE users SET {item} = {item} + ? WHERE user_id = ?", (count, user_id))
            elif item.startswith('case_'):
                await db.execute(f"UPDATE users SET {item} = {item} + ? WHERE user_id = ?", (count, user_id))
        await db.execute("UPDATE gifts SET status = 'accepted' WHERE gift_id = ?", (gift_id,))
        await db.commit()
        return {'success': True, 'items': items, 'tokens': tokens}


async def decline_gift(gift_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT receiver_id, status FROM gifts WHERE gift_id = ?", (gift_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[1] != 'pending':
            return False
        if user_id != row[0]:
            return False
        await db.execute("UPDATE gifts SET status = 'declined' WHERE gift_id = ?", (gift_id,))
        await db.commit()
        return True


# === Экспедиция ===
async def can_expedition(user_id: int) -> tuple:
    hours = await get_expedition_cooldown_hours(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_expedition_at FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            return (True, 0)
        last = datetime.fromisoformat(row[0])
        diff = timedelta(hours=hours) - (datetime.now() - last)
        if diff.total_seconds() <= 0:
            return (True, 0)
        return (False, int(diff.total_seconds()))


async def set_expedition_time(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET last_expedition_at = ? WHERE user_id = ?", (datetime.now().isoformat(), user_id)
        )
        await db.commit()


async def get_mage_boost(user_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT mage_boost FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return bool(row[0]) if row else False


async def set_mage_boost(user_id: int, value: bool):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE users SET mage_boost = ? WHERE user_id = ?", (int(value), user_id))
        await db.commit()


async def add_darbi_debt_cooldown(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_collect_at FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if row and row[0]:
            last = datetime.fromisoformat(row[0])
            new_time = last + timedelta(hours=24)
        else:
            new_time = datetime.now() + timedelta(hours=24)
        await db.execute("UPDATE users SET last_collect_at = ? WHERE user_id = ?", (new_time.isoformat(), user_id))
        await db.commit()


async def reset_collect_cooldown(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE users SET last_collect_at = NULL WHERE user_id = ?", (user_id,))
        await db.commit()


async def get_expedition_shop_items():
    from config import ITEM_NAMES, ITEM_PRICES, SETS, CASES
    items = []
    for key in ('propusk', 'timer', 'golden_timer', 'package'):
        items.append(('shop', key, ITEM_NAMES[key], ITEM_PRICES[key]))
    for key, cfg in SETS.items():
        items.append(('set', key, cfg['name'], cfg['price']))
    for key, cfg in CASES.items():
        items.append(('case', key, cfg['name'], cfg['price']))
    return items


# === Премиум ===
async def get_premium_level(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT premium_level, premium_until FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return 0
        level, until = row
        if not level or level <= 0:
            return 0
        if until and until != '':
            try:
                if datetime.fromisoformat(until) < datetime.now():
                    await db.execute(
                        "UPDATE users SET premium_level = 0, premium_until = '' WHERE user_id = ?", (user_id,)
                    )
                    await db.commit()
                    return 0
            except Exception:
                pass
        return level


async def set_forced_card(user_id: int, card_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE users SET forced_card_id = ? WHERE user_id = ?", (card_id, user_id))
        await db.commit()


async def get_forced_card(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT forced_card_id FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else 0


async def clear_forced_card(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE users SET forced_card_id = 0 WHERE user_id = ?", (user_id,))
        await db.commit()


async def set_premium(user_id: int, level: int, days: int = None):
    if days is not None:
        until = (datetime.now() + timedelta(days=days)).isoformat()
    else:
        until = ''
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET premium_level = ?, premium_until = ? WHERE user_id = ?", (level, until, user_id)
        )
        await db.commit()


async def reset_expired_premiums():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        now = datetime.now().isoformat()
        await db.execute(
            "UPDATE users SET premium_level = 0, premium_until = '' WHERE premium_level > 0 AND premium_until != '' AND premium_until <= ?",
            (now,)
        )
        await db.commit()


def get_premium_token_multiplier(level: int) -> int:
    return 2 if level >= 3 else 1


def get_premium_commission_rate(level: int) -> float:
    return 0 if level >= 1 else 0.10


async def apply_rarity_bonus(weights_dict: dict, level: int) -> dict:
    if level <= 0:
        return weights_dict
    bonus = PREMIUM_RARITY_BONUS.get(level, {})
    result = dict(weights_dict)
    for rarity, add in bonus.items():
        if rarity in result and add > 0:
            result[rarity] = result[rarity] + add
    return result


async def get_premium_daily_bonus(user_id: int) -> int:
    level = await get_premium_level(user_id)
    return PREMIUM_DAILY_BONUS.get(level, 0)


async def get_expedition_cooldown_hours(user_id: int) -> int:
    level = await get_premium_level(user_id)
    return PREMIUM_EXPEDITION_HOURS.get(level, 24)


async def get_gift_cooldown_hours(user_id: int) -> int:
    level = await get_premium_level(user_id)
    return PREMIUM_GIFT_HOURS.get(level, 48)


async def get_listing_limit(user_id: int):
    level = await get_premium_level(user_id)
    return PREMIUM_LISTING_LIMIT.get(level, 5)


async def multiply_tokens_by_premium(user_id: int, amount: int) -> int:
    level = await get_premium_level(user_id)
    return amount * get_premium_token_multiplier(level)


# === Промокоды ===
PROMO_REWARD_TYPES = {
    'tokens': '💰 Токены',
    'propusk': '⚡ Пропуски',
    'timer': '⏱️ Таймер',
    'golden_timer': '⏳ Золотой таймер',
    'package': '📦 Пакеты',
    'set_budget': '🟤 Бюджетный набор',
    'set_standard': '⚪ Стандартный набор',
    'set_premium': '🔵 Премиум набор',
    'set_collection': '🟣 Коллекционный набор',
    'set_unique': '🟡 Уникальный набор',
    'case_wood': '🪵 Деревянный кейс',
    'case_iron': '⚙️ Железный кейс',
    'case_bronze': '🥉 Бронзовый кейс',
    'case_silver': '🥈 Серебряный кейс',
    'case_gold': '🥇 Золотой кейс',
    'case_crystal': '💎 Кристальный кейс',
    'premium_1': '💎 Премиум уровень 1',
    'premium_2': '💎 Премиум уровень 2',
    'premium_3': '💎 Премиум уровень 3',
    'random_card': '🎴 Случайная карточка',
}


async def migrate_promo():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS promo_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                reward_type TEXT NOT NULL,
                reward_value INTEGER NOT NULL,
                max_uses INTEGER DEFAULT 0,
                used_count INTEGER DEFAULT 0,
                expires_at TIMESTAMP DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS promo_uses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


def generate_promo_code(length: int = 8) -> str:
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(length))


async def create_promo_code(code: str, reward_type: str, reward_value: int, max_uses: int, expires_days: int) -> str:
    if expires_days > 0:
        expires_at = (datetime.now() + timedelta(days=expires_days)).isoformat()
    else:
        expires_at = ''
    async with aiosqlite.connect(DATABASE_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO promo_codes (code, reward_type, reward_value, max_uses, expires_at) VALUES (?, ?, ?, ?, ?)",
                (code.upper(), reward_type, reward_value, max_uses, expires_at)
            )
            await db.commit()
            return 'ok'
        except aiosqlite.IntegrityError:
            return 'exists'


async def get_promo_code(code: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT id, code, reward_type, reward_value, max_uses, used_count, expires_at FROM promo_codes WHERE code = ?",
            (code.upper(),)
        ) as cur:
            return await cur.fetchone()


async def is_promo_used_by_user(user_id: int, code: str) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM promo_uses WHERE user_id = ? AND code = ?", (user_id, code.upper())
        ) as cur:
            return (await cur.fetchone()) is not None


async def activate_promo_code(user_id: int, code: str) -> dict:
    promo = await get_promo_code(code)
    if not promo:
        return {'success': False, 'reason': 'not_found'}
    pid, pcode, reward_type, reward_value, max_uses, used_count, expires_at = promo
    if expires_at and expires_at != '':
        try:
            if datetime.fromisoformat(expires_at) < datetime.now():
                return {'success': False, 'reason': 'expired'}
        except Exception:
            pass
    if await is_promo_used_by_user(user_id, code):
        return {'success': False, 'reason': 'already_used'}
    if max_uses > 0 and used_count >= max_uses:
        return {'success': False, 'reason': 'limit'}
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await apply_promo_reward(db, user_id, reward_type, reward_value)
        await db.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE id = ?", (pid,))
        await db.execute("INSERT INTO promo_uses (user_id, code) VALUES (?, ?)", (user_id, code.upper()))
        await db.commit()
    return {'success': True, 'reward_type': reward_type, 'reward_value': reward_value}


async def apply_promo_reward(db, user_id: int, reward_type: str, reward_value: int):
    from config import NY_NG_NAMES
    ng_ph = ",".join("?" * len(NY_NG_NAMES))
    if reward_type == 'tokens':
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (reward_value, user_id))
    elif reward_type == 'propusk':
        await db.execute("UPDATE users SET propusk_count = propusk_count + ? WHERE user_id = ?", (reward_value, user_id))
    elif reward_type == 'timer':
        await db.execute("UPDATE users SET has_timer = 1 WHERE user_id = ?", (user_id,))
    elif reward_type == 'golden_timer':
        await db.execute("UPDATE users SET has_golden_timer = 1 WHERE user_id = ?", (user_id,))
    elif reward_type == 'package':
        await db.execute("UPDATE users SET package_count = package_count + ? WHERE user_id = ?", (reward_value, user_id))
    elif reward_type.startswith('set_'):
        await db.execute(f"UPDATE users SET {reward_type} = {reward_type} + ? WHERE user_id = ?", (reward_value, user_id))
    elif reward_type.startswith('case_'):
        await db.execute(f"UPDATE users SET {reward_type} = {reward_type} + ? WHERE user_id = ?", (reward_value, user_id))
    elif reward_type.startswith('premium_'):
        level = int(reward_type.split('_')[1])
        days = reward_value if reward_value > 0 else None
        if days is not None:
            until = (datetime.now() + timedelta(days=days)).isoformat()
        else:
            until = ''
        await db.execute(
            "UPDATE users SET premium_level = ?, premium_until = ? WHERE user_id = ?", (level, until, user_id)
        )
    elif reward_type == 'random_card':
        from config import RARITY_ORDER
        base_order = [r for r in RARITY_ORDER if r not in COLLECT_ONLY_RARITIES]
        min_rarity_idx = min(reward_value, len(base_order) - 1)
        allowed = base_order[:min_rarity_idx + 1]
        placeholders = ",".join("?" * len(allowed))
        async with db.execute(
            f"SELECT card_id FROM cards WHERE rarity IN ({placeholders}) AND artwork_name NOT IN ({ng_ph}) ORDER BY RANDOM() LIMIT 1",
            allowed + NY_NG_NAMES
        ) as cur:
            row = await cur.fetchone()
        if row:
            await db.execute("INSERT INTO user_cards (user_id, card_id) VALUES (?, ?)", (user_id, row[0]))


async def get_all_promo_codes(offset: int = 0, limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT id, code, reward_type, reward_value, max_uses, used_count, expires_at FROM promo_codes ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ) as cur:
            return await cur.fetchall()


async def count_promo_codes():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM promo_codes") as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def delete_promo_code(promo_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM promo_codes WHERE id = ?", (promo_id,))
        await db.commit()


# === Ивенты: сезонные карточки и распродажи ===
async def migrate_events():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS seasonal_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                card_id INTEGER NOT NULL,
                chance REAL NOT NULL DEFAULT 10.0,
                starts_at TIMESTAMP NOT NULL,
                ends_at TIMESTAMP NOT NULL,
                active INTEGER DEFAULT 1,
                FOREIGN KEY (card_id) REFERENCES cards(card_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                discount_percent INTEGER NOT NULL,
                starts_at TIMESTAMP NOT NULL,
                ends_at TIMESTAMP NOT NULL,
                active INTEGER DEFAULT 1
            )
        """)
        await db.commit()


async def migrate_sales_type():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        try:
            await db.execute("ALTER TABLE sales ADD COLUMN sale_type TEXT DEFAULT 'shop'")
        except aiosqlite.OperationalError:
            pass
        await db.commit()


async def get_active_seasonal_events() -> list:
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT id, name, card_id, chance, starts_at, ends_at
            FROM seasonal_events
            WHERE active = 1 AND starts_at <= ? AND ends_at > ?
        """, (now, now)) as cur:
            return await cur.fetchall()


async def create_seasonal_event(name: str, card_id: int, chance: float, starts_at: str, ends_at: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "INSERT INTO seasonal_events (name, card_id, chance, starts_at, ends_at) VALUES (?, ?, ?, ?, ?)",
            (name, card_id, chance, starts_at, ends_at)
        )
        await db.commit()
        return cur.lastrowid


async def get_all_seasonal_events():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT s.id, s.name, s.card_id, s.chance, s.starts_at, s.ends_at, s.active, c.artwork_name, c.rarity
            FROM seasonal_events s LEFT JOIN cards c ON s.card_id = c.card_id
            ORDER BY s.id DESC
        """) as cur:
            return await cur.fetchall()


async def toggle_seasonal_event(event_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT active FROM seasonal_events WHERE id = ?", (event_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return False
        new_active = 1 - row[0]
        await db.execute("UPDATE seasonal_events SET active = ? WHERE id = ?", (new_active, event_id))
        await db.commit()
        return True


async def delete_seasonal_event(event_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM seasonal_events WHERE id = ?", (event_id,))
        await db.commit()


async def get_active_sale(sale_type: str = None):
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if sale_type:
            async with db.execute("""
                SELECT id, name, discount_percent, starts_at, ends_at, sale_type
                FROM sales
                WHERE active = 1 AND starts_at <= ? AND ends_at > ?
                  AND (sale_type = ? OR sale_type = 'all')
                ORDER BY id DESC LIMIT 1
            """, (now, now, sale_type)) as cur:
                row = await cur.fetchone()
        else:
            async with db.execute("""
                SELECT id, name, discount_percent, starts_at, ends_at, sale_type
                FROM sales
                WHERE active = 1 AND starts_at <= ? AND ends_at > ?
                ORDER BY id DESC LIMIT 1
            """, (now, now)) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        return {
            'id': row[0], 'name': row[1], 'discount': row[2],
            'starts_at': row[3], 'ends_at': row[4], 'sale_type': row[5]
        }


async def create_sale(name: str, discount: int, starts_at: str, ends_at: str, sale_type: str = 'shop') -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        if sale_type == 'all':
            await db.execute("UPDATE sales SET active = 0")
        else:
            await db.execute(
                "UPDATE sales SET active = 0 WHERE sale_type = ? OR sale_type = 'all'", (sale_type,)
            )
        cur = await db.execute(
            "INSERT INTO sales (name, discount_percent, starts_at, ends_at, sale_type) VALUES (?, ?, ?, ?, ?)",
            (name, discount, starts_at, ends_at, sale_type)
        )
        await db.commit()
        return cur.lastrowid


async def get_all_sales():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT id, name, discount_percent, starts_at, ends_at, active, sale_type FROM sales ORDER BY id DESC"
        ) as cur:
            return await cur.fetchall()


async def delete_sale(sale_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM sales WHERE id = ?", (sale_id,))
        await db.commit()


def apply_sale_discount(price: int, sale: dict) -> int:
    if not sale:
        return price
    return max(1, int(price * (100 - sale['discount']) / 100))


# === Турниры ===
async def migrate_tournaments():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tournaments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                starts_at TIMESTAMP NOT NULL,
                ends_at TIMESTAMP NOT NULL,
                status TEXT DEFAULT 'active',
                prize_1 INTEGER DEFAULT 1000,
                prize_2 INTEGER DEFAULT 500,
                prize_3 INTEGER DEFAULT 250,
                points_config TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tournament_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tournament_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                score INTEGER DEFAULT 0,
                UNIQUE(tournament_id, user_id)
            )
        """)
        await db.commit()


async def create_tournament(name: str, starts_at: str, ends_at: str, prize_1: int, prize_2: int, prize_3: int, points_config: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "INSERT INTO tournaments (name, starts_at, ends_at, prize_1, prize_2, prize_3, points_config) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, starts_at, ends_at, prize_1, prize_2, prize_3, points_config)
        )
        await db.commit()
        return cur.lastrowid


async def get_active_tournament():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT id, name, starts_at, ends_at, status, prize_1, prize_2, prize_3, points_config
            FROM tournaments WHERE status = 'active' AND starts_at <= ? AND ends_at > ?
            ORDER BY id DESC LIMIT 1
        """, (now, now)) as cur:
            return await cur.fetchone()


async def get_all_tournaments():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT id, name, starts_at, ends_at, status, prize_1, prize_2, prize_3
            FROM tournaments ORDER BY id DESC
        """) as cur:
            return await cur.fetchall()


async def get_tournament_leaderboard(tournament_id: int, limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT ts.user_id, ts.score, u.username, u.first_name
            FROM tournament_scores ts LEFT JOIN users u ON ts.user_id = u.user_id
            WHERE ts.tournament_id = ?
            ORDER BY ts.score DESC LIMIT ?
        """, (tournament_id, limit)) as cur:
            return await cur.fetchall()


async def get_user_tournament_score(tournament_id: int, user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT score FROM tournament_scores WHERE tournament_id = ? AND user_id = ?", (tournament_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def add_tournament_score(tournament_id: int, user_id: int, points: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT score FROM tournament_scores WHERE tournament_id = ? AND user_id = ?", (tournament_id, user_id)
        ) as cur:
            row = await cur.fetchone()
        if row:
            await db.execute(
                "UPDATE tournament_scores SET score = score + ? WHERE tournament_id = ? AND user_id = ?",
                (points, tournament_id, user_id)
            )
        else:
            await db.execute(
                "INSERT INTO tournament_scores (tournament_id, user_id, score) VALUES (?, ?, ?)",
                (tournament_id, user_id, points)
            )
        await db.commit()


async def finalize_tournament(tournament_id: int, bot=None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT prize_1, prize_2, prize_3, status FROM tournaments WHERE id = ?", (tournament_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[3] != 'active':
            return None
        p1, p2, p3, _ = row
        leaderboard = await get_tournament_leaderboard(tournament_id, 3)
        prizes = [p1, p2, p3]
        results = []
        for i, (uid, score, username, fname) in enumerate(leaderboard):
            prize = prizes[i] if i < len(prizes) else 0
            if prize > 0:
                await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (prize, uid))
                results.append((uid, score, prize, i + 1))
                if bot:
                    try:
                        await bot.send_message(
                            uid,
                            f"🏆 <b>Турнир завершён!</b>\n\nТы занял <b>{i + 1} место</b>!\nНаграда: <b>{prize}</b> 🪙",
                            parse_mode="HTML"
                        )
                    except Exception:
                        pass
        await db.execute("UPDATE tournaments SET status = 'finished' WHERE id = ?", (tournament_id,))
        await db.commit()
        return results


async def delete_tournament(tournament_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM tournament_scores WHERE tournament_id = ?", (tournament_id,))
        await db.execute("DELETE FROM tournaments WHERE id = ?", (tournament_id,))
        await db.commit()


async def get_finished_tournaments_to_finalize():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT id FROM tournaments WHERE status = 'active' AND ends_at <= ?", (now,)) as cur:
            return [r[0] for r in await cur.fetchall()]


# === Лотерея ===
async def migrate_lotteries():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS lotteries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                ticket_price INTEGER NOT NULL,
                draw_at TIMESTAMP NOT NULL,
                status TEXT DEFAULT 'active',
                prize_type TEXT NOT NULL,
                prize_value INTEGER NOT NULL,
                prize_detail TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS lottery_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lottery_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                quantity INTEGER DEFAULT 1,
                UNIQUE(lottery_id, user_id)
            )
        """)
        await db.commit()


async def create_lottery(name: str, ticket_price: int, draw_at: str, prize_type: str, prize_value: int, prize_detail: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "INSERT INTO lotteries (name, ticket_price, draw_at, prize_type, prize_value, prize_detail) VALUES (?, ?, ?, ?, ?, ?)",
            (name, ticket_price, draw_at, prize_type, prize_value, prize_detail)
        )
        await db.commit()
        return cur.lastrowid


async def get_active_lottery():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT id, name, ticket_price, draw_at, status, prize_type, prize_value, prize_detail
            FROM lotteries WHERE status = 'active' AND draw_at > ?
            ORDER BY id DESC LIMIT 1
        """, (now,)) as cur:
            return await cur.fetchone()


async def get_all_lotteries():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT id, name, ticket_price, draw_at, status, prize_type, prize_value
            FROM lotteries ORDER BY id DESC
        """) as cur:
            return await cur.fetchall()


async def buy_lottery_ticket(lottery_id: int, user_id: int, quantity: int = 1) -> str:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT ticket_price, status FROM lotteries WHERE id = ?", (lottery_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[1] != 'active':
            return 'no_lottery'
        price = row[0] * quantity
        async with db.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,)) as cur:
            bal = await cur.fetchone()
        if not bal or bal[0] < price:
            return 'no_money'
        await db.execute("UPDATE users SET tokens = tokens - ? WHERE user_id = ?", (price, user_id))
        async with db.execute(
            "SELECT quantity FROM lottery_tickets WHERE lottery_id = ? AND user_id = ?", (lottery_id, user_id)
        ) as cur:
            existing = await cur.fetchone()
        if existing:
            await db.execute(
                "UPDATE lottery_tickets SET quantity = quantity + ? WHERE lottery_id = ? AND user_id = ?",
                (quantity, lottery_id, user_id)
            )
        else:
            await db.execute(
                "INSERT INTO lottery_tickets (lottery_id, user_id, quantity) VALUES (?, ?, ?)",
                (lottery_id, user_id, quantity)
            )
        await db.commit()
        return 'ok'


async def get_user_lottery_tickets(lottery_id: int, user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT quantity FROM lottery_tickets WHERE lottery_id = ? AND user_id = ?", (lottery_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def get_lottery_buyers(lottery_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT lt.user_id, lt.quantity, u.username, u.first_name
            FROM lottery_tickets lt LEFT JOIN users u ON lt.user_id = u.user_id
            WHERE lt.lottery_id = ?
            ORDER BY lt.quantity DESC
        """, (lottery_id,)) as cur:
            return await cur.fetchall()


async def get_total_lottery_tickets(lottery_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM lottery_tickets WHERE lottery_id = ?", (lottery_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def finalize_lottery(lottery_id: int, bot=None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT prize_type, prize_value, prize_detail, status FROM lotteries WHERE id = ?", (lottery_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[3] != 'active':
            return None
        prize_type, prize_value, prize_detail, _ = row
        buyers = await get_lottery_buyers(lottery_id)
        if not buyers:
            await db.execute("UPDATE lotteries SET status = 'no_buyers' WHERE id = ?", (lottery_id,))
            await db.commit()
            return {'winner': None, 'prize_type': prize_type}
        ticket_pool = []
        for uid, qty, _, _ in buyers:
            ticket_pool.extend([uid] * qty)
        winner_id = random.choice(ticket_pool)
        await apply_lottery_prize(db, winner_id, prize_type, prize_value, prize_detail)
        await db.execute("UPDATE lotteries SET status = 'finished' WHERE id = ?", (lottery_id,))
        await db.commit()
        if bot:
            try:
                await bot.send_message(
                    winner_id,
                    f"🎉 <b>Поздравляем! Ты выиграл в лотерее!</b>\n\nПриз: {prize_detail or prize_type} ({prize_value})",
                    parse_mode="HTML"
                )
            except Exception:
                pass
        return {'winner': winner_id, 'prize_type': prize_type, 'prize_value': prize_value}


async def apply_lottery_prize(db, user_id: int, prize_type: str, prize_value: int, prize_detail: str):
    if prize_type == 'tokens':
        await db.execute("UPDATE users SET tokens = tokens + ? WHERE user_id = ?", (prize_value, user_id))
    elif prize_type == 'propusk':
        await db.execute("UPDATE users SET propusk_count = propusk_count + ? WHERE user_id = ?", (prize_value, user_id))
    elif prize_type == 'package':
        await db.execute("UPDATE users SET package_count = package_count + ? WHERE user_id = ?", (prize_value, user_id))
    elif prize_type.startswith('set_'):
        await db.execute(f"UPDATE users SET {prize_type} = {prize_type} + ? WHERE user_id = ?", (prize_value, user_id))
    elif prize_type.startswith('case_'):
        await db.execute(f"UPDATE users SET {prize_type} = {prize_type} + ? WHERE user_id = ?", (prize_value, user_id))
    elif prize_type.startswith('premium_'):
        level = int(prize_type.split('_')[1])
        days = prize_value if prize_value > 0 else None
        until = (datetime.now() + timedelta(days=days)).isoformat() if days else ''
        await db.execute(
            "UPDATE users SET premium_level = ?, premium_until = ? WHERE user_id = ?", (level, until, user_id)
        )


async def delete_lottery(lottery_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM lottery_tickets WHERE lottery_id = ?", (lottery_id,))
        await db.execute("DELETE FROM lotteries WHERE id = ?", (lottery_id,))
        await db.commit()


async def get_finished_lotteries_to_finalize():
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT id FROM lotteries WHERE status = 'active' AND draw_at <= ?", (now,)) as cur:
            return [r[0] for r in await cur.fetchall()]


# === Новогодний ивент ===
async def migrate_ny():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_users (
                user_id INTEGER PRIMARY KEY,
                snowflakes INTEGER DEFAULT 0,
                tasks_total INTEGER DEFAULT 0,
                throws_date TEXT DEFAULT '',
                throws_today INTEGER DEFAULT 0,
                last_task_reset TEXT DEFAULT ''
            )
        """)
        try:
            await db.execute("ALTER TABLE ny_users ADD COLUMN throws_total INTEGER DEFAULT 0")
        except aiosqlite.OperationalError:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_items (
                user_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                count INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, item_key)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_trees (
                user_id INTEGER PRIMARY KEY,
                slots TEXT DEFAULT '[]',
                garland INTEGER DEFAULT 0,
                star INTEGER DEFAULT 0,
                rate INTEGER DEFAULT 1,
                pending INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT ''
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_tasks (
                user_id INTEGER NOT NULL,
                task_key TEXT NOT NULL,
                task_date TEXT NOT NULL,
                PRIMARY KEY (user_id, task_key, task_date)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_snow_targets (
                thrower_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                throw_date TEXT NOT NULL,
                count INTEGER DEFAULT 0,
                PRIMARY KEY (thrower_id, target_id, throw_date)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ny_event (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                status TEXT DEFAULT 'off'
            )
        """)
        await db.execute("INSERT OR IGNORE INTO ny_event (id, status) VALUES (1, 'off')")
        # Жетоны победителя и шкатулки
        async with db.execute("PRAGMA table_info(ny_users)") as cur:
            columns = [row[1] for row in await cur.fetchall()]
        if 'winner_tokens' not in columns:
            await db.execute("ALTER TABLE ny_users ADD COLUMN winner_tokens INTEGER DEFAULT 0")
        if 'chests' not in columns:
            await db.execute("ALTER TABLE ny_users ADD COLUMN chests INTEGER DEFAULT 0")
        await db.commit()

async def migrate_pvp_event():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pvp_event (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                status TEXT DEFAULT 'off'
            )
        """)
        await db.execute("INSERT OR IGNORE INTO pvp_event (id, status) VALUES (1, 'off')")
        await db.commit()

async def pvp_status() -> str:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT status FROM pvp_event WHERE id = 1") as cur:
            row = await cur.fetchone()
            return row[0] if row else 'off'

async def pvp_set_status(new_status: str):
    if new_status not in ('off', 'test', 'live'):
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE pvp_event SET status = ? WHERE id = 1", (new_status,))
        await db.commit()

async def pvp_available(user_id: int) -> bool:
    from config import ADMIN_IDS
    ny_st = await ny_status()
    if ny_st not in ('live', 'test'):
        return False
    pvp_st = await pvp_status()
    if pvp_st == 'live':
        return True
    if pvp_st == 'test':
        return user_id in ADMIN_IDS
    return False

async def ny_status() -> str:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT status FROM ny_event WHERE id = 1") as cur:
            row = await cur.fetchone()
            return row[0] if row else 'off'


async def ny_set_status(new_status: str):
    if new_status not in ('off', 'test', 'paused', 'live'):
        return
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE ny_event SET status = ? WHERE id = 1", (new_status,))
        if new_status in ('live', 'test'):
            await db.execute(
                "UPDATE ny_trees SET updated_at = ?", (datetime.now().isoformat(),)
            )
        await db.commit()


async def ny_available(user_id: int) -> bool:
    from config import ADMIN_IDS
    st = await ny_status()
    if st == 'live':
        return True
    if st == 'test':
        return user_id in ADMIN_IDS
    return False


async def ny_ensure(user_id: int):
    from config import NY_TREE_SLOTS, NY_TREE_BASE_RATE
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO ny_users (user_id) VALUES (?)", (user_id,))
        await db.execute(
            "INSERT OR IGNORE INTO ny_trees (user_id, slots, rate, updated_at) VALUES (?, ?, ?, ?)",
            (user_id, json.dumps([None] * NY_TREE_SLOTS), NY_TREE_BASE_RATE, datetime.now().isoformat())
        )
        await db.commit()


async def ny_get_snow(user_id: int) -> int:
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT snowflakes FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            return (await cur.fetchone())[0] or 0


async def ny_add_snow(user_id: int, n: int):
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE ny_users SET snowflakes = snowflakes + ? WHERE user_id = ?", (n, user_id))
        await db.commit()


async def ny_spend_snow(user_id: int, n: int) -> bool:
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT snowflakes FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] < n:
            return False
        await db.execute("UPDATE ny_users SET snowflakes = snowflakes - ? WHERE user_id = ?", (n, user_id))
        await db.commit()
        return True


async def ny_get_item(user_id: int, key: str) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT count FROM ny_items WHERE user_id = ? AND item_key = ?", (user_id, key)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def ny_add_item(user_id: int, key: str, n: int):
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO ny_items (user_id, item_key, count) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, item_key) DO UPDATE SET count = count + ?",
            (user_id, key, n, n)
        )
        await db.commit()


async def ny_spend_item(user_id: int, key: str, n: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT count FROM ny_items WHERE user_id = ? AND item_key = ?", (user_id, key)
        ) as cur:
            row = await cur.fetchone()
        if not row or row[0] < n:
            return False
        await db.execute(
            "UPDATE ny_items SET count = count - ? WHERE user_id = ? AND item_key = ?", (n, user_id, key)
        )
        await db.commit()
        return True


async def _ny_has_bell(db, user_id: int) -> bool:
    async with db.execute(
        "SELECT count FROM ny_items WHERE user_id = ? AND item_key = 'bell'", (user_id,)
    ) as cur:
        row = await cur.fetchone()
        return bool(row and row[0] > 0)


def _ny_rate(slots, garland, star) -> int:
    from config import NY_TREE_BASE_RATE, NY_BALL_RATE, NY_GARLAND_RATE, NY_STAR_RATE
    rate = NY_TREE_BASE_RATE
    for s in slots:
        if s:
            rate += NY_BALL_RATE.get(s, 0)
    if garland:
        rate += NY_GARLAND_RATE
    if star:
        rate += NY_STAR_RATE
    return rate


async def _ny_accrue(db, user_id: int):
    from config import NY_TREE_CAP_HOURS
    st = await ny_status()
    if st in ('off', 'paused'):
        return
    async with db.execute(
        "SELECT rate, pending, updated_at FROM ny_trees WHERE user_id = ?", (user_id,)
    ) as cur:
        row = await cur.fetchone()
    if not row:
        return
    rate, pending, updated_at = row
    rate = rate or 1
    pending = pending or 0
    now = datetime.now()
    if not updated_at:
        await db.execute(
            "UPDATE ny_trees SET updated_at = ? WHERE user_id = ?", (now.isoformat(), user_id)
        )
        await db.commit()
        return
    last_dt = datetime.fromisoformat(updated_at)
    seconds = (now - last_dt).total_seconds()
    if seconds <= 0:
        return
    gained = int(rate * seconds / 3600.0)
    if gained <= 0:
        if await _ny_has_bell(db, user_id):
            await _ny_bell_flush(db, user_id)
        return
    bell = await _ny_has_bell(db, user_id)
    if bell:
        new_pending = pending + gained
        new_updated = last_dt + timedelta(seconds=gained * 3600.0 / rate)
    else:
        cap = rate * NY_TREE_CAP_HOURS
        if pending + gained >= cap:
            new_pending = cap
            new_updated = now
        else:
            new_pending = pending + gained
            new_updated = last_dt + timedelta(seconds=gained * 3600.0 / rate)
    await db.execute(
        "UPDATE ny_trees SET pending = ?, updated_at = ? WHERE user_id = ?",
        (new_pending, new_updated.isoformat(), user_id)
    )
    await db.commit()
    if bell:
        await _ny_bell_flush(db, user_id)


async def _ny_bell_flush(db, user_id: int):
    async with db.execute("SELECT pending FROM ny_trees WHERE user_id = ?", (user_id,)) as cur:
        row = await cur.fetchone()
    amount = row[0] if row else 0
    if amount and amount > 0:
        await db.execute("UPDATE ny_trees SET pending = 0 WHERE user_id = ?", (user_id,))
        await db.execute("UPDATE ny_users SET snowflakes = snowflakes + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def ny_tree_view(user_id: int) -> dict:
    from config import NY_TREE_SLOTS
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await _ny_accrue(db, user_id)
        async with db.execute(
            "SELECT slots, garland, star, rate, pending FROM ny_trees WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
    slots = json.loads(row[0]) if row[0] else [None] * NY_TREE_SLOTS
    return {
        'slots': slots, 'garland': bool(row[1]), 'star': bool(row[2]),
        'rate': row[3], 'pending': row[4]
    }


async def ny_tree_collect(user_id: int) -> int:
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await _ny_accrue(db, user_id)
        async with db.execute("SELECT pending FROM ny_trees WHERE user_id = ?", (user_id,)) as cur:
            amount = (await cur.fetchone())[0] or 0
        if amount > 0:
            await db.execute("UPDATE ny_trees SET pending = 0 WHERE user_id = ?", (user_id,))
            await db.execute("UPDATE ny_users SET snowflakes = snowflakes + ? WHERE user_id = ?", (amount, user_id))
            await db.commit()
        return amount


async def ny_tree_hang(user_id: int, idx: int, key: str) -> str:
    from config import NY_TREE_SLOTS
    if not await ny_spend_item(user_id, key, 1):
        return 'no_item'
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await _ny_accrue(db, user_id)
        async with db.execute("SELECT slots, garland, star FROM ny_trees WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        slots = json.loads(row[0]) if row[0] else [None] * NY_TREE_SLOTS
        if idx < 0 or idx >= NY_TREE_SLOTS:
            await db.execute(
                "UPDATE ny_items SET count = count + 1 WHERE user_id = ? AND item_key = ?", (user_id, key)
            )
            await db.commit()
            return 'bad_slot'
        old = slots[idx]
        slots[idx] = key
        if old:
            await db.execute(
                "INSERT INTO ny_items (user_id, item_key, count) VALUES (?, ?, 1) "
                "ON CONFLICT(user_id, item_key) DO UPDATE SET count = count + 1",
                (user_id, old)
            )
        rate = _ny_rate(slots, row[1], row[2])
        await db.execute(
            "UPDATE ny_trees SET slots = ?, rate = ? WHERE user_id = ?",
            (json.dumps(slots), rate, user_id)
        )
        await db.commit()
    return 'ok'


async def ny_tree_take(user_id: int, idx: int) -> str:
    from config import NY_TREE_SLOTS
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await _ny_accrue(db, user_id)
        async with db.execute("SELECT slots, garland, star FROM ny_trees WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        slots = json.loads(row[0]) if row[0] else [None] * NY_TREE_SLOTS
        if idx < 0 or idx >= NY_TREE_SLOTS or not slots[idx]:
            return 'empty'
        key = slots[idx]
        slots[idx] = None
        await db.execute(
            "INSERT INTO ny_items (user_id, item_key, count) VALUES (?, ?, 1) "
            "ON CONFLICT(user_id, item_key) DO UPDATE SET count = count + 1",
            (user_id, key)
        )
        rate = _ny_rate(slots, row[1], row[2])
        await db.execute(
            "UPDATE ny_trees SET slots = ?, rate = ? WHERE user_id = ?",
            (json.dumps(slots), rate, user_id)
        )
        await db.commit()
    return 'ok'


async def ny_set_deco(user_id: int, deco: str) -> bool:
    from config import NY_TREE_SLOTS
    col = 'garland' if deco == 'garland' else 'star'
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await _ny_accrue(db, user_id)
        async with db.execute(f"SELECT {col}, slots, garland, star FROM ny_trees WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0]:
            return False
        slots = json.loads(row[1]) if row[1] else [None] * NY_TREE_SLOTS
        g, s = row[2], row[3]
        if col == 'garland':
            g = 1
        else:
            s = 1
        rate = _ny_rate(slots, g, s)
        await db.execute(
            f"UPDATE ny_trees SET {col} = 1, rate = ? WHERE user_id = ?", (rate, user_id)
        )
        await db.commit()
        return True


async def ny_check_garland(user_id: int) -> bool:
    from config import NY_GARLAND_TASKS
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT tasks_total FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            total = row[0] if row else 0
        if total < NY_GARLAND_TASKS:
            return False
    return await ny_set_deco(user_id, 'garland')


async def ny_check_star(user_id: int) -> bool:
    from config import NY_NG_NAMES
    placeholders = ",".join("?" * len(NY_NG_NAMES))
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(f"""
            SELECT COUNT(DISTINCT c.artwork_name)
            FROM user_cards uc JOIN cards c ON uc.card_id = c.card_id
            WHERE uc.user_id = ? AND c.artwork_name IN ({placeholders})
        """, [user_id] + NY_NG_NAMES) as cur:
            row = await cur.fetchone()
            have = row[0] if row else 0
        if have < len(NY_NG_NAMES):
            return False
    return await ny_set_deco(user_id, 'star')


async def _ny_reward(user_id: int, reward: dict):
    if reward.get('snow'):
        await ny_add_snow(user_id, reward['snow'])
    for key, n in (reward.get('items') or {}).items():
        await ny_add_item(user_id, key, n)


async def ny_task_done(user_id: int, key: str) -> bool:
    from config import NY_DAILY_TASKS, NY_ONCE_TASKS
    today = get_msk_date()
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT last_task_reset FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[0] != today:
            await db.execute(
                "UPDATE ny_users SET last_task_reset = ? WHERE user_id = ?", (today, user_id)
            )
            await db.execute(
                "DELETE FROM ny_tasks WHERE user_id = ? AND task_date != 'ONCE'", (user_id,)
            )
            await db.commit()
        date = 'ONCE' if key in NY_ONCE_TASKS else today
        async with db.execute(
            "SELECT 1 FROM ny_tasks WHERE user_id = ? AND task_key = ? AND task_date = ?",
            (user_id, key, date)
        ) as cur:
            if await cur.fetchone():
                return False
        await db.execute(
            "INSERT INTO ny_tasks (user_id, task_key, task_date) VALUES (?, ?, ?)", (user_id, key, date)
        )
        await db.execute("UPDATE ny_users SET tasks_total = tasks_total + 1 WHERE user_id = ?", (user_id,))
        await db.commit()
    reward = (NY_DAILY_TASKS.get(key) or NY_ONCE_TASKS.get(key) or {}).get('reward', {})
    await _ny_reward(user_id, reward)
    return True


async def ny_tasks_status(user_id: int) -> dict:
    from config import NY_DAILY_TASKS, NY_ONCE_TASKS
    today = get_msk_date()
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT task_key, task_date FROM ny_tasks WHERE user_id = ?", (user_id,)
        ) as cur:
            rows = await cur.fetchall()
    done_daily = {k for k, d in rows if d == today}
    done_once = {k for k, d in rows if d == 'ONCE'}
    return {
        'daily': {k: (k in done_daily) for k in NY_DAILY_TASKS},
        'once': {k: (k in done_once) for k in NY_ONCE_TASKS},
    }


async def ny_throw_snowball(user_id: int, target_id: int) -> str:
    from config import NY_THROW_PER_TARGET, NY_THROW_PER_DAY
    if user_id == target_id:
        return 'self'
    await ny_ensure(user_id)
    if await ny_get_item(user_id, 'gloves') < 1:
        return 'no_gloves'
    if await ny_get_item(user_id, 'snowball') < 1:
        return 'no_snowball'
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT throws_date, throws_today FROM ny_users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        throws_date, throws_today = row
        if throws_date != today:
            throws_date, throws_today = today, 0
        if throws_today >= NY_THROW_PER_DAY:
            return 'day_limit'
        async with db.execute(
            "SELECT count FROM ny_snow_targets WHERE thrower_id = ? AND target_id = ? AND throw_date = ?",
            (user_id, target_id, today)
        ) as cur:
            trow = await cur.fetchone()
        if trow and trow[0] >= NY_THROW_PER_TARGET:
            return 'target_limit'
        await db.execute(
            "INSERT INTO ny_snow_targets (thrower_id, target_id, throw_date, count) VALUES (?, ?, ?, 1) "
            "ON CONFLICT(thrower_id, target_id, throw_date) DO UPDATE SET count = count + 1",
            (user_id, target_id, today)
        )
        await db.execute(
            "UPDATE ny_users SET throws_date = ?, throws_today = ? WHERE user_id = ?",
            (throws_date, throws_today + 1, user_id)
        )
        await db.commit()
    await ny_spend_item(user_id, 'snowball', 1)
    await ny_add_snow(user_id, 1)
    await ny_add_snow(target_id, 1)
    return 'ok'


async def ny_throw_elf(user_id: int, target_id: int) -> tuple:
    from config import NY_ELF_SNOWBALLS, NY_THROW_PER_DAY
    if user_id == target_id:
        return ('self', 0)
    await ny_ensure(user_id)
    if await ny_get_item(user_id, 'elf') < 1:
        return ('no_elf', 0)
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT throws_date, throws_today FROM ny_users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        throws_date, throws_today = row
        if throws_date != today:
            throws_date, throws_today = today, 0
        if throws_today >= NY_THROW_PER_DAY:
            return ('day_limit', 0)
        await ny_spend_item(user_id, 'elf', 1)
        await db.execute(
            "UPDATE ny_users SET throws_date = ?, throws_today = throws_today + ? WHERE user_id = ?",
            (throws_date, NY_ELF_SNOWBALLS, user_id)
        )
        await db.execute(
            "UPDATE ny_users SET throws_total = COALESCE(throws_total, 0) + ? WHERE user_id = ?",
            (NY_ELF_SNOWBALLS, user_id)
        )
        await db.commit()
        async with db.execute("SELECT throws_total FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            total = (await cur.fetchone())[0] or 0
    await ny_add_snow(user_id, NY_ELF_SNOWBALLS)
    await ny_add_snow(target_id, NY_ELF_SNOWBALLS)
    return ('ok', total)


async def ny_get_items(user_id: int) -> dict:
    await ny_ensure(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT item_key, count FROM ny_items WHERE user_id = ?", (user_id,)) as cur:
            return {k: c for k, c in await cur.fetchall() if c > 0}


async def ny_tasks_done_today(user_id: int) -> int:
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM ny_tasks WHERE user_id = ? AND task_date = ?", (user_id, today)
        ) as cur:
            return (await cur.fetchone())[0] or 0


async def ny_reset_daily_tasks(user_id: int):
    today = get_msk_date()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM ny_tasks WHERE user_id = ? AND task_date = ?", (user_id, today))
        await db.commit()


async def ny_after_task(user_id: int):
    if await ny_tasks_done_today(user_id) >= 3:
        await ny_task_done(user_id, 'ny_three_tasks')
    await ny_check_garland(user_id)


async def ny_check_streak_task(user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT daily_streak FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
    if row and (row[0] or 0) >= 3:
        if await ny_task_done(user_id, 'ny_streak3'):
            await ny_after_task(user_id)


async def ny_inc_throws(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE ny_users SET throws_total = COALESCE(throws_total, 0) + 1 WHERE user_id = ?", (user_id,)
        )
        await db.commit()
        async with db.execute("SELECT throws_total FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            return (await cur.fetchone())[0] or 0


async def ny_upgrade_ball(user_id: int, key: str) -> str:
    from config import NY_DUST_UPGRADE
    chain = {'ball_common': 'ball_color', 'ball_color': 'ball_magic'}
    if key not in chain:
        return 'max'
    if await ny_get_item(user_id, 'dust') < NY_DUST_UPGRADE:
        return 'no_dust'
    if not await ny_spend_item(user_id, key, 1):
        return 'no_ball'
    await ny_spend_item(user_id, 'dust', NY_DUST_UPGRADE)
    await ny_add_item(user_id, chain[key], 1)
    return 'ok'


async def ny_buy(user_id: int, item: str, packs: int = 1) -> str:
    from config import (
        NY_GLINTWEIN_PRICE, NY_GLOVES_PRICE, NY_SNOWBALL_RATE,
        NY_BELL_PRICE, NY_ELF_PRICE
    )
    if packs < 1:
        packs = 1
    if item == 'gloves':
        if await ny_get_item(user_id, 'gloves') >= 1:
            return 'have'
        if not await ny_spend_snow(user_id, NY_GLOVES_PRICE):
            return 'no_snow'
        await ny_add_item(user_id, 'gloves', 1)
    elif item == 'bell':
        if await ny_get_item(user_id, 'bell') >= 1:
            return 'have'
        if not await ny_spend_snow(user_id, NY_BELL_PRICE):
            return 'no_snow'
        await ny_add_item(user_id, 'bell', 1)
    elif item == 'glintwein':
        if not await ny_spend_snow(user_id, NY_GLINTWEIN_PRICE * packs):
            return 'no_snow'
        await ny_add_item(user_id, 'glintwein', packs)
    elif item == 'snowball':
        if not await ny_spend_snow(user_id, packs):
            return 'no_snow'
        await ny_add_item(user_id, 'snowball', NY_SNOWBALL_RATE * packs)
    elif item == 'elf':
        if not await ny_spend_snow(user_id, NY_ELF_PRICE * packs):
            return 'no_snow'
        await ny_add_item(user_id, 'elf', packs)
    else:
        return 'unknown'
    if await ny_task_done(user_id, 'ny_buy_shop'):
        await ny_after_task(user_id)
    return 'ok'


async def ny_use_glintwein(user_id: int) -> bool:
    if not await ny_spend_item(user_id, 'glintwein', 1):
        return False
    await ny_reset_daily_tasks(user_id)
    return True


async def ny_gift_ball(sender_id: int, target_id: int, key: str) -> str:
    if sender_id == target_id:
        return 'self'
    if not await ny_spend_item(sender_id, key, 1):
        return 'no_ball'
    await ny_add_item(target_id, key, 1)
    if await ny_task_done(sender_id, 'ny_gift_ball'):
        await ny_after_task(sender_id)
    return 'ok'


async def ny_get_ng_card(name: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM cards WHERE artwork_name = ? LIMIT 1", (name,)) as cur:
            return await cur.fetchone()


async def ny_open_case(user_id: int, key: str) -> dict:
    from config import NY_CASES, NY_CASE_DROPS, NY_NG_WEIGHTS, NY_DUP_CONVERT, NY_ITEM_NAMES
    cfg = NY_CASES.get(key)
    if not cfg:
        return {'ok': False, 'reason': 'no_case'}
    if not await ny_spend_snow(user_id, cfg['price']):
        return {'ok': False, 'reason': 'no_snow'}
    lines = []
    for drop in NY_CASE_DROPS.get(key, []):
        if drop[0] == 'item':
            _, item, a, b = drop
            n = random.randint(a, b)
            if n > 0:
                await ny_add_item(user_id, item, n)
                lines.append(f"{NY_ITEM_NAMES.get(item, item)} ×{n}")
        elif drop[0] == 'chance':
            _, item, prob, n = drop
            if random.random() < prob:
                await ny_add_item(user_id, item, n)
                lines.append(f"{NY_ITEM_NAMES.get(item, item)} ×{n}")
    card_line = None
    new_card = None
    if random.random() * 100 < cfg['ng_chance']:
        weights = NY_NG_WEIGHTS.get(key, [])
        if weights:
            chosen = random.choices([w[0] for w in weights], weights=[w[1] for w in weights], k=1)[0]
            card = await ny_get_ng_card(chosen)
            if not card:
                card_line = f"🎴 {chosen} — карточка ещё не создана админом"
            else:
                cid = card[0]
                if await get_user_card_count(user_id, cid) > 0:
                    refund = NY_DUP_CONVERT.get(chosen, 0)
                    await ny_add_snow(user_id, refund)
                    card_line = f"🎴 {chosen} (дубликат → +{refund} ❄)"
                else:
                    await add_card_to_user(user_id, cid)
                    new_card = card
                    card_line = f"🎴 <b>Новая карточка: {chosen}!</b>"
                    if await ny_task_done(user_id, 'ny_first_ng'):
                        await ny_after_task(user_id)
                    await ny_check_star(user_id)
    return {'ok': True, 'lines': lines, 'card': card_line, 'new_card': new_card}
# === Жетоны победителя и шкатулки ===
async def ny_get_winner_tokens(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT winner_tokens FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0

async def ny_add_winner_tokens(user_id: int, amount: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE ny_users SET winner_tokens = winner_tokens + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()

async def ny_spend_winner_tokens(user_id: int, amount: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT winner_tokens FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            if not row or row[0] < amount:
                return False
        await db.execute("UPDATE ny_users SET winner_tokens = winner_tokens - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()
        return True

async def ny_get_chests(user_id: int) -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT chests FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0

async def ny_add_chests(user_id: int, amount: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE ny_users SET chests = chests + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()

async def ny_spend_chests(user_id: int, amount: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT chests FROM ny_users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            if not row or row[0] < amount:
                return False
        await db.execute("UPDATE ny_users SET chests = chests - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()
        return True

# === Имя снеговика ===
async def pvp_set_snowman_name(user_id: int, snowman_id: int, name: str) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "UPDATE pvp_snowmen SET name = ? WHERE id = ? AND user_id = ?",
            (name, snowman_id, user_id)
        ) as cur:
            await db.commit()
            return cur.rowcount > 0

async def pvp_get_snowman_name(snowman_id: int) -> str:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT name FROM pvp_snowmen WHERE id = ?", (snowman_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else None

# === Лидерборд ===
async def pvp_leaderboard_wins(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.first_name, s.wins
            FROM pvp_stats s JOIN users u ON s.user_id = u.user_id
            WHERE s.wins > 0
            ORDER BY s.wins DESC LIMIT ?
        """, (limit,)) as cur:
            return await cur.fetchall()

async def pvp_leaderboard_streak(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.first_name, s.best_streak
            FROM pvp_stats s JOIN users u ON s.user_id = u.user_id
            WHERE s.best_streak > 0
            ORDER BY s.best_streak DESC LIMIT ?
        """, (limit,)) as cur:
            return await cur.fetchall()

async def pvp_leaderboard_best_snowman(limit: int = 10):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT u.user_id, u.username, u.first_name, s.class_key, s.level, s.name
            FROM pvp_snowmen s JOIN users u ON s.user_id = u.user_id
            ORDER BY s.level DESC, s.max_hp DESC LIMIT ?
        """, (limit,)) as cur:
            return await cur.fetchall()