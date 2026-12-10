import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не установлен в .env файле")

DATA_DIR = os.getenv('DATA_DIR', '/app/data')
os.makedirs(DATA_DIR, exist_ok=True)
DATABASE_PATH = os.path.join(DATA_DIR, 'collector_bot.db')
COLLECT_COOLDOWN = 4 * 60 * 60

RARITY_CHANCES = {
    'common': 45.0, 'uncommon': 25.0, 'rare': 15.0, 'epic': 7.0,
    'legendary': 5.0, 'mythical': 2.0, 'divine': 0.9, 'secret': 0.1
}
RARITY_EMOJI = {
    'common': '⚪', 'uncommon': '🟢', 'rare': '🔵', 'epic': '🟣',
    'legendary': '🟡', 'mythical': '🔴', 'divine': '💎', 'secret': '⚫'
}
RARITY_NAMES = {
    'common': 'Обычная', 'uncommon': 'Необычная', 'rare': 'Редкая', 'epic': 'Эпическая',
    'legendary': 'Легендарная', 'mythical': 'Сказочная', 'divine': 'Мифическая', 'secret': 'Секретная'
}
RARITY_ORDER = ['secret', 'divine', 'mythical', 'legendary', 'epic', 'rare', 'uncommon', 'common']

CARD_PRICES = {
    'common': 10, 'uncommon': 30, 'rare': 70, 'epic': 160,
    'legendary': 340, 'mythical': 780, 'divine': 1580, 'secret': 3000
}

ITEM_PRICES = {'propusk': 130, 'timer': 3000, 'golden_timer': 20000, 'package': 27000}
ITEM_LIMITS = {'propusk': None, 'timer': 1, 'golden_timer': 1, 'package': 2}
ITEM_NAMES = {
    'propusk': '⚡ Пропуск', 'timer': '⏱️ Таймер',
    'golden_timer': '⏳ Золотой таймер', 'package': '📦 Пакет'
}
TIMER_REDUCTION = 30 * 60
GOLDEN_TIMER_REDUCTION = 2 * 60 * 60

SETS = {
    'budget': {
        'name': '🟤 Бюджетный набор', 'price': 50, 'min': 1, 'max': 3,
        'rarities': ['common', 'uncommon'], 'bonus': {}
    },
    'standard': {
        'name': '⚪ Стандартный набор', 'price': 120, 'min': 2, 'max': 5,
        'rarities': ['common', 'uncommon', 'rare'], 'bonus': {}
    },
    'premium': {
        'name': '🔵 Премиум набор', 'price': 370, 'min': 4, 'max': 7,
        'rarities': ['common', 'uncommon', 'rare', 'epic', 'legendary'], 'bonus': {}
    },
    'collection': {
        'name': '🟣 Коллекционный набор', 'price': 2500, 'min': 6, 'max': 9,
        'rarities': ['rare', 'epic', 'legendary', 'mythical', 'divine'], 'bonus': {'divine': 2}
    },
    'unique': {
        'name': '🟡 Уникальный набор', 'price': 7800, 'min': 10, 'max': 15,
        'rarities': ['epic', 'legendary', 'mythical', 'divine', 'secret'], 'bonus': {'divine': 2, 'secret': 2}
    },
}

CASES = {
    'wood': {
        'name': '🪵 Деревянный кейс', 'price': 200,
        'drops': [('propusk', 1, 2), ('set', 'budget', 1, 2), ('chance_set', 'standard', 0.5)]
    },
    'iron': {
        'name': '⚙️ Железный кейс', 'price': 440,
        'drops': [('propusk', 1, 3), ('set', 'budget', 0, 3), ('set', 'standard', 1, 2), ('chance_set', 'premium', 0.5)]
    },
    'bronze': {
        'name': '🥉 Бронзовый кейс', 'price': 3000,
        'drops': [('propusk', 2, 5), ('limited', 'timer', 0.25), ('set', 'standard', 1, 3), ('set', 'premium', 0, 1), ('set', 'collection', 0, 1)]
    },
    'silver': {
        'name': '🥈 Серебряный кейс', 'price': 4700,
        'drops': [('propusk', 4, 7), ('limited', 'timer', 0.25), ('set', 'standard', 3, 4), ('set', 'premium', 1, 2), ('set', 'collection', 0, 2)]
    },
    'gold': {
        'name': '🥇 Золотой кейс', 'price': 18000,
        'drops': [('propusk', 6, 14), ('limited', 'timer', 0.25), ('limited', 'golden_timer', 0.25), ('set', 'premium', 2, 4), ('set', 'collection', 1, 2), ('set', 'unique', 0, 1)]
    },
    'crystal': {
        'name': '💎 Кристальный кейс', 'price': 42000,
        'drops': [('propusk', 15, 30), ('limited', 'timer', 0.25), ('limited', 'golden_timer', 0.25), ('limited', 'package', 0.25), ('set', 'premium', 5, 8), ('set', 'collection', 3, 6), ('set', 'unique', 1, 2)]
    },
}

AUCTION_DURATION = 10 * 60 * 60
AUCTION_BID_STEP = 0.10
AUCTION_COMMISSION = 0.10
ALLOWED_AUCTION_RARITIES = ['epic', 'legendary', 'mythical', 'divine', 'secret']

# === Премиум в магазине ===
PREMIUM_PRICES_STARS = {
    1: 9,    # Уровень 1 — 9 Stars
    2: 17,   # Уровень 2 — 17 Stars
    3: 29,   # Уровень 3 — 29 Stars
}
PREMIUM_DURATION_DAYS = 30  # подписка на 30 дней


