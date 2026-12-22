import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не установлен в .env файле")

# Bothost сохраняет папку /app/data между перезапусками
DATA_DIR = os.getenv('DATA_DIR', '/app/data')
os.makedirs(DATA_DIR, exist_ok=True)
DATABASE_PATH = os.path.join(DATA_DIR, 'collector_bot.db')

COLLECT_COOLDOWN = 4 * 60 * 60

# Шансы выпадения для /collect («Арт»), сумма = 100%
RARITY_CHANCES = {
    'common': 45.2, 'uncommon': 25.1, 'rare': 15.4, 'epic': 7.2,
    'legendary': 5.2, 'mythical': 1.0, 'divine': 0.8, 'secret': 0.09,
    'astral': 0.009, 'absolute': 0.0009, 'forbidden': 0.0001
}
# Эти редкости падают ТОЛЬКО из /collect («Арт»)
COLLECT_ONLY_RARITIES = ['astral', 'absolute', 'forbidden']

RARITY_EMOJI = {
    'common': '⚪', 'uncommon': '🟢', 'rare': '🔵', 'epic': '🟣',
    'legendary': '🟡', 'mythical': '🔴', 'divine': '💎', 'secret': '⚫',
    'astral': '🪐', 'absolute': '♾️', 'forbidden': '🩸'
}
RARITY_NAMES = {
    'common': 'Обычная', 'uncommon': 'Необычная', 'rare': 'Редкая', 'epic': 'Эпическая',
    'legendary': 'Легендарная', 'mythical': 'Сказочная', 'divine': 'Мифическая', 'secret': 'Секретная',
    'astral': 'Астральная', 'absolute': 'Абсолютная', 'forbidden': 'Запретная'
}
# От высшей к низшей
RARITY_ORDER = ['forbidden', 'absolute', 'astral', 'secret', 'divine', 'mythical',
                'legendary', 'epic', 'rare', 'uncommon', 'common']
CARD_PRICES = {
    'common': 10, 'uncommon': 30, 'rare': 70, 'epic': 160,
    'legendary': 340, 'mythical': 780, 'divine': 1580, 'secret': 3000,
    'astral': 6000, 'absolute': 12000, 'forbidden': 24000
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
        'name': '🟤 Бюджетный набор', 'price': 150, 'min': 1, 'max': 3,
        'rarities': ['common', 'uncommon'], 'bonus': {}
    },
    'standard': {
        'name': '⚪ Стандартный набор', 'price': 300, 'min': 2, 'max': 5,
        'rarities': ['common', 'uncommon', 'rare'], 'bonus': {}
    },
    'premium': {
        'name': '🔵 Премиум набор', 'price': 670, 'min': 4, 'max': 7,
        'rarities': ['common', 'uncommon', 'rare', 'epic', 'legendary'], 'bonus': {}
    },
    'collection': {
        'name': '🟣 Коллекционный набор', 'price': 5000, 'min': 6, 'max': 9,
        'rarities': ['rare', 'epic', 'legendary', 'mythical', 'divine'], 'bonus': {'divine': 2}
    },
    'unique': {
        'name': '🟡 Уникальный набор', 'price': 10000, 'min': 10, 'max': 15,
        'rarities': ['epic', 'legendary', 'mythical', 'divine', 'secret'], 'bonus': {'divine': 2, 'secret': 2}
    },
}
# Прежние цены для премиума любого уровня (1-3)
SETS_PREMIUM_PRICES = {
    'budget': 40,
    'standard': 100,
    'premium': 340,
    'collection': 2300,
    'unique': 7000,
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
ALLOWED_AUCTION_RARITIES = ['epic', 'legendary', 'mythical', 'divine', 'secret',
                            'astral', 'absolute', 'forbidden']

# === Премиум в магазине ===
PREMIUM_PRICES_STARS = {
    1: 9,
    2: 17,
    3: 29,
}
PREMIUM_DURATION_DAYS = 30