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

# Прежние цены на наборы для премиума любого уровня (1-3)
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

# === Новогодний ивент ===
NY_START = "2026-12-30T00:00:00"
NY_END = "2027-01-15T23:59:59"

NY_TREE_SLOTS = 8
NY_TREE_BASE_RATE = 1          # снежинок/час на пустой ёлке
NY_TREE_CAP_HOURS = 24         # буфер копится максимум за 24 часа
NY_BALL_RATE = {'ball_common': 1, 'ball_color': 3, 'ball_magic': 6}
NY_GARLAND_RATE = 5
NY_STAR_RATE = 10

NY_ITEM_NAMES = {
    'ball_common': '🔴 Обычный шар',
    'ball_color': '🟣 Красочный шар',
    'ball_magic': '✨ Волшебный шар',
    'dust': '💫 Магическая пыль',
    'gloves': '🧤 Перчатки',
    'snowball': '🌨 Снежок',
    'glintwein': '🍷 Глинтвейн',
    'bell': '🔔 Колокольчик',
    'elf': '🧝 Эльф-наёмник',
}

NY_BELL_PRICE = 150
NY_ELF_PRICE = 40
NY_ELF_SNOWBALLS = 10

NY_NG_NAMES = ['Снежная', 'Пряничная', 'Волшебная', 'Полярная', 'Аврора', 'Дед Мороз']
NY_NG_WEIGHTS = {
    'ginger': [('Снежная', 70), ('Пряничная', 25), ('Волшебная', 5)],
    'ice': [('Снежная', 50), ('Пряничная', 30), ('Волшебная', 15), ('Полярная', 5)],
    'magic': [('Снежная', 35), ('Пряничная', 30), ('Волшебная', 25), ('Полярная', 10)],
}
NY_CASES = {
    'ginger': {'name': '🍪 Пряничный кейс', 'price': 100, 'ng_chance': 15},
    'ice': {'name': '🧊 Ледяной кейс', 'price': 300, 'ng_chance': 30},
    'magic': {'name': '✨ Волшебный кейс', 'price': 900, 'ng_chance': 55},
}
NY_CASE_DROPS = {
    'ginger': [('item', 'snowball', 4, 8), ('chance', 'glintwein', 0.10, 1), ('chance', 'dust', 0.20, 1)],
    'ice': [('item', 'snowball', 8, 14), ('chance', 'glintwein', 0.15, 1), ('chance', 'dust', 0.25, 2)],
    'magic': [('item', 'snowball', 12, 20), ('chance', 'glintwein', 0.20, 1), ('chance', 'dust', 0.30, 3),
              ('chance', 'ball_color', 0.10, 1)],
}
NY_DUP_CONVERT = {
    'Снежная': 20, 'Пряничная': 50, 'Волшебная': 120,
    'Полярная': 300, 'Аврора': 600, 'Дед Мороз': 1000,
}

NY_GLINTWEIN_PRICE = 25
NY_GLOVES_PRICE = 60
NY_SNOWBALL_RATE = 3           # 1 снежинка = 3 снежка
NY_THROW_PER_TARGET = 3
NY_THROW_PER_DAY = 30
NY_DUST_UPGRADE = 3            # пыли на апгрейд шара

NY_GARLAND_TASKS = 25

NY_DAILY_TASKS = {
    'ny_collect_tree': {'name': '🎄 Собрать снежинки с ёлки', 'reward': {'snow': 10}},
    'ny_three_tasks': {'name': '🎯 Выполнить 3 НГ-задания', 'reward': {'snow': 25}},
    'ny_rare_card': {'name': '🎴 Получить карточку реже Необычной из /collect', 'reward': {'items': {'ball_common': 1}}},
    'ny_throw1': {'name': '🌨 Бросить снежок в друга', 'reward': {'snow': 5}},
    'ny_buy_shop': {'name': '🛒 Купить что-нибудь в НГ-лавке', 'reward': {'snow': 10}},
    'ny_streak3': {'name': 'Дойдите до: 🔥 Серия 3+ дня', 'reward': {'items': {'ball_color': 1}}},
    'ny_throw10': {'name': '🌨 Бросить 10 снежков', 'reward': {'items': {'ball_color': 1}}},
}
NY_ONCE_TASKS = {
    'ny_hang_first': {'name': '🎄 Повесить первый шар', 'reward': {'items': {'ball_common': 1}}},
    'ny_gift_ball': {'name': '🎁 Подарить шар другу', 'reward': {'items': {'ball_color': 1}}},
    'ny_card_myth': {'name': '🎴 Получить карточку реже Сказочной', 'reward': {'items': {'ball_magic': 1}}},
    'ny_auction10k': {'name': '🏆 Продать карточку на аукционе дороже 10000', 'reward': {'items': {'ball_magic': 1}}},
    'ny_throw50': {'name': '🌨 Бросить 50 снежков', 'reward': {'items': {'ball_magic': 1}}},
    'ny_first_ng': {'name': '🎴 Получить первую NG-карточку', 'reward': {'snow': 100}},
}
# === PvP Снежная битва ===
PVP_SNOWMEN_CLASSES = {
    'defender': {
        'name': '🛡️ Защитник', 'hp': 100, 'armor': 300, 'damage': 0, 'speed': 10,
        'ability': 'absolute_defense', 'emoji': '🛡️'
    },
    'fighter': {
        'name': '⚔️ Боец', 'hp': 100, 'armor': 200, 'damage': 60, 'speed': 3,
        'ability': 'circle_attack', 'emoji': '⚔️'
    },
    'worker': {
        'name': '🔧 Рабочий', 'hp': 150, 'armor': 50, 'damage': 0, 'speed': 6,
        'ability': 'repair', 'emoji': '🔧'
    },
    'healer': {
        'name': '💚 Лекарь', 'hp': 70, 'armor': 0, 'damage': 0, 'speed': 7,
        'ability': 'mass_heal', 'emoji': '💚'
    },
    'shooter': {
        'name': '🎯 Стрелок', 'hp': 100, 'armor': 20, 'damage': 45, 'speed': 4,
        'ability': 'piercing_shot', 'emoji': '🎯'
    },
    'grenadier': {
        'name': '💣 Гренадёр', 'hp': 100, 'armor': 30, 'damage': 40, 'speed': 3,
        'ability': 'stun', 'emoji': '💣'
    },
}
# Дальность атаки по классам (в клетках)
PVP_ATTACK_RANGE = {
    'fighter': 1,      # Ближний бой
    'defender': 1,     # Ближний бой
    'worker': 1,       # Ближний бой
    'shooter': 4,      # Дальний бой
    'grenadier': 2,    # Средний бой
    'healer': 2,       # Лечение союзников
}

PVP_SNOWMAN_PRICES = {
    'defender': 200, 'fighter': 150, 'worker': 180,
    'healer': 250, 'shooter': 220, 'grenadier': 200,
}

PVP_TEAM_SIZE = 4  # максимум снеговиков в команде
PVP_FIELD_SIZE = 10  # поле 10x10
PVP_REWARD_WIN = 50  # снежинок за победу
PVP_REWARD_LOSE = 10  # снежинок за поражение
# === PvP награды ===
PVP_REWARD_WIN = 50
PVP_REWARD_LOSE = 10
PVP_REWARD_PER_KILL = 10      # +10 за каждого выбитого снеговика соперника
PVP_REWARD_PER_SURVIVE = 10   # +10 за каждого выжившего своего снеговика

# === Шкатулка победителя ===
PVP_CHEST_NAME = '🎁 Шкатулка победителя'

# Дропы шкатулки: (тип, ключ, мин, макс, шанс в %)
# 'fixed' — гарантированный дроп, 'chance' — с шансом
PVP_CHEST_DROPS = [
    ('chance', 'ball_common', 1, 2, 50),   # Обычный шар: 1 (50%), 2 (25%), 0 (25%)
    ('chance', 'ball_color', 1, 1, 15),    # Красочный шар: 1 (15%), 0 (85%)
    ('chance', 'ball_magic', 1, 1, 5),     # Сказочный шар: 1 (5%), 0 (95%)
    ('fixed', 'snowball', 1, 20),          # Снежки: 1-20
    ('fixed', 'glintwein', 1, 2),          # Глинтвейн: 1-2
    ('chance', 'elf', 0, 2, 30),           # Эльф: 0-2 (шанс 30%)
    ('chance', 'dust', 0, 2, 40),          # Волшебная пыль: 0-2 (шанс 40%)
    ('fixed', 'winner_token', 1, 1),       # Жетон победителя: 1 (гарантированно)
]

# === Жетон победителя ===
NY_ITEM_NAMES['winner_token'] = '🏅 Жетон победителя'
NY_ITEM_NAMES['chest'] = '🎁 Шкатулка победителя'

# === Прокачка снеговиков ===
# Уровни 0→1 и 1→2: только снежинки (как сейчас)
# Уровни 2→3 и выше: снежинки + жетоны
# Жетонов на уровень N: N-1 (уровень 3 = 1 жетон, 4 = 2 жетона, ...)
PVP_UPGRADE_TOKEN_START_LEVEL = 2  # с какого уровня нужны жетоны
PVP_FIELD_SIZE = 10  # Размер поля 10x10
PVP_REWARD_WIN = 50
PVP_REWARD_LOSE = 10
PVP_REWARD_PER_KILL = 10
PVP_REWARD_PER_SURVIVE = 10