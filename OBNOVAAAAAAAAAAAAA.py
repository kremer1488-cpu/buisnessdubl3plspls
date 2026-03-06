import telebot
from telebot import types
import sqlite3
import time
import threading
import random
import os
import json
from requests.exceptions import ConnectionError, ReadTimeout
from datetime import datetime, timedelta
import logging
from collections import defaultdict

# --- НАСТРОЙКИ ---
ADMIN_IDS = [8021206241, 5180469992]  # ID админов
TOKEN = '8140004748:AAEpCGgt3ehdEJJi92or79vg5lnj5fpK4bs'
BOT_USERNAME = 'pythonone34_bot' 
bot = telebot.TeleBot(TOKEN)
DB_FILE = 'empire_final_safe.db'

# --- ЛОГИРОВАНИЕ ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# --- РЕЖИМ ОТЛАДКИ ---
debug_config = {
    'enabled': False,
    'filter': None,
    'forward_all': False
}

def log_debug(action, user_id, details, message=None):
    """Отправляет отладочную информацию админам"""
    if not debug_config['enabled']:
        return
    
    if debug_config['filter'] and action != debug_config['filter']:
        return
    
    try:
        u = get_user(user_id)
        if not u:
            return
        
        username = f"@{u['username']}" if u['username'] else u['name']
        
        debug_text = f"""
🔍 ОТЛАДКА: {action.upper()}
👤 Пользователь: {username} (ID: {user_id})
📝 Детали: {details}
🕐 Время: {datetime.now().strftime('%H:%M:%S')}
        """
        
        for admin_id in ADMIN_IDS:
            try:
                if message and debug_config['forward_all']:
                    bot.forward_message(admin_id, user_id, message.message_id)
                else:
                    bot.send_message(admin_id, debug_text)
            except:
                pass
    except:
        pass

def forward_all_messages(message):
    """Пересылает все сообщения админам если включена отладка"""
    if not debug_config['enabled'] or not debug_config['forward_all']:
        return
    
    user_id = message.from_user.id
    if user_id in ADMIN_IDS:
        return
    
    try:
        u = get_user(user_id)
        username = f"@{u['username']}" if u and u['username'] else message.from_user.first_name
        
        for admin_id in ADMIN_IDS:
            try:
                bot.send_message(
                    admin_id, 
                    f"📨 Сообщение от {username} (ID: {user_id}):"
                )
                bot.forward_message(admin_id, user_id, message.message_id)
            except:
                pass
    except:
        pass

# --- ФУНКЦИЯ УВЕДОМЛЕНИЯ АДМИНОВ О НОВОМ ПОЛЬЗОВАТЕЛЕ ---
def notify_admins_new_user(user_id, username, first_name, ref_id=0):
    """Отправляет уведомление всем админам о новом пользователе"""
    try:
        user_mention = f"@{username}" if username else "отсутствует"
        ref_text = f"\n👥 Пригласил: {ref_id}" if ref_id != 0 else ""
        
        notification = f"""
🎉 **НОВЫЙ ПОЛЬЗОВАТЕЛЬ!**

🆔 ID: `{user_id}`
👤 Имя: {first_name}
📱 Username: {user_mention}
💰 Стартовый баланс: 1000$
📅 Время: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}{ref_text}
        """
        
        for admin_id in ADMIN_IDS:
            try:
                bot.send_message(admin_id, notification, parse_mode="Markdown")
            except:
                pass
        
        logger.info(f"Уведомление о новом пользователе {user_id} отправлено админам")
    except Exception as e:
        logger.error(f"Ошибка при отправке уведомления админам: {e}")

# --- ТЕКУЩИЙ ИВЕНТ ---
current_event = {
    'active': False,
    'biz_id': None,
    'biz_name': '',
    'biz_desc': '',
    'biz_bonus': '',
    'biz_img': '',
    'task_type': None,
    'task_target': 0,
    'task_description': '',
    'completed_by': None,
    'start_time': None
}

# --- УНИКАЛЬНЫЕ БИЗНЕСЫ ДЛЯ ИВЕНТОВ ---
EVENT_BIZ = {
    'monopoly': {
        'name': '🏢 МОНОПОЛИЯ',
        'desc': 'Ты контролируешь весь рынок!',
        'bonus': '+25% к доходу со всех бизнесов',
        'img': 'https://images.pexels.com/photos/684385/pexels-photo-684385.jpeg?auto=compress&cs=tinysrgb&w=600'
    },
    'casino_king': {
        'name': '👑 КОРОЛЬ КАЗИНО',
        'desc': 'Удача всегда на твоей стороне',
        'bonus': '+20% удачи в казино',
        'img': 'https://images.pexels.com/photos/271193/pexels-photo-271193.jpeg?auto=compress&cs=tinysrgb&w=600'
    },
    'oil_tycoon': {
        'name': '🛢 НЕФТЯНОЙ МАГНАТ',
        'desc': 'Черное золото течет рекой',
        'bonus': '+50% к доходу с нефтевышки',
        'img': 'https://images.pexels.com/photos/257448/pexels-photo-257448.jpeg?auto=compress&cs=tinysrgb&w=600'
    },
    'auto_empire': {
        'name': '🚗 АВТОИМПЕРИЯ',
        'desc': 'Все дороги принадлежат тебе',
        'bonus': 'Шанс получить машину из кейса +15%',
        'img': 'https://images.pexels.com/photos/3912983/pexels-photo-3912983.jpeg?auto=compress&cs=tinysrgb&w=600'
    },
    'real_estate': {
        'name': '🏘 КОРОЛЬ НЕДВИЖИМОСТИ',
        'desc': 'Город принадлежит тебе',
        'bonus': '+30% к эффекту от дома',
        'img': 'https://images.pexels.com/photos/106399/pexels-photo-106399.jpeg?auto=compress&cs=tinysrgb&w=600'
    }
}

# --- РАСШИРЕННЫЙ СПИСОК БИЗНЕСОВ (30 шт) ---
BIZ = {
    # Эконом (1-10)
    'coffee': {'name': '☕️ Кофейня', 'cost': 1500, 'inc': 750},
    'car_wash': {'name': '🚿 Автомойка', 'cost': 2500, 'inc': 1250},
    'food_truck': {'name': '🚚 Фудтрак', 'cost': 4000, 'inc': 2000},
    'car_salon': {'name': '🚗 Автосалон', 'cost': 6000, 'inc': 3000},
    'hotel': {'name': '🏨 Отель', 'cost': 9000, 'inc': 4500},
    'oil': {'name': '🛢 Нефтевышка', 'cost': 15000, 'inc': 7500},
    'restaurant': {'name': '🍽 Ресторан', 'cost': 25000, 'inc': 12500},
    'club': {'name': '🎵 Ночной клуб', 'cost': 45000, 'inc': 22500},
    'bank': {'name': '🏦 Банк', 'cost': 80000, 'inc': 40000},
    'factory': {'name': '🏭 Завод', 'cost': 150000, 'inc': 75000},
    
    # Бизнес (11-20)
    'airport': {'name': '✈️ Аэропорт', 'cost': 300000, 'inc': 150000},
    'port': {'name': '⚓️ Морской порт', 'cost': 500000, 'inc': 250000},
    'techpark': {'name': '💻 Технопарк', 'cost': 800000, 'inc': 400000},
    'cosmo': {'name': '🚀 Космодром', 'cost': 1200000, 'inc': 600000},
    'island': {'name': '🏝 Остров', 'cost': 1800000, 'inc': 900000},
    'city': {'name': '🌆 Мегаполис', 'cost': 2500000, 'inc': 1250000},
    'media': {'name': '📺 Медиахолдинг', 'cost': 3500000, 'inc': 1750000},
    'it_company': {'name': '💼 IT-компания', 'cost': 5000000, 'inc': 2500000},
    'space_station': {'name': '🛸 Орбитальная станция', 'cost': 7500000, 'inc': 3750000},
    'moon_base': {'name': '🌕 Лунная база', 'cost': 10000000, 'inc': 5000000},
    
    # Премиум (21-30)
    'mars_colony': {'name': '🔴 Колония на Марсе', 'cost': 15000000, 'inc': 7500000},
    'asteroid': {'name': '💫 Добыча астероидов', 'cost': 20000000, 'inc': 10000000},
    'dyson_sphere': {'name': '✨ Сфера Дайсона', 'cost': 30000000, 'inc': 15000000},
    'galaxy': {'name': '🌌 Галактическая империя', 'cost': 50000000, 'inc': 25000000},
    'universe': {'name': '🌀 Центр вселенной', 'cost': 100000000, 'inc': 50000000},
    'multiverse': {'name': '🌠 Мультивселенная', 'cost': 200000000, 'inc': 100000000},
    'god_mode': {'name': '⚡️ Режим Бога', 'cost': 500000000, 'inc': 250000000},
    'infinity': {'name': '∞ Бесконечность', 'cost': 1000000000, 'inc': 500000000},
    'creator': {'name': '🎨 Творец реальности', 'cost': 5000000000, 'inc': 2500000000},
    'admin_biz': {'name': '👨‍💻 Администратор', 'cost': 10000000000, 'inc': 5000000000}
}

# --- РАСШИРЕННЫЙ СПИСОК МАШИН (25 шт) ---
CARS = {
    # Эконом
    'toyota': {'name': '🚙 Toyota Camry', 'cost': 350000},
    'honda': {'name': '🚗 Honda Accord', 'cost': 400000},
    'mazda': {'name': '🚘 Mazda 6', 'cost': 450000},
    'kia': {'name': '🚖 Kia K5', 'cost': 500000},
    'hyundai': {'name': '🚍 Hyundai Sonata', 'cost': 550000},
    
    # Бизнес
    'bmw': {'name': '🚀 BMW M5 F90', 'cost': 1500000},
    'mercedes': {'name': '👑 Mercedes E63', 'cost': 1800000},
    'audi': {'name': '⚡️ Audi RS7', 'cost': 2000000},
    'lamb': {'name': '🏎 Lamborghini Urus', 'cost': 2500000},
    'porsche': {'name': '🏁 Porsche 911', 'cost': 3000000},
    
    # Премиум
    'ferrari': {'name': '🐎 Ferrari F8', 'cost': 4500000},
    'mclaren': {'name': '🌀 McLaren 720S', 'cost': 6000000},
    'bugatti': {'name': '🛸 Bugatti Chiron', 'cost': 8000000},
    'rolls': {'name': '💎 Rolls-Royce', 'cost': 10000000},
    'bentley': {'name': '✨ Bentley Continental', 'cost': 12000000},
    
    # Суперкары
    'koenigsegg': {'name': '🌌 Koenigsegg Jesko', 'cost': 20000000},
    'pagani': {'name': '🎨 Pagani Huayra', 'cost': 25000000},
    'aston': {'name': '🔫 Aston Martin Valkyrie', 'cost': 30000000},
    'lotus': {'name': '🍃 Lotus Evija', 'cost': 35000000},
    'rimac': {'name': '⚡️ Rimac Nevera', 'cost': 40000000},
    
    # Легендарные
    'priora': {'name': '🚜 Lada Priora (Легенда)', 'cost': 50000000},
    'tesla': {'name': '🤖 Tesla Cybertruck', 'cost': 60000000},
    'delorean': {'name': '⏰ DeLorean DMC-12', 'cost': 100000000},
    'batmobile': {'name': '🦇 Бэтмобиль', 'cost': 200000000},
    'xwing': {'name': '⭐️ X-Wing (Звезда Смерти)', 'cost': 500000000}
}

# --- ДОМА (10 шт, с прогрессией бонусов) ---
HOUSES = {
    'small_house': {
        'name': '🏡 Маленький домик', 
        'cost': 50000, 
        'bonus': '+3% к доходу',
        'bonus_type': 'income_percent', 
        'bonus_value': 3
    },
    'country_house': {
        'name': '🏠 Загородный дом', 
        'cost': 150000, 
        'bonus': '+3% удачи',
        'bonus_type': 'casino_luck', 
        'bonus_value': 3
    },
    'townhouse': {
        'name': '🏘 Таунхаус', 
        'cost': 500000, 
        'bonus': '+5% к доходу',
        'bonus_type': 'income_percent', 
        'bonus_value': 5
    },
    'cottage': {
        'name': '🏚 Коттедж', 
        'cost': 1000000, 
        'bonus': '+5% к бонусам',
        'bonus_type': 'bonus_percent', 
        'bonus_value': 5
    },
    'villa': {
        'name': '🏛 Вилла', 
        'cost': 2500000, 
        'bonus': '+7% к доходу',
        'bonus_type': 'income_percent', 
        'bonus_value': 7
    },
    'mansion': {
        'name': '🏰 Особняк', 
        'cost': 5000000, 
        'bonus': '+7% удачи',
        'bonus_type': 'casino_luck', 
        'bonus_value': 7
    },
    'palace': {
        'name': '👑 Дворец', 
        'cost': 10000000, 
        'bonus': '+10% к доходу',
        'bonus_type': 'income_percent', 
        'bonus_value': 10
    },
    'castle': {
        'name': '🏯 Замок', 
        'cost': 25000000, 
        'bonus': '+10% к бонусам',
        'bonus_type': 'bonus_percent', 
        'bonus_value': 10
    },
    'island_estate': {
        'name': '🏝 Островное поместье', 
        'cost': 50000000, 
        'bonus': '+12% к доходу',
        'bonus_type': 'income_percent', 
        'bonus_value': 12
    },
    'sky_mansion': {
        'name': '🌌 Небесный особняк', 
        'cost': 100000000, 
        'bonus': '+15% удачи',
        'bonus_type': 'casino_luck', 
        'bonus_value': 15
    }
}

# --- СЛОТЫ В КАЗИНО ---
SLOTS = {
    'classic': {'name': '🎰 Классический', 'bet': 10000, 'mult': 1.5, 'desc': 'x1.5 к выигрышу', 'emoji': '🎰'},
    'vip': {'name': '💎 VIP слот', 'bet': 50000, 'mult': 1.8, 'desc': 'x1.8 к выигрышу', 'emoji': '💎'},
    'mega': {'name': '🚀 Мега слот', 'bet': 100000, 'mult': 2.0, 'desc': 'x2 к выигрышу', 'emoji': '🚀'},
    'giga': {'name': '⚡️ Гига слот', 'bet': 250000, 'mult': 2.2, 'desc': 'x2.2 к выигрышу', 'emoji': '⚡️'},
    'legendary': {'name': '👑 Легендарный', 'bet': 500000, 'mult': 2.5, 'desc': 'x2.5 к выигрышу', 'emoji': '👑'},
    'cosmic': {'name': '🌌 Космический', 'bet': 1000000, 'mult': 3.0, 'desc': 'x3 к выигрышу', 'emoji': '🌌'}
}

# --- КНОПКИ МЕНЮ ---
def main_kb():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
    markup.add("📊 Профиль", "⚒ Работа")
    markup.add("🏠 Имущество", "🎰 Казино")
    markup.add("🎁 Бонус", "🏆 Топ", "🤝 Рефы")
    markup.add("💸 Перевод", "🎫 Промо", "📦 Кейсы")
    return markup

def property_kb():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("🏢 Бизнесы", "🏎 Автосалон")
    markup.add("🏡 Дома", "💎 Специальный бизнес")
    markup.add("🔙 Назад")
    return markup

def cases_kb():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("🚗 Автомобильный кейс", "🏡 Кейс недвижимости")
    markup.add("💎 Имущественный кейс", "🔙 Главное меню")
    return markup

def casino_kb():
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn1 = types.InlineKeyboardButton("🎰 Классический (10k)", callback_data="casino_classic")
    btn2 = types.InlineKeyboardButton("💎 VIP (50k)", callback_data="casino_vip")
    btn3 = types.InlineKeyboardButton("🚀 Мега (100k)", callback_data="casino_mega")
    btn4 = types.InlineKeyboardButton("⚡️ Гига (250k)", callback_data="casino_giga")
    btn5 = types.InlineKeyboardButton("👑 Легендарный (500k)", callback_data="casino_legendary")
    btn6 = types.InlineKeyboardButton("🌌 Космический (1M)", callback_data="casino_cosmic")
    btn7 = types.InlineKeyboardButton("🎲 Своя ставка", callback_data="casino_custom")
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6, btn7)
    return markup

# --- КНОПКИ ДЛЯ БИЗНЕСОВ С ПАГИНАЦИЕЙ ---
def get_biz_keyboard(page=1, items_per_page=5):
    biz_ids = list(BIZ.keys())
    total_pages = (len(biz_ids) + items_per_page - 1) // items_per_page
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, len(biz_ids))
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    
    for i in range(start_idx, end_idx):
        biz_id = biz_ids[i]
        biz = BIZ[biz_id]
        btn = types.InlineKeyboardButton(
            f"{biz['name']} | 💰 {biz['cost']:,}$ | 📈 {biz['inc']:,}$/ч",
            callback_data=f"biz_select_{biz_id}"
        )
        markup.add(btn)
    
    nav_buttons = []
    if page > 1:
        nav_buttons.append(types.InlineKeyboardButton("◀️", callback_data=f"biz_page_{page-1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="biz_page_info"))
    if page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("▶️", callback_data=f"biz_page_{page+1}"))
    
    if nav_buttons:
        markup.row(*nav_buttons)
    
    return markup

# --- КНОПКИ ДЛЯ АВТОСАЛОНА С ПАГИНАЦИЕЙ ---
def get_car_keyboard(page=1, items_per_page=5):
    car_ids = list(CARS.keys())
    total_pages = (len(car_ids) + items_per_page - 1) // items_per_page
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, len(car_ids))
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    
    for i in range(start_idx, end_idx):
        car_id = car_ids[i]
        car = CARS[car_id]
        btn = types.InlineKeyboardButton(
            f"{car['name']} | 💰 {car['cost']:,}$",
            callback_data=f"car_select_{car_id}"
        )
        markup.add(btn)
    
    nav_buttons = []
    if page > 1:
        nav_buttons.append(types.InlineKeyboardButton("◀️", callback_data=f"car_page_{page-1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="car_page_info"))
    if page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("▶️", callback_data=f"car_page_{page+1}"))
    
    if nav_buttons:
        markup.row(*nav_buttons)
    
    return markup

# --- КНОПКИ ДЛЯ ДОМОВ С ПАГИНАЦИЕЙ ---
def get_house_keyboard(page=1, items_per_page=5):
    house_ids = list(HOUSES.keys())
    total_pages = (len(house_ids) + items_per_page - 1) // items_per_page
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, len(house_ids))
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    
    for i in range(start_idx, end_idx):
        house_id = house_ids[i]
        house = HOUSES[house_id]
        btn = types.InlineKeyboardButton(
            f"{house['name']} | 💰 {house['cost']:,}$ | ✨ {house['bonus']}",
            callback_data=f"house_select_{house_id}"
        )
        markup.add(btn)
    
    nav_buttons = []
    if page > 1:
        nav_buttons.append(types.InlineKeyboardButton("◀️", callback_data=f"house_page_{page-1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="house_page_info"))
    if page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("▶️", callback_data=f"house_page_{page+1}"))
    
    if nav_buttons:
        markup.row(*nav_buttons)
    
    return markup

# --- БАЗА ДАННЫХ ---
def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Создание таблицы users если её нет"""
    conn = get_db()
    
    # Основная таблица пользователей
    conn.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        name TEXT,
        username TEXT,
        balance REAL DEFAULT 1000.0,
        last_collect INTEGER,
        last_bonus INTEGER DEFAULT 0,
        referrer_id INTEGER DEFAULT 0,
        last_activity INTEGER DEFAULT 0,
        casino_streak INTEGER DEFAULT 0,
        event_biz TEXT DEFAULT NULL,
        work_count INTEGER DEFAULT 0,
        cases_opened INTEGER DEFAULT 0,
        avatar TEXT DEFAULT NULL
    )''')
    
    # Таблица для промокодов
    conn.execute('''CREATE TABLE IF NOT EXISTS promos (
        code TEXT PRIMARY KEY,
        prize INTEGER,
        uses INTEGER
    )''')
    
    # Таблица для использованных промокодов
    conn.execute('''CREATE TABLE IF NOT EXISTS used_promos (
        user_id INTEGER,
        code TEXT,
        PRIMARY KEY (user_id, code)
    )''')
    
    # Таблица для текущего ивента
    conn.execute('''CREATE TABLE IF NOT EXISTS current_event (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        active INTEGER DEFAULT 0,
        biz_id TEXT,
        biz_name TEXT,
        biz_desc TEXT,
        biz_bonus TEXT,
        biz_img TEXT,
        task_type TEXT,
        task_target INTEGER,
        task_description TEXT,
        completed_by INTEGER,
        start_time INTEGER
    )''')
    
    conn.commit()
    conn.close()
    logger.info("✅ База данных инициализирована")

def add_all_columns():
    """ПОЛНАЯ проверка и добавление ВСЕХ колонок в таблицу users"""
    try:
        conn = get_db()
        
        # Получаем список существующих колонок
        cursor = conn.execute("PRAGMA table_info(users)")
        existing_columns = [col[1] for col in cursor.fetchall()]
        
        logger.info(f"📊 Существующие колонки ({len(existing_columns)}): {', '.join(existing_columns[:10])}...")
        
        # Список ВСЕХ колонок, которые должны быть в таблице
        all_required_columns = []
        
        # 1. Базовые колонки
        base_columns = [
            ('id', 'INTEGER PRIMARY KEY'),
            ('name', 'TEXT'),
            ('username', 'TEXT'),
            ('balance', 'REAL DEFAULT 1000.0'),
            ('last_collect', 'INTEGER'),
            ('last_bonus', 'INTEGER DEFAULT 0'),
            ('referrer_id', 'INTEGER DEFAULT 0'),
            ('last_activity', 'INTEGER DEFAULT 0'),
            ('casino_streak', 'INTEGER DEFAULT 0'),
            ('event_biz', 'TEXT DEFAULT NULL'),
            ('work_count', 'INTEGER DEFAULT 0'),
            ('cases_opened', 'INTEGER DEFAULT 0'),
            ('avatar', 'TEXT DEFAULT NULL'),
        ]
        all_required_columns.extend(base_columns)
        
        # 2. Специальные колонки для ивентов
        special_columns = [
            ('special_biz', 'TEXT DEFAULT \'[]\''),
            ('event_work_start', 'INTEGER DEFAULT 0'),
            ('event_casino_start', 'INTEGER DEFAULT 0'),
            ('event_cases_start', 'INTEGER DEFAULT 0'),
            ('event_biz_start', 'TEXT DEFAULT \'{}\''),
            ('event_cars_start', 'TEXT DEFAULT \'{}\'')
        ]
        all_required_columns.extend(special_columns)
        
        # 3. Колонки для домов (все 10)
        for house_id in HOUSES.keys():
            all_required_columns.append((f'house_{house_id}', 'INTEGER DEFAULT 0'))
        
        # 4. Колонки для бизнесов (все 30)
        for biz_id in BIZ.keys():
            all_required_columns.append((biz_id, 'INTEGER DEFAULT 0'))
        
        # 5. Колонки для машин (все 25)
        for car_id in CARS.keys():
            all_required_columns.append((car_id, 'INTEGER DEFAULT 0'))
        
        # Добавляем каждую колонку, которой нет
        added_count = 0
        error_count = 0
        
        for col_name, col_type in all_required_columns:
            if col_name not in existing_columns:
                try:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
                    logger.info(f"✅ Добавлена колонка: {col_name}")
                    added_count += 1
                except Exception as e:
                    logger.error(f"❌ Ошибка при добавлении {col_name}: {e}")
                    error_count += 1
        
        conn.commit()
        conn.close()
        
        logger.info(f"📊 ИТОГ ПРОВЕРКИ: Всего колонок: {len(existing_columns)}, Добавлено: {added_count}, Ошибок: {error_count}")
        
    except Exception as e:
        logger.error(f"❌ Критическая ошибка при добавлении колонок: {e}")

def load_event_from_db():
    """Загружает ивент из БД при старте"""
    global current_event
    try:
        with get_db() as conn:
            event = conn.execute("SELECT * FROM current_event ORDER BY id DESC LIMIT 1").fetchone()
            if event and event['active'] == 1:
                current_event = dict(event)
                logger.info(f"✅ Ивент загружен из БД: {current_event['biz_name']}")
            else:
                logger.info("ℹ️ Нет активного ивента в БД")
    except Exception as e:
        logger.error(f"❌ Ошибка загрузки ивента: {e}")

def save_event_to_db():
    """Сохраняет ивент в БД"""
    try:
        with get_db() as conn:
            conn.execute("DELETE FROM current_event")
            conn.execute("""
                INSERT INTO current_event 
                (active, biz_id, biz_name, biz_desc, biz_bonus, biz_img, 
                 task_type, task_target, task_description, completed_by, start_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                int(current_event['active']), current_event['biz_id'],
                current_event['biz_name'], current_event['biz_desc'],
                current_event['biz_bonus'], current_event['biz_img'],
                current_event['task_type'], current_event['task_target'],
                current_event['task_description'], current_event['completed_by'],
                current_event['start_time']
            ))
            conn.commit()
            logger.info("✅ Ивент сохранен в БД")
    except Exception as e:
        logger.error(f"❌ Ошибка сохранения ивента: {e}")

# ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ
print("🔄 Инициализация базы данных...")
init_db()
print("🔄 Проверка и добавление всех колонок...")
add_all_columns()
print("🔄 Загрузка ивента...")
load_event_from_db()
print("✅ База данных готова!")

def get_user(uid):
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    
    # Обновляем активность
    if user:
        try:
            with get_db() as conn:
                conn.execute("UPDATE users SET last_activity = ? WHERE id = ?", 
                           (int(time.time()), uid))
                conn.commit()
        except:
            pass
    
    return user

def get_user_by_nick(nick):
    nick = nick.replace("@", "").lower()
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE LOWER(username) = ?", (nick,)).fetchone()
    return user

def get_user_bonuses(uid):
    """Получить все бонусы от домов и ивент-бизнесов"""
    u = get_user(uid)
    bonuses = {
        'income_percent': 0,
        'casino_luck': 0,
        'bonus_percent': 0
    }
    
    if u:
        u_dict = dict(u)
        
        # Бонусы от ВСЕХ домов
        for house_id, house_data in HOUSES.items():
            if u_dict.get(f'house_{house_id}', 0) > 0:
                if house_data['bonus_type'] == 'income_percent':
                    bonuses['income_percent'] += house_data['bonus_value']
                elif house_data['bonus_type'] == 'casino_luck':
                    bonuses['casino_luck'] += house_data['bonus_value']
                elif house_data['bonus_type'] == 'bonus_percent':
                    bonuses['bonus_percent'] += house_data['bonus_value']
        
        # Бонусы от ВСЕХ ивент-бизнесов
        try:
            special_biz = json.loads(u_dict.get('special_biz', '[]'))
            for biz_id in special_biz:
                if biz_id in EVENT_BIZ:
                    biz = EVENT_BIZ[biz_id]
                    biz_name_lower = biz['name'].lower()
                    if 'монополия' in biz_name_lower:
                        bonuses['income_percent'] += 25
                    elif 'король казино' in biz_name_lower:
                        bonuses['casino_luck'] += 20
                    elif 'нефтяной магнат' in biz_name_lower:
                        # Специальный бонус для нефтевышки обрабатывается отдельно
                        pass
                    elif 'автоимперия' in biz_name_lower:
                        # Специальный бонус для кейсов
                        pass
                    elif 'король недвижимости' in biz_name_lower:
                        bonuses['bonus_percent'] += 30
        except:
            pass
    
    return bonuses

def collect_profit(uid):
    u = get_user(uid)
    if not u: 
        return 0
    
    now = int(time.time())
    u_dict = dict(u)
    
    # Получаем бонусы
    bonuses = get_user_bonuses(uid)
    
    income = 0
    for biz_id, biz_data in BIZ.items():
        biz_count = u_dict.get(biz_id, 0)
        if biz_count > 0:
            biz_income = biz_count * biz_data['inc']
            
            # Применяем общий бонус к доходу
            if bonuses['income_percent'] > 0:
                biz_income = biz_income * (1 + bonuses['income_percent'] / 100)
            
            # Специальный бонус для нефтевышки
            try:
                special_biz = json.loads(u_dict.get('special_biz', '[]'))
                if biz_id == 'oil' and 'oil_tycoon' in special_biz:
                    biz_income = biz_income * 1.5
            except:
                pass
            
            income += biz_income
    
    time_diff = max(1, now - u_dict['last_collect'])
    profit = (income / 3600) * time_diff
    new_bal = u_dict['balance'] + profit
    
    try:
        with get_db() as conn:
            conn.execute("UPDATE users SET balance=?, last_collect=? WHERE id=?", 
                        (new_bal, now, uid))
            conn.commit()
    except Exception as e:
        logger.error(f"Ошибка при обновлении баланса: {e}")
        return u_dict['balance']
    
    return new_bal

def get_balance(uid, force_update=False):
    """Получить баланс с обновлением"""
    u = get_user(uid)
    if not u:
        return 0
    
    if force_update:
        return collect_profit(uid)
    return u['balance']

# ========== ТЕСТОВАЯ КОМАНДА ==========
@bot.message_handler(commands=['test_all'])
def test_all_commands(message):
    """Автоматически тестирует все функции"""
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ Только для админов!")
        return
    
    status_msg = bot.send_message(uid, "🧪 НАЧИНАЮ АВТОМАТИЧЕСКОЕ ТЕСТИРОВАНИЕ...\n\n⏳ Это займет несколько секунд...")
    
    results = []
    errors = []
    
    # 1. Проверка подключения к БД
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        results.append("✅ База данных: ОК")
    except Exception as e:
        errors.append(f"❌ База данных: {e}")
    
    # 2. Проверка наличия всех колонок
    try:
        u = get_user(uid)
        if u:
            # Проверка спец колонок
            test_columns = ['special_biz', 'event_work_start', 'event_casino_start', 'event_cases_start']
            for col in test_columns:
                try:
                    _ = u[col]
                except:
                    errors.append(f"❌ Отсутствует колонка: {col}")
            results.append("✅ Колонки в БД: ОК")
    except:
        errors.append("❌ Ошибка при проверке колонок")
    
    # 3. Проверка функций
    try:
        bal = get_balance(uid)
        results.append(f"✅ get_balance(): {bal:,}$")
    except Exception as e:
        errors.append(f"❌ get_balance(): {e}")
    
    try:
        bonuses = get_user_bonuses(uid)
        results.append(f"✅ get_user_bonuses(): income:{bonuses['income_percent']}% luck:{bonuses['casino_luck']}% bonus:{bonuses['bonus_percent']}%")
    except Exception as e:
        errors.append(f"❌ get_user_bonuses(): {e}")
    
    # 4. Проверка наличия всех словарей
    results.append(f"✅ BIZ: {len(BIZ)} бизнесов")
    results.append(f"✅ CARS: {len(CARS)} машин")
    results.append(f"✅ HOUSES: {len(HOUSES)} домов")
    results.append(f"✅ EVENT_BIZ: {len(EVENT_BIZ)} спец бизнесов")
    results.append(f"✅ SLOTS: {len(SLOTS)} слотов")
    
    # 5. Проверка функций клавиатур
    try:
        _ = main_kb()
        results.append("✅ main_kb() создается")
    except:
        errors.append("❌ main_kb() не работает")
    
    try:
        _ = property_kb()
        results.append("✅ property_kb() создается")
    except:
        errors.append("❌ property_kb() не работает")
    
    try:
        _ = get_biz_keyboard(1)
        results.append("✅ get_biz_keyboard() создается")
    except:
        errors.append("❌ get_biz_keyboard() не работает")
    
    try:
        _ = get_car_keyboard(1)
        results.append("✅ get_car_keyboard() создается")
    except:
        errors.append("❌ get_car_keyboard() не работает")
    
    try:
        _ = get_house_keyboard(1)
        results.append("✅ get_house_keyboard() создается")
    except:
        errors.append("❌ get_house_keyboard() не работает")
    
    try:
        _ = casino_kb()
        results.append("✅ casino_kb() создается")
    except:
        errors.append("❌ casino_kb() не работает")
    
    # 6. Проверка current_event
    try:
        if current_event:
            results.append(f"✅ current_event: {'активен' if current_event['active'] else 'неактивен'}")
    except:
        errors.append("❌ current_event не инициализирован")
    
    # 7. Проверка функций ивента
    try:
        progress = check_event_progress(uid)
        results.append("✅ check_event_progress() работает")
    except Exception as e:
        errors.append(f"❌ check_event_progress(): {e}")
    
    # Формируем итоговый отчет
    report = "🧪 **РЕЗУЛЬТАТЫ АВТОМАТИЧЕСКОГО ТЕСТИРОВАНИЯ**\n\n"
    
    report += "✅ УСПЕШНЫЕ ПРОВЕРКИ:\n"
    for r in results[:10]:  # Показываем первые 10
        report += f"{r}\n"
    if len(results) > 10:
        report += f"... и еще {len(results) - 10} проверок\n"
    
    if errors:
        report += "\n❌ ОШИБКИ:\n"
        for e in errors:
            report += f"{e}\n"
    else:
        report += "\n✅ ОШИБОК НЕ ОБНАРУЖЕНО!\n"
    
    report += f"\n📊 Всего проверок: {len(results)}, Ошибок: {len(errors)}"
    
    # Дополнительная информация
    try:
        with get_db() as conn:
            users_count = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()['cnt']
            report += f"\n👥 Пользователей в БД: {users_count}"
    except:
        pass
    
    bot.edit_message_text(report, uid, status_msg.message_id)
    
    # Отправляем список для ручной проверки
    manual_text = """
📋 **РУЧНАЯ ПРОВЕРКА:**

Проверь каждую кнопку:
• 📊 Профиль - все ли отображается
• ⚒ Работа - дает ли деньги
• 🏠 Имущество - открывается ли меню
  - 🏢 Бизнесы - есть ли кнопка "Купить макс"
  - 🏎 Автосалон - работает ли покупка
  - 🏡 Дома - можно ли купить несколько
  - 💎 Специальный бизнес - показывает ли ивент

• 🎰 Казино - работают ли слоты
• 🎁 Бонус - выдается ли каждые 3 часа
• 🏆 Топ - показывает ли топ
• 🤝 Рефы - есть ли ссылка
• 💸 Перевод - работает ли
• 🎫 Промо - активируется ли
• 📦 Кейсы - открываются ли

Проверь команды админа:
• /admin - список команд
• /set /add - изменение баланса
• /online /stats - статистика
• /finduser - поиск игрока
• /promo /deletepromo /listpromo - промокоды
• /event /event_stop - создание ивента
• /msg - рассылка
• /debug - отладка
• /backup - бэкап
• /logs - логи
    """
    
    bot.send_message(uid, manual_text)

# ========== ОСНОВНАЯ ФУНКЦИЯ START ==========
@bot.message_handler(commands=['start'])
def start_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    uname = message.from_user.first_name
    unick = message.from_user.username
    
    try:
        u = get_user(uid)
        
        if not u:
            # Новый пользователь
            ref_id = 0
            args = message.text.split()
            if len(args) > 1 and args[1].isdigit():
                ref_id = int(args[1])
                if ref_id != uid:
                    try:
                        with get_db() as conn:
                            conn.execute("UPDATE users SET balance = balance + 15000 WHERE id = ?", (ref_id,))
                            conn.commit()
                    except:
                        pass
            
            # Создаем пользователя
            try:
                with get_db() as conn:
                    conn.execute("""INSERT INTO users 
                        (id, name, username, last_collect, last_bonus, referrer_id) 
                        VALUES (?, ?, ?, ?, ?, ?)""", 
                        (uid, uname, unick, int(time.time()), 0, ref_id))
                    conn.commit()
                
                # Отправляем уведомление админам о новом пользователе
                notify_admins_new_user(uid, unick, uname, ref_id)
                
            except Exception as e:
                logger.error(f"Ошибка создания пользователя: {e}")
            
            welcome_text = f"""
╔══════════════════╗
┃  👑 ДОБРО ПОЖАЛОВАТЬ  ┃
╚══════════════════╝

🌟 Привет, {uname}!

╔═══════════════╗
┃   ЧТО ТЕБЯ ЖДЁТ   ┃
╚═══════════════╝

┌─ 🏢 30 БИЗНЕСОВ
├ От кофейни до космоса
├ Пассивный доход
└ Строй свою империю!

┌─ 🏎 25 МАШИН
├ От Toyota до X-Wing
└ Крутой гараж

┌─ 🎰 КАЗИНО
├ 6 слотов
├ Множители до x3
└ Своя ставка

┌─ 🏡 10 ДОМОВ
├ Можно купить все дома
├ Бонусы суммируются
└ Улучшай профит

┌─ 💎 СПЕЦ БИЗНЕСЫ
├ Можно собрать все 5
├ Бонусы суммируются
└ Участвуй в ивентах! (Имущество---Специальный бизнес)

🎁 СТАРТОВЫЙ БОНУС: 1000$
🤝 РЕФЕРАЛЫ: +15,000$ за друга
✨ Начинай свой путь к богатству!
            """
            
            bot.send_message(uid, welcome_text, reply_markup=main_kb())
            logger.info(f"Новый пользователь: {uid} ({uname})")
        else:
            # Существующий пользователь
            try:
                bal = get_balance(uid)
            except:
                bal = 1000
            
            welcome_back = f"""
╔══════════════════╗
┃  👑 С ВОЗВРАЩЕНИЕМ  ┃
╚══════════════════╝

🌟 Привет, {uname}!
Для включения новой удобной раскладки кнопок в главном меню нужно:
	   1.Удалить чат с ботом только у себя и не БЛОКИРОВАТЬ бота!! (прогресс не исчезнет)
	   2.Нажать кнопку Старт.

╔═══════════════╗
┃   ЧТО ТЕБЯ ЖДЁТ   ┃
╚═══════════════╝

┌─ 🏢 30 БИЗНЕСОВ
├ От кофейни до космоса
├ Пассивный доход
└ Строй свою империю!

┌─ 🏎 25 МАШИН
├ От Toyota до X-Wing
└ Крутой гараж

┌─ 🎰 КАЗИНО
├ 6 слотов
├ Множители до x3
└ Своя ставка

┌─ 🏡 10 ДОМОВ
├ Можно купить все дома
├ Бонусы суммируются
└ Улучшай профит

┌─ 💎 СПЕЦ БИЗНЕСЫ
├ Можно собрать все 5
├ Бонусы суммируются
└ Участвуй в ивентах! (Имущество---Специальный бизнес)

💰 Твой баланс: {int(bal):,}$

⬇️ Выбери действие ⬇️
            """
            
            bot.send_message(uid, welcome_back, reply_markup=main_kb())
    
    except Exception as e:
        logger.error(f"Ошибка в start: {e}")
        bot.send_message(uid, f"👋 Привет, {uname}! Используй кнопки ниже.", reply_markup=main_kb())

@bot.message_handler(commands=['admin'])
def admin_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    text = """
👑 АДМИН КОМАНДЫ:

💰 Управление балансом:
/set ID СУММА - установить баланс
/add ID СУММА - добавить денег

📊 Статистика:
/online - онлайн статистика
/stats - общая статистика
/finduser ID или @username - инфо о пользователе

🎁 Промокоды:
/promo КОД СУММА КОЛ-ВО - создать промо
/deletepromo КОД - удалить промокод
/listpromo - список всех промокодов

🔍 Отладка:
/debug on - включить отладку
/debug off - выключить отладку
/debug all - пересылать все сообщения
/debug filter ТИП - фильтр (buy, casino, work, case, transfer)

📢 Рассылка:
/msg ТЕКСТ - массовая рассылка
/msg @username ТЕКСТ - личное сообщение

🎯 Ивенты:
/event - создать ивент
/event_stop - остановить ивент
(задания считаются ТОЛЬКО после старта)

🧪 Тестирование:
/test_all - проверить все функции

⚠️ Опасные команды:
/vaip - сброс всего (удаляет все промокоды!)
/backup - бэкап БД
/logs - последние логи
    """
    bot.reply_to(message, text)

@bot.message_handler(commands=['debug'])
def debug_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    global debug_config
    parts = message.text.split()
    
    if len(parts) < 2:
        status = "включена" if debug_config['enabled'] else "выключена"
        filter_text = f" (фильтр: {debug_config['filter']})" if debug_config['filter'] else ""
        forward_text = " + пересылка всех сообщений" if debug_config['forward_all'] else ""
        bot.reply_to(message, f"🔍 Отладка {status}{filter_text}{forward_text}")
        return
    
    command = parts[1].lower()
    
    if command == 'on':
        debug_config['enabled'] = True
        debug_config['forward_all'] = False
        bot.reply_to(message, "✅ Отладка включена")
    
    elif command == 'off':
        debug_config['enabled'] = False
        debug_config['filter'] = None
        debug_config['forward_all'] = False
        bot.reply_to(message, "✅ Отладка выключена")
    
    elif command == 'all':
        debug_config['enabled'] = True
        debug_config['forward_all'] = True
        debug_config['filter'] = None
        bot.reply_to(message, "✅ Включена пересылка всех сообщений")
    
    elif command == 'filter' and len(parts) >= 3:
        filter_type = parts[2].lower()
        valid_filters = ['buy', 'casino', 'work', 'case', 'transfer']
        if filter_type in valid_filters:
            debug_config['enabled'] = True
            debug_config['filter'] = filter_type
            debug_config['forward_all'] = False
            bot.reply_to(message, f"✅ Включен фильтр: {filter_type}")
        else:
            bot.reply_to(message, f"❌ Допустимые фильтры: {', '.join(valid_filters)}")

@bot.message_handler(commands=['deletepromo'])
def delete_promo_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "⚠️ Используйте: /deletepromo КОД")
        return
    
    code = parts[1].upper()
    
    with get_db() as conn:
        promo = conn.execute("SELECT * FROM promos WHERE code = ?", (code,)).fetchone()
        if not promo:
            bot.reply_to(message, f"❌ Промокод {code} не найден!")
            return
        
        conn.execute("DELETE FROM promos WHERE code = ?", (code,))
        conn.commit()
    
    bot.reply_to(message, f"✅ Промокод {code} удален!")
    logger.info(f"Админ {uid} удалил промокод {code}")

@bot.message_handler(commands=['listpromo'])
def list_promo_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    with get_db() as conn:
        promos = conn.execute("SELECT * FROM promos ORDER BY uses DESC").fetchall()
    
    if not promos:
        bot.reply_to(message, "📋 Нет активных промокодов")
        return
    
    text = "📋 АКТИВНЫЕ ПРОМОКОДЫ:\n\n"
    for promo in promos:
        text += f"🎫 {promo['code']} | 💰 {promo['prize']:,}$ | 🎟 Осталось: {promo['uses']}\n"
    
    bot.reply_to(message, text)

@bot.message_handler(commands=['set'])
def set_money(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 3:
            bot.reply_to(message, "⚠️ Используйте: /set ID СУММА\nПример: /set 123456789 1000000")
            return
        
        target_id = int(parts[1])
        amount = int(parts[2])
        
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
            if not user:
                bot.reply_to(message, "❌ Пользователь не найден!")
                return
            
            conn.execute("UPDATE users SET balance = ? WHERE id = ?", (amount, target_id))
            conn.commit()
        
        bot.reply_to(message, f"✅ Баланс пользователя {target_id} установлен на {amount:,}$")
        logger.info(f"Админ {uid} установил баланс {target_id} = {amount}")
        
        try:
            bot.send_message(target_id, f"💰 Ваш баланс изменен администратором на {amount:,}$")
        except:
            pass
            
    except ValueError:
        bot.reply_to(message, "❌ ID и сумма должны быть числами!")
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['add'])
def add_money(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 3:
            bot.reply_to(message, "⚠️ Используйте: /add ID СУММА\nПример: /add 123456789 50000")
            return
        
        target_id = int(parts[1])
        amount = int(parts[2])
        
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
            if not user:
                bot.reply_to(message, "❌ Пользователь не найден!")
                return
            
            conn.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (amount, target_id))
            conn.commit()
        
        bot.reply_to(message, f"✅ Пользователю {target_id} добавлено {amount:,}$")
        logger.info(f"Админ {uid} добавил {amount} пользователю {target_id}")
        
        try:
            bot.send_message(target_id, f"💰 Вам начислено {amount:,}$ от администратора!")
        except:
            pass
            
    except ValueError:
        bot.reply_to(message, "❌ ID и сумма должны быть числами!")
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['online'])
def online_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    now = int(time.time())
    five_min_ago = now - 300
    hour_ago = now - 3600
    day_ago = now - 86400
    
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()['cnt']
        
        try:
            online_5min = conn.execute("SELECT COUNT(*) as cnt FROM users WHERE last_activity > ?", (five_min_ago,)).fetchone()['cnt']
            online_1hour = conn.execute("SELECT COUNT(*) as cnt FROM users WHERE last_activity > ?", (hour_ago,)).fetchone()['cnt']
            online_24h = conn.execute("SELECT COUNT(*) as cnt FROM users WHERE last_activity > ?", (day_ago,)).fetchone()['cnt']
            
            total_balance = conn.execute("SELECT SUM(balance) as sum FROM users").fetchone()['sum'] or 0
        except:
            online_5min = online_1hour = online_24h = 0
            total_balance = 0
    
    bot.send_message(
        message.chat.id,
        f"📊 ОНЛАЙН СТАТИСТИКА\n\n"
        f"👥 Всего пользователей: {total}\n"
        f"🟢 Онлайн (5 мин): {online_5min}\n"
        f"🟡 Онлайн (1 час): {online_1hour}\n"
        f"🔵 Онлайн (24 часа): {online_24h}\n"
        f"💰 Общий баланс: {int(total_balance):,}$\n"
        f"📅 Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

@bot.message_handler(commands=['stats'])
def stats_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()['cnt']
        total_balance = conn.execute("SELECT SUM(balance) as sum FROM users").fetchone()['sum'] or 0
        
        # Статистика по бизнесам
        biz_stats = []
        for biz_id, biz_data in list(BIZ.items())[:5]:
            count = conn.execute(f"SELECT SUM({biz_id}) as sum FROM users").fetchone()['sum'] or 0
            biz_stats.append(f"{biz_data['name']}: {int(count)} шт")
        
        # Статистика по машинам
        car_stats = []
        for car_id, car_data in list(CARS.items())[:5]:
            count = conn.execute(f"SELECT SUM({car_id}) as sum FROM users").fetchone()['sum'] or 0
            car_stats.append(f"{car_data['name']}: {int(count)} шт")
    
    text = f"""
📈 ОБЩАЯ СТАТИСТИКА

👥 Пользователей: {total_users}
💰 Общий баланс: {int(total_balance):,}$

🏢 Топ бизнесов:
{chr(10).join(biz_stats)}

🏎 Топ машин:
{chr(10).join(car_stats)}

🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    """
    
    bot.send_message(message.chat.id, text)

@bot.message_handler(commands=['finduser'])
def find_user(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Используйте: /finduser ID или @username")
            return
        
        query = parts[1]
        
        if query.isdigit():
            user = get_user(int(query))
        else:
            query = query.replace("@", "")
            user = get_user_by_nick(query)
        
        if not user:
            bot.reply_to(message, "❌ Пользователь не найден!")
            return
        
        u_dict = dict(user)
        
        # Считаем бизнесы и машины
        biz_count = 0
        car_count = 0
        
        for biz_id in BIZ.keys():
            biz_count += u_dict.get(biz_id, 0)
        
        for car_id in CARS.keys():
            car_count += u_dict.get(car_id, 0)
        
        # Считаем дома
        houses_count = 0
        for house_id in HOUSES.keys():
            if u_dict.get(f'house_{house_id}', 0) > 0:
                houses_count += 1
        
        # Считаем спец бизнесы
        try:
            special_biz = json.loads(u_dict.get('special_biz', '[]'))
            special_count = len(special_biz)
        except:
            special_count = 0
        
        last_seen = "никогда"
        if u_dict.get('last_activity'):
            last_seen = datetime.fromtimestamp(u_dict['last_activity']).strftime('%d.%m.%Y %H:%M')
        
        text = f"""
🔍 ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ

🆔 ID: {u_dict['id']}
👤 Имя: {u_dict['name']}
📱 Username: @{u_dict['username'] if u_dict['username'] else 'нет'}

💰 Баланс: {int(u_dict['balance']):,}$
🏢 Бизнесов: {biz_count}
🏎 Машин: {car_count}
🏡 Домов: {houses_count}
💎 Спец бизнесов: {special_count}

📊 Статистика:
• Работ: {u_dict.get('work_count', 0)}
• Кейсов: {u_dict.get('cases_opened', 0)}
• Рефералов: {u_dict.get('referrer_id', 0) != 0}

🕐 Последний вход: {last_seen}
        """
        
        bot.send_message(message.chat.id, text)
        
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['msg'])
def msg_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    parts = message.text.split(maxsplit=2)
    if len(parts) < 2:
        bot.reply_to(message, "⚠️ Используйте:\n/msg ТЕКСТ - рассылка всем\n/msg @username ТЕКСТ - личное сообщение")
        return
    
    if parts[1].startswith('@'):
        if len(parts) < 3:
            bot.reply_to(message, "⚠️ Используйте: /msg @username ТЕКСТ")
            return
        
        username = parts[1].replace('@', '')
        msg_text = parts[2]
        
        target_user = get_user_by_nick(username)
        if not target_user:
            bot.reply_to(message, f"❌ Пользователь @{username} не найден!")
            return
        
        try:
            bot.send_message(target_user['id'], f"📨 Сообщение от администрации:\n\n{msg_text}")
            bot.reply_to(message, f"✅ Сообщение отправлено @{username}")
            logger.info(f"Админ отправил личное сообщение @{username}")
        except Exception as e:
            bot.reply_to(message, f"❌ Ошибка при отправке: {e}")
    else:
        broadcast_text = ' '.join(parts[1:])
        bot.reply_to(message, f"📢 Подтвердите рассылку:\n\n{broadcast_text}\n\n❗️ Для подтверждения отправьте: ДА")
        bot.register_next_step_handler(message, confirm_broadcast, broadcast_text)

def confirm_broadcast(message, broadcast_text):
    uid = message.chat.id
    
    if message.text.upper() == "ДА":
        with get_db() as conn:
            users = conn.execute("SELECT id FROM users").fetchall()
        
        status_msg = bot.send_message(uid, f"🚀 Начинаю рассылку на {len(users)} пользователей...")
        
        count = 0
        err = 0
        for user in users:
            try:
                bot.send_message(user['id'], broadcast_text)
                count += 1
                time.sleep(0.05)
            except:
                err += 1
        
        bot.edit_message_text(f"✅ Рассылка завершена!\n📥 Доставлено: {count}\n❌ Ошибок: {err}", 
                            uid, status_msg.message_id)
        logger.info(f"Рассылка завершена: {count} доставлено, {err} ошибок")
    else:
        bot.send_message(uid, "❌ Рассылка отменена")

@bot.message_handler(commands=['promo'])
def create_promo(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 4:
            bot.reply_to(message, "⚠️ Ошибка! Нужно: /promo КОД СУММА КОЛ-ВО\nПример: /promo GIFT100 50000 10")
            return
            
        c_code = parts[1].upper()
        c_prize = int(parts[2])
        c_uses = int(parts[3])
        
        with get_db() as conn:
            conn.execute("INSERT INTO promos (code, prize, uses) VALUES (?, ?, ?)", (c_code, c_prize, c_uses))
            conn.commit()
        
        bot.reply_to(message, f"✅ Промокод '{c_code}' на {c_prize:,}$ ({c_uses} шт) создан!")
        logger.info(f"Админ создал промокод {c_code}")
        
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['event'])
def event_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    global current_event
    
    text = """
🎯 СОЗДАНИЕ ИВЕНТА

Выбери тип бизнеса:

1. 🏢 МОНОПОЛИЯ (+25% доход)
2. 👑 КОРОЛЬ КАЗИНО (+20% удачи)
3. 🛢 НЕФТЯНОЙ МАГНАТ (+50% к нефтевышке)
4. 🚗 АВТОИМПЕРИЯ (+15% шанс авто в кейсах)
5. 🏘 КОРОЛЬ НЕДВИЖИМОСТИ (+30% к дому)

⚠️ Важно: Прогресс заданий считается ТОЛЬКО после старта ивента!
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn1 = types.InlineKeyboardButton("🏢 Монополия", callback_data="event_monopoly")
    btn2 = types.InlineKeyboardButton("👑 Король казино", callback_data="event_casino_king")
    btn3 = types.InlineKeyboardButton("🛢 Нефть", callback_data="event_oil_tycoon")
    btn4 = types.InlineKeyboardButton("🚗 Авто", callback_data="event_auto_empire")
    btn5 = types.InlineKeyboardButton("🏘 Недвижимость", callback_data="event_real_estate")
    markup.add(btn1, btn2, btn3, btn4, btn5)
    
    bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(commands=['event_stop'])
def event_stop(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    global current_event
    
    if not current_event['active']:
        bot.reply_to(message, "❌ Нет активного ивента!")
        return
    
    current_event['active'] = False
    save_event_to_db()
    
    bot.reply_to(message, "✅ Ивент остановлен!")
    logger.info(f"Админ {uid} остановил ивент")

@bot.message_handler(commands=['backup'])
def backup_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        import shutil
        from datetime import datetime
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"backup_{timestamp}.db"
        
        shutil.copy2(DB_FILE, backup_name)
        
        # Оставляем только последние 10 бэкапов
        backups = sorted([f for f in os.listdir() if f.startswith("backup_") and f.endswith(".db")])
        for old_backup in backups[:-10]:
            os.remove(old_backup)
        
        bot.reply_to(message, f"✅ Бэкап создан: {backup_name}\n💾 Размер: {os.path.getsize(backup_name) / 1024:.1f} KB")
        logger.info(f"Создан бэкап: {backup_name}")
        
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['logs'])
def logs_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    try:
        if os.path.exists('bot.log'):
            with open('bot.log', 'r', encoding='utf-8') as f:
                lines = f.readlines()[-20:]
                logs_text = ''.join(lines)
                
                if len(logs_text) > 3500:
                    logs_text = logs_text[-3500:]
                
                bot.reply_to(message, f"📝 Последние логи:\n```\n{logs_text}\n```")
        else:
            bot.reply_to(message, "❌ Файл логов не найден!")
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(commands=['vaip'])
def vaip_command(message):
    forward_all_messages(message)
    uid = message.from_user.id
    
    if uid not in ADMIN_IDS:
        bot.reply_to(message, "❌ У вас нет прав администратора!")
        return
    
    bot.reply_to(message, 
                 "⚠️ ВНИМАНИЕ! Это действие сбросит ВСЮ статистику:\n"
                 "• Баланс → 1000$\n"
                 "• Все бизнесы, машины, дома → 0\n"
                 "• Ивент-бизнесы → удалятся\n"
                 "• ВСЕ ПРОМОКОДЫ → удалятся\n\n"
                 "❗️ Для подтверждения отправьте: СБРОСИТЬ ВСЁ")
    
    bot.register_next_step_handler(message, confirm_vaip)

def confirm_vaip(message):
    uid = message.chat.id
    
    if uid not in ADMIN_IDS:
        return
    
    if message.text.upper() == "СБРОСИТЬ ВСЁ":
        try:
            with get_db() as conn:
                now = int(time.time())
                
                # Получаем список всех колонок
                columns = conn.execute("PRAGMA table_info(users)").fetchall()
                column_names = [col['name'] for col in columns if col['name'] not in ['id', 'name', 'username']]
                
                # Формируем SQL запрос
                set_clause = []
                values = []
                
                for col in column_names:
                    if col == 'balance':
                        set_clause.append(f"{col} = 1000")
                    elif col == 'last_collect':
                        set_clause.append(f"{col} = ?")
                        values.append(now)
                    elif col == 'last_bonus':
                        set_clause.append(f"{col} = 0")
                    elif col == 'event_biz':
                        set_clause.append(f"{col} = NULL")
                    elif col == 'special_biz':
                        set_clause.append(f"{col} = '[]'")
                    elif col == 'casino_streak':
                        set_clause.append(f"{col} = 0")
                    elif col == 'last_activity':
                        set_clause.append(f"{col} = ?")
                        values.append(now)
                    elif col == 'referrer_id':
                        set_clause.append(f"{col} = 0")
                    elif col == 'work_count':
                        set_clause.append(f"{col} = 0")
                    elif col == 'cases_opened':
                        set_clause.append(f"{col} = 0")
                    elif col == 'avatar':
                        set_clause.append(f"{col} = NULL")
                    elif col == 'event_work_start':
                        set_clause.append(f"{col} = 0")
                    elif col == 'event_casino_start':
                        set_clause.append(f"{col} = 0")
                    elif col == 'event_cases_start':
                        set_clause.append(f"{col} = 0")
                    elif col == 'event_biz_start':
                        set_clause.append(f"{col} = '{{}}'")
                    elif col == 'event_cars_start':
                        set_clause.append(f"{col} = '{{}}'")
                    elif col.startswith('house_'):
                        set_clause.append(f"{col} = 0")
                    else:
                        set_clause.append(f"{col} = 0")
                
                sql = f"UPDATE users SET {', '.join(set_clause)} WHERE 1=1"
                
                conn.execute(sql, values)
                
                # Удаляем все промокоды
                conn.execute("DELETE FROM promos")
                conn.execute("DELETE FROM used_promos")
                
                # Удаляем ивент
                conn.execute("DELETE FROM current_event")
                
                conn.commit()
            
            bot.send_message(uid, "✅ ВАЙП ВЫПОЛНЕН!\n• Все данные сброшены\n• Промокоды удалены")
            logger.info(f"Вайп выполнен админом {uid}")
            
        except Exception as e:
            bot.send_message(uid, f"❌ Ошибка: {e}")
            logger.error(f"Ошибка вайпа: {e}")
    else:
        bot.send_message(uid, "❌ Вайп отменен")

# ========== ПРОФИЛЬ ==========
@bot.message_handler(func=lambda message: message.text == "📊 Профиль")
def show_profile(message):
    forward_all_messages(message)
    uid = message.chat.id
    
    bal = get_balance(uid, force_update=True)
    u = get_user(uid)
    
    if not u:
        bot.send_message(uid, "❌ Ошибка: пользователь не найден")
        return
    
    u_dict = dict(u)
    
    # Считаем доход
    income = 0
    for biz_id, biz_data in BIZ.items():
        biz_value = u_dict.get(biz_id, 0)
        if biz_value > 0:
            income += biz_value * biz_data['inc']
    
    # ===== МАШИНЫ (до 20) =====
    car_count = 0
    cars_list = []
    for car_id, car_data in CARS.items():
        count = u_dict.get(car_id, 0)
        if count > 0:
            car_count += count
            cars_list.append(f"  • {car_data['name']} ({count} шт)")
    
    if not cars_list:
        cars_info = "❌ Нет машин"
    else:
        if len(cars_list) <= 20:
            cars_info = "\n".join(cars_list)
        else:
            cars_info = "\n".join(cars_list[:20]) + f"\n  • и еще {len(cars_list) - 20} машин..."
    
    # ===== БИЗНЕСЫ (до 20) =====
    biz_count = 0
    biz_list = []
    for biz_id, biz_data in BIZ.items():
        count = u_dict.get(biz_id, 0)
        if count > 0:
            biz_count += count
            biz_list.append(f"  • {biz_data['name']} ({count} шт)")
    
    if not biz_list:
        biz_info = "❌ Нет бизнесов"
    else:
        if len(biz_list) <= 20:
            biz_info = "\n".join(biz_list)
        else:
            biz_info = "\n".join(biz_list[:20]) + f"\n  • и еще {len(biz_list) - 20} бизнесов..."
    
    # ===== ДОМА (все 10) =====
    houses_list = []
    for house_id, house_data in HOUSES.items():
        if u_dict.get(f'house_{house_id}', 0) > 0:
            houses_list.append(f"  • {house_data['name']}")
    
    house_info = "\n".join(houses_list) if houses_list else "❌ Нет домов"
    
    # ===== СПЕЦ БИЗНЕСЫ (до 20) =====
    special_biz_list = []
    try:
        special_biz = json.loads(u_dict.get('special_biz', '[]'))
        for biz_id in special_biz:
            if biz_id in EVENT_BIZ:
                special_biz_list.append(f"  • {EVENT_BIZ[biz_id]['name']}")
    except:
        pass
    
    if special_biz_list:
        if len(special_biz_list) <= 20:
            event_info = "\n".join(special_biz_list)
        else:
            event_info = "\n".join(special_biz_list[:20]) + f"\n  • и еще {len(special_biz_list) - 20} бизнесов..."
    else:
        event_info = "❌ Нет спец бизнесов"
    
    # ===== РАНГИ =====
    if bal < 10000:
        rank = "🌱 НОВИЧОК"
        photo = 'https://images.pexels.com/photos/351265/pexels-photo-351265.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "🔰 БИЗНЕСМЕН"
        need = 10000 - bal
        progress = (bal / 10000) * 100
    elif bal < 100000:
        rank = "🔰 БИЗНЕСМЕН"
        photo = 'https://images.pexels.com/photos/3760069/pexels-photo-3760069.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "💎 МИЛЛИОНЕР"
        need = 100000 - bal
        progress = (bal / 100000) * 100
    elif bal < 1000000:
        rank = "💎 МИЛЛИОНЕР"
        photo = 'https://images.pexels.com/photos/259280/pexels-photo-259280.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "👑 ОЛИГАРХ"
        need = 1000000 - bal
        progress = (bal / 1000000) * 100
    elif bal < 10000000:
        rank = "👑 ОЛИГАРХ"
        photo = 'https://images.pexels.com/photos/264636/pexels-photo-264636.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "🚀 МАГНАТ"
        need = 10000000 - bal
        progress = (bal / 10000000) * 100
    elif bal < 100000000:
        rank = "🚀 МАГНАТ"
        photo = 'https://images.pexels.com/photos/164527/pexels-photo-164527.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "🌌 ЛЕГЕНДА"
        need = 100000000 - bal
        progress = (bal / 100000000) * 100
    else:
        rank = "🌌 ЛЕГЕНДА"
        photo = 'https://images.pexels.com/photos/3769138/pexels-photo-3769138.jpeg?auto=compress&cs=tinysrgb&w=600'
        next_rank = "∞ БОГ"
        need = 0
        progress = 100
    
    # Прогресс-бар
    if u_dict.get('avatar'):
        photo = u_dict['avatar']
    
    bar_length = 11
    filled = int(progress / 100 * bar_length)
    bar = "🟩" * filled + "⬜️" * (bar_length - filled)
    
    # ===== ТЕКСТ ПРОФИЛЯ =====
    profile_text = f"""
╔══════════════════════╗
┃     👑 ПРОФИЛЬ ИГРОКА     ┃
╚══════════════════════╝

┌─ 👤 ЛИЧНЫЕ ДАННЫЕ
├ 🏷 Имя: {u_dict.get('name', 'Неизвестно')}
├ 🆔 ID: {uid}
├ ⭐️ Ранг: {rank}
├ 📱 Юзернейм: @{u_dict.get('username', 'нет') if u_dict.get('username') else 'нет'}
└ 💼 Работ: {u_dict.get('work_count', 0)} | Кейсов: {u_dict.get('cases_opened', 0)}

┌─ 💰 ФИНАНСЫ
├ 💵 Баланс: {int(bal):,} $
├ 📈 Доход/час: {int(income):,} $
├ 💳 В секунду: {int(income/3600):,} $
└ 🏦 В банке: {int(u_dict.get('balance', 0)):,} $

┌─ 🏠 ДОМА [{len(houses_list)}]
{house_info}

┌─ 💎 СПЕЦ БИЗНЕСЫ [{len(special_biz_list)}]
{event_info}

┌─ 🏢 БИЗНЕСЫ [{biz_count}]
{biz_info}

┌─ 🏎 МАШИНЫ [{car_count}]
{cars_info}

┌─ 📊 ПРОГРЕСС
├ 🎯 До {next_rank}: {int(need):,}$
└ {bar} {progress:.1f}%
    """
    
    # Кнопки для профиля
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("👀 Чужой профиль", callback_data="view_other_profile"),
        types.InlineKeyboardButton("🖼 Установить аватарку", callback_data="set_avatar")
    )
    
    bot.send_photo(
        uid,
        photo,
        caption=profile_text,
        reply_markup=markup
    )

# ========== УСТАНОВКА АВАТАРКИ ==========
@bot.callback_query_handler(func=lambda call: call.data == "set_avatar")
def set_avatar_callback(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    
    msg = bot.send_message(uid, "📸 Отправьте мне фото, которое хотите установить как аватарку в профиле:")
    bot.register_next_step_handler(msg, save_avatar)

def save_avatar(message):
    uid = message.chat.id
    
    if not message.photo:
        bot.send_message(uid, "❌ Это не фото! Отправьте изображение.")
        return
    
    file_id = message.photo[-1].file_id
    
    try:
        with get_db() as conn:
            conn.execute("UPDATE users SET avatar = ? WHERE id = ?", (file_id, uid))
            conn.commit()
        
        bot.send_message(uid, "✅ Аватарка успешно установлена!")
        log_debug('avatar', uid, f"Установил новую аватарку")
    except Exception as e:
        bot.send_message(uid, f"❌ Ошибка: {e}")

# ========== ПРОСМОТР ЧУЖОГО ПРОФИЛЯ ==========
@bot.callback_query_handler(func=lambda call: call.data == "view_other_profile")
def ask_for_profile(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    
    msg = bot.send_message(uid, "📝 Введите ID или @username игрока:")
    bot.register_next_step_handler(msg, show_other_profile)

def show_other_profile(message):
    uid = message.chat.id
    target_input = message.text.strip()
    
    if target_input.isdigit():
        target_id = int(target_input)
        target_user = get_user(target_id)
    else:
        target_input = target_input.replace("@", "")
        target_user = get_user_by_nick(target_input)
    
    if not target_user:
        bot.send_message(uid, "❌ Такого игрока не существует!")
        return
    
    collect_profit(target_user['id'])
    target_user = get_user(target_user['id'])
    t_dict = dict(target_user)
    
    # Собираем данные
    biz_count = 0
    income = 0
    
    for biz_id, biz_data in BIZ.items():
        biz_value = t_dict.get(biz_id, 0)
        if biz_value > 0:
            biz_count += biz_value
            income += biz_value * biz_data['inc']
    
    car_count = 0
    cars_list = []
    for car_id, car_data in CARS.items():
        count = t_dict.get(car_id, 0)
        if count > 0:
            car_count += count
            cars_list.append(f"  • {car_data['name']} ({count} шт)")
    
    if cars_list:
        if len(cars_list) <= 20:
            cars_info = "\n".join(cars_list)
        else:
            cars_info = "\n".join(cars_list[:20]) + f"\n  • и еще {len(cars_list) - 20} машин..."
    else:
        cars_info = "❌ Нет машин"
    
    # Информация о домах
    houses_list = []
    for house_id, house_data in HOUSES.items():
        if t_dict.get(f'house_{house_id}', 0) > 0:
            houses_list.append(f"  • {house_data['name']}")
    
    house_info = "\n".join(houses_list) if houses_list else "❌ Нет домов"
    
    # Информация о спец бизнесах
    special_biz_list = []
    try:
        special_biz = json.loads(t_dict.get('special_biz', '[]'))
        for biz_id in special_biz:
            if biz_id in EVENT_BIZ:
                special_biz_list.append(f"  • {EVENT_BIZ[biz_id]['name']}")
    except:
        pass
    
    if special_biz_list:
        if len(special_biz_list) <= 20:
            event_info = "\n".join(special_biz_list)
        else:
            event_info = "\n".join(special_biz_list[:20]) + f"\n  • и еще {len(special_biz_list) - 20} бизнесов..."
    else:
        event_info = "❌ Нет спец бизнесов"
    
    bal = t_dict['balance']
    
    # Определяем ранг и фото
    if bal < 10000:
        rank = "🌱 НОВИЧОК"
        photo = 'https://images.pexels.com/photos/351265/pexels-photo-351265.jpeg?auto=compress&cs=tinysrgb&w=600'
    elif bal < 100000:
        rank = "🔰 БИЗНЕСМЕН"
        photo = 'https://images.pexels.com/photos/3760069/pexels-photo-3760069.jpeg?auto=compress&cs=tinysrgb&w=600'
    elif bal < 1000000:
        rank = "💎 МИЛЛИОНЕР"
        photo = 'https://images.pexels.com/photos/259280/pexels-photo-259280.jpeg?auto=compress&cs=tinysrgb&w=600'
    elif bal < 10000000:
        rank = "👑 ОЛИГАРХ"
        photo = 'https://images.pexels.com/photos/264636/pexels-photo-264636.jpeg?auto=compress&cs=tinysrgb&w=600'
    elif bal < 100000000:
        rank = "🚀 МАГНАТ"
        photo = 'https://images.pexels.com/photos/164527/pexels-photo-164527.jpeg?auto=compress&cs=tinysrgb&w=600'
    else:
        rank = "🌌 ЛЕГЕНДА"
        photo = 'https://images.pexels.com/photos/3769138/pexels-photo-3769138.jpeg?auto=compress&cs=tinysrgb&w=600'
    
    # Если у пользователя есть своя аватарка, используем её
    if t_dict.get('avatar'):
        photo = t_dict['avatar']
    
    profile_text = f"""
╔══════════════════════╗
┃  👑 ПРОФИЛЬ ИГРОКА @{t_dict.get('username', 'нет') if t_dict.get('username') else 'нет'} ┃
╚══════════════════════╝

┌─ 👤 ЛИЧНЫЕ ДАННЫЕ
├ 🏷 Имя: {t_dict.get('name', 'Неизвестно')}
├ 🆔 ID: {t_dict['id']}
├ ⭐️ Ранг: {rank}
├ 📱 Юзернейм: @{t_dict.get('username', 'нет') if t_dict.get('username') else 'нет'}
└ 💼 Работ: {t_dict.get('work_count', 0)} | Кейсов: {t_dict.get('cases_opened', 0)}

┌─ 💰 ФИНАНСЫ
├ 💵 Баланс: {int(bal):,} $
├ 📈 Доход/час: {int(income):,} $
└ 🏦 В банке: {int(t_dict.get('balance', 0)):,} $

┌─ 🏠 ДОМА [{len(houses_list)}]
{house_info}

┌─ 💎 СПЕЦ БИЗНЕСЫ [{len(special_biz_list)}]
{event_info}

┌─ 🏢 БИЗНЕСЫ [{biz_count}]
{biz_info if 'biz_info' in locals() else '  • Нет бизнесов'}

┌─ 🏎 МАШИНЫ [{car_count}]
{cars_info}
    """
    
    bot.send_photo(uid, photo, caption=profile_text)

# ========== ИМУЩЕСТВО ==========
@bot.message_handler(func=lambda message: message.text == "🏠 Имущество")
def property_menu(message):
    forward_all_messages(message)
    bot.send_message(
        message.chat.id,
        "🏠 МЕНЮ ИМУЩЕСТВА\n\nВыбери категорию:",
        reply_markup=property_kb()
    )

@bot.message_handler(func=lambda message: message.text == "🔙 Назад")
def back_to_main(message):
    forward_all_messages(message)
    bot.send_message(
        message.chat.id,
        "Главное меню:",
        reply_markup=main_kb()
    )

@bot.message_handler(func=lambda message: message.text == "🔙 Главное меню")
def back_to_main_from_cases(message):
    forward_all_messages(message)
    bot.send_message(
        message.chat.id,
        "Главное меню:",
        reply_markup=main_kb()
    )

# ========== БИЗНЕСЫ С ПАГИНАЦИЕЙ И КНОПКОЙ КУПИТЬ МАКС ==========
@bot.message_handler(func=lambda message: message.text == "🏢 Бизнесы")
def biz_start(message):
    forward_all_messages(message)
    uid = message.chat.id
    text = "🏢 МАГАЗИН БИЗНЕСОВ\n\nВыберите бизнес для покупки:"
    bot.send_message(uid, text, reply_markup=get_biz_keyboard(1))

@bot.callback_query_handler(func=lambda call: call.data.startswith('biz_'))
def handle_biz_callback(call):
    uid = call.from_user.id
    data = call.data.split('_')
    
    if data[1] == 'page':
        if data[2] == 'info':
            bot.answer_callback_query(call.id, "📄 Используйте стрелки для навигации")
            return
        
        page = int(data[2])
        try:
            # Получаем текущий текст сообщения
            current_text = call.message.text if call.message.text else ""
            new_text = "🏢 МАГАЗИН БИЗНЕСОВ\n\nВыберите бизнес для покупки:"
            
            # Если текст не изменился - не редактируем
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_biz_keyboard(page)
                )
            else:
                # Просто обновляем клавиатуру
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_biz_keyboard(page)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")
    
    elif data[1] == 'select':
        biz_id = '_'.join(data[2:])
        if biz_id in BIZ:
            show_biz_details(uid, call.message, biz_id)
            bot.answer_callback_query(call.id)
    
    elif data[1] == 'buy':
        biz_id = '_'.join(data[2:])
        buy_business(uid, call.message, biz_id, call)
    
    elif data[1] == 'buymax':
        biz_id = '_'.join(data[2:])
        buy_max_business(uid, call.message, biz_id, call)
    
    elif data[1] == 'sell':
        biz_id = '_'.join(data[2:])
        sell_business(uid, call.message, biz_id, call)
    
    elif data[1] == 'back':
        try:
            current_text = call.message.text if call.message.text else ""
            new_text = "🏢 МАГАЗИН БИЗНЕСОВ\n\nВыберите бизнес для покупки:"
            
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_biz_keyboard(1)
                )
            else:
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_biz_keyboard(1)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")

def show_biz_details(uid, message, biz_id):
    biz = BIZ[biz_id]
    u = get_user(uid)
    u_dict = dict(u) if u else {}
    
    # Рассчитываем максимальное количество, которое можно купить
    max_can_buy = int(u_dict['balance'] // biz['cost']) if u_dict['balance'] >= biz['cost'] else 0
    
    text = f"""
🏢 {biz['name']}

💰 Цена: {biz['cost']:,}$
📈 Доход: {biz['inc']:,}$/ч
💸 Продажа: {int(biz['cost']*0.7):,}$

📊 У вас: {u_dict.get(biz_id, 0)} шт
💰 Баланс: {int(u_dict['balance']):,}$

🛒 Можно купить макс: {max_can_buy} шт
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    # Кнопки
    buttons = []
    buttons.append(types.InlineKeyboardButton("💳 Купить (1 шт)", callback_data=f"biz_buy_{biz_id}"))
    
    if max_can_buy > 0:
        buttons.append(types.InlineKeyboardButton(f"💰 Купить макс ({max_can_buy} шт)", callback_data=f"biz_buymax_{biz_id}"))
    
    buttons.append(types.InlineKeyboardButton("💰 Продать (1 шт)", callback_data=f"biz_sell_{biz_id}"))
    
    markup.add(*buttons)
    markup.add(types.InlineKeyboardButton("◀️ Назад к списку", callback_data="biz_back"))
    
    try:
        bot.edit_message_text(text, uid, message.message_id, reply_markup=markup)
    except Exception as e:
        bot.send_message(uid, text, reply_markup=markup)

def buy_business(uid, message, biz_id, call=None):
    if biz_id not in BIZ:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    biz = BIZ[biz_id]
    
    if u_dict['balance'] >= biz['cost']:
        try:
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance - ?, {biz_id} = {biz_id} + 1 WHERE id = ?", 
                           (biz['cost'], uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"✅ {biz['name']} куплен!", show_alert=True)
            
            log_debug('buy', uid, f"Купил бизнес {biz['name']} за {biz['cost']:,}$")
            check_event_completion(uid)
            show_biz_details(uid, message, biz_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств!", show_alert=True)

def buy_max_business(uid, message, biz_id, call=None):
    if biz_id not in BIZ:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    biz = BIZ[biz_id]
    
    # Рассчитываем максимальное количество, которое можно купить
    max_can_buy = int(u_dict['balance'] // biz['cost'])
    
    if max_can_buy > 0:
        total_cost = max_can_buy * biz['cost']
        try:
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance - ?, {biz_id} = {biz_id} + ? WHERE id = ?", 
                           (total_cost, max_can_buy, uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"✅ Куплено {max_can_buy} шт {biz['name']} за {total_cost:,}$!", show_alert=True)
            
            log_debug('buy_max', uid, f"Купил {max_can_buy} шт {biz['name']} за {total_cost:,}$")
            check_event_completion(uid)
            show_biz_details(uid, message, biz_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств даже на 1 шт!", show_alert=True)

def sell_business(uid, message, biz_id, call=None):
    if biz_id not in BIZ:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    biz = BIZ[biz_id]
    
    if u_dict.get(biz_id, 0) > 0:
        try:
            sell_price = int(biz['cost'] * 0.7)
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance + ?, {biz_id} = {biz_id} - 1 WHERE id = ?", 
                           (sell_price, uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"💰 {biz['name']} продан за {sell_price:,}$!", show_alert=True)
            
            log_debug('sell', uid, f"Продал бизнес {biz['name']} за {sell_price:,}$")
            show_biz_details(uid, message, biz_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ У вас нет такого бизнеса!", show_alert=True)

# ========== АВТОСАЛОН С ПАГИНАЦИЕЙ ==========
@bot.message_handler(func=lambda message: message.text == "🏎 Автосалон")
def car_start(message):
    forward_all_messages(message)
    uid = message.chat.id
    text = "🏎 АВТОСАЛОН\n\nВыберите машину для покупки:"
    bot.send_message(uid, text, reply_markup=get_car_keyboard(1))

@bot.callback_query_handler(func=lambda call: call.data.startswith('car_'))
def handle_car_callback(call):
    uid = call.from_user.id
    data = call.data.split('_')
    
    if data[1] == 'page':
        if data[2] == 'info':
            bot.answer_callback_query(call.id, "📄 Используйте стрелки для навигации")
            return
        
        page = int(data[2])
        try:
            current_text = call.message.text if call.message.text else ""
            new_text = "🏎 АВТОСАЛОН\n\nВыберите машину для покупки:"
            
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_car_keyboard(page)
                )
            else:
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_car_keyboard(page)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")
    
    elif data[1] == 'select':
        car_id = '_'.join(data[2:])
        if car_id in CARS:
            show_car_details(uid, call.message, car_id)
            bot.answer_callback_query(call.id)
    
    elif data[1] == 'buy':
        car_id = '_'.join(data[2:])
        buy_car(uid, call.message, car_id, call)
    
    elif data[1] == 'sell':
        car_id = '_'.join(data[2:])
        sell_car(uid, call.message, car_id, call)
    
    elif data[1] == 'back':
        try:
            current_text = call.message.text if call.message.text else ""
            new_text = "🏎 АВТОСАЛОН\n\nВыберите машину для покупки:"
            
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_car_keyboard(1)
                )
            else:
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_car_keyboard(1)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")

def show_car_details(uid, message, car_id):
    car = CARS[car_id]
    u = get_user(uid)
    u_dict = dict(u) if u else {}
    
    text = f"""
🏎 {car['name']}

💰 Цена: {car['cost']:,}$
💸 Продажа: {int(car['cost']*0.7):,}$

📊 У вас: {u_dict.get(car_id, 0)} шт
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("💳 Купить", callback_data=f"car_buy_{car_id}"),
        types.InlineKeyboardButton("💰 Продать", callback_data=f"car_sell_{car_id}")
    )
    markup.add(types.InlineKeyboardButton("◀️ Назад к списку", callback_data="car_back"))
    
    try:
        bot.edit_message_text(text, uid, message.message_id, reply_markup=markup)
    except Exception as e:
        bot.send_message(uid, text, reply_markup=markup)

def buy_car(uid, message, car_id, call=None):
    if car_id not in CARS:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    car = CARS[car_id]
    
    if u_dict['balance'] >= car['cost']:
        try:
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance - ?, {car_id} = {car_id} + 1 WHERE id = ?", 
                           (car['cost'], uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"✅ {car['name']} куплена!", show_alert=True)
            
            log_debug('buy', uid, f"Купил машину {car['name']} за {car['cost']:,}$")
            check_event_completion(uid)
            show_car_details(uid, message, car_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств!", show_alert=True)

def sell_car(uid, message, car_id, call=None):
    if car_id not in CARS:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    car = CARS[car_id]
    
    if u_dict.get(car_id, 0) > 0:
        try:
            sell_price = int(car['cost'] * 0.7)
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance + ?, {car_id} = {car_id} - 1 WHERE id = ?", 
                           (sell_price, uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"💰 {car['name']} продана за {sell_price:,}$!", show_alert=True)
            
            log_debug('sell', uid, f"Продал машину {car['name']} за {sell_price:,}$")
            show_car_details(uid, message, car_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ У вас нет такой машины!", show_alert=True)

# ========== ДОМА С ПАГИНАЦИЕЙ ==========
@bot.message_handler(func=lambda message: message.text == "🏡 Дома")
def houses_start(message):
    forward_all_messages(message)
    uid = message.chat.id
    text = "🏡 АГЕНТСТВО НЕДВИЖИМОСТИ\n\nВыберите дом для покупки:\n✅ Можно купить все дома (бонусы суммируются)"
    bot.send_message(uid, text, reply_markup=get_house_keyboard(1))

@bot.callback_query_handler(func=lambda call: call.data.startswith('house_'))
def handle_house_callback(call):
    uid = call.from_user.id
    data = call.data.split('_')
    
    if data[1] == 'page':
        if data[2] == 'info':
            bot.answer_callback_query(call.id, "📄 Используйте стрелки для навигации")
            return
        
        page = int(data[2])
        try:
            current_text = call.message.text if call.message.text else ""
            new_text = "🏡 АГЕНТСТВО НЕДВИЖИМОСТИ\n\nВыберите дом для покупки:\n✅ Можно купить все дома (бонусы суммируются)"
            
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_house_keyboard(page)
                )
            else:
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_house_keyboard(page)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")
    
    elif data[1] == 'select':
        house_id = '_'.join(data[2:])
        if house_id in HOUSES:
            show_house_details(uid, call.message, house_id)
            bot.answer_callback_query(call.id)
    
    elif data[1] == 'buy':
        house_id = '_'.join(data[2:])
        buy_house(uid, call.message, house_id, call)
    
    elif data[1] == 'back':
        try:
            current_text = call.message.text if call.message.text else ""
            new_text = "🏡 АГЕНТСТВО НЕДВИЖИМОСТИ\n\nВыберите дом для покупки:\n✅ Можно купить все дома (бонусы суммируются)"
            
            if current_text != new_text:
                bot.edit_message_text(
                    new_text,
                    uid,
                    call.message.message_id,
                    reply_markup=get_house_keyboard(1)
                )
            else:
                bot.edit_message_reply_markup(
                    uid,
                    call.message.message_id,
                    reply_markup=get_house_keyboard(1)
                )
            bot.answer_callback_query(call.id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Ошибка: {e}")
    
    elif data[1] == 'already':
        bot.answer_callback_query(call.id, "✅ Этот дом уже у вас есть!")

def show_house_details(uid, message, house_id):
    house = HOUSES[house_id]
    u = get_user(uid)
    u_dict = dict(u) if u else {}
    
    # Проверяем, куплен ли этот конкретный дом
    has_this_house = u_dict.get(f'house_{house_id}', 0) > 0
    
    text = f"""
🏡 {house['name']}

💰 Цена: {house['cost']:,}$
✨ Эффект: {house['bonus']}

📊 Статус: {'✅ Куплен' if has_this_house else '❌ Не куплен'}
    """
    
    markup = types.InlineKeyboardMarkup()
    
    if has_this_house:
        markup.add(types.InlineKeyboardButton("✅ Уже куплен", callback_data="house_already"))
    else:
        markup.add(types.InlineKeyboardButton("💳 Купить", callback_data=f"house_buy_{house_id}"))
    
    markup.add(types.InlineKeyboardButton("◀️ Назад к списку", callback_data="house_back"))
    
    try:
        bot.edit_message_text(text, uid, message.message_id, reply_markup=markup)
    except Exception as e:
        bot.send_message(uid, text, reply_markup=markup)

def buy_house(uid, message, house_id, call=None):
    if house_id not in HOUSES:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u = get_user(uid)
    if not u:
        if call:
            bot.answer_callback_query(call.id, "❌ Ошибка!")
        return
    
    u_dict = dict(u)
    house = HOUSES[house_id]
    
    # Проверяем, не куплен ли уже этот конкретный дом
    if u_dict.get(f'house_{house_id}', 0) > 0:
        if call:
            bot.answer_callback_query(call.id, f"❌ У вас уже есть {house['name']}!", show_alert=True)
        return
    
    if u_dict['balance'] >= house['cost']:
        try:
            with get_db() as conn:
                conn.execute(f"UPDATE users SET balance = balance - ?, house_{house_id} = 1 WHERE id = ?", 
                           (house['cost'], uid))
                conn.commit()
            
            if call:
                bot.answer_callback_query(call.id, f"✅ {house['name']} куплен! Эффект: {house['bonus']}", show_alert=True)
            
            log_debug('buy', uid, f"Купил дом {house['name']} за {house['cost']:,}$")
            show_house_details(uid, message, house_id)
            
        except Exception as e:
            if call:
                bot.answer_callback_query(call.id, f"❌ Ошибка: {e}", show_alert=True)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств!", show_alert=True)

# ========== КЕЙСЫ ==========
@bot.message_handler(func=lambda message: message.text == "📦 Кейсы")
def cases_menu(message):
    forward_all_messages(message)
    bot.send_message(
        message.chat.id,
        "📦 МЕНЮ КЕЙСОВ\n\nВыбери тип кейса:",
        reply_markup=cases_kb()
    )

@bot.message_handler(func=lambda message: message.text == "🚗 Автомобильный кейс")
def car_case(message):
    forward_all_messages(message)
    cars_list = ""
    for car_id, car in list(CARS.items())[:5]:
        cars_list += f"├─ {car['name']}\n"
    cars_list += "└─ и еще 20 моделей..."
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🚗 Открыть кейс (2,000,000$)", callback_data="case_car"))
    
    text = f"""
╔═══════════════╗
┃  🚗 АВТОКЕЙС  ┃
╚═══════════════╝

🎁 Внутри может быть любая из 25 машин:
{cars_list}

💰 Цена: 2,000,000$
🎲 Шанс: равный для всех машин
    """
    
    bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "🏡 Кейс недвижимости")
def house_case(message):
    forward_all_messages(message)
    houses_list = ""
    for house_id, house in HOUSES.items():
        houses_list += f"├─ {house['name']} ({house['bonus']})\n"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🏡 Открыть кейс (4,000,000$)", callback_data="case_house"))
    
    text = f"""
╔══════════════════╗
┃  🏡 КЕЙС НЕДВИЖИМОСТИ  ┃
╚══════════════════╝

🎁 Внутри может быть:
{houses_list}└─ Только новые дома (повторов нет!)

💰 Цена: 4,000,000$
🎲 Шанс: выпадет только тот дом, которого у вас нет
    """
    
    bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "💎 Имущественный кейс")
def property_case(message):
    forward_all_messages(message)
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("💎 Открыть кейс (8,000,000$)", callback_data="case_property"))
    
    text = f"""
╔══════════════════╗
┃  💎 ИМУЩЕСТВЕННЫЙ КЕЙС  ┃
╚══════════════════╝

🎁 Внутри может быть:
├─ 🏢 Любой из 30 бизнесов
├─ 🚗 Любая из 25 машин
└─ 🏡 Любой из 10 домов (новый!)

💰 Цена: 8,000,000$
🎲 Шанс: 33% на бизнес, 33% на авто, 34% на дом
    """
    
    bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('case_'))
def handle_cases(call):
    uid = call.from_user.id
    case_type = call.data.replace('case_', '')
    
    collect_profit(uid)
    u = get_user(uid)
    if not u:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    
    u_dict = dict(u)
    
    # Получаем бонусы
    bonuses = get_user_bonuses(uid)
    car_bonus = 1.0
    
    # Проверяем бонус от автоимперии
    try:
        special_biz = json.loads(u_dict.get('special_biz', '[]'))
        if 'auto_empire' in special_biz:
            car_bonus = 1.15  # +15% шанс на авто в кейсах
    except:
        pass
    
    if case_type == 'car':
        price = 2000000
        if u_dict['balance'] >= price:
            with get_db() as conn:
                conn.execute("UPDATE users SET balance=balance-?, cases_opened = cases_opened + 1 WHERE id=?", (price, uid))
                conn.commit()
            
            # Анимация
            msg = bot.send_message(uid, "🚗 Крутим кейс...\n[⬜️⬜️⬜️⬜️⬜️⬜️⬜️]")
            for i in range(5):
                time.sleep(0.2)
                filled = "🟩" * (i+1) * 2
                empty = "⬜️" * (7 - (i+1)*2)
                try:
                    bot.edit_message_text(f"🚗 Крутим кейс...\n[{filled}{empty}]", uid, msg.message_id)
                except:
                    pass
            
            win_k = random.choice(list(CARS.keys()))
            win_car = CARS[win_k]
            
            with get_db() as conn:
                conn.execute(f"UPDATE users SET {win_k}={win_k}+1 WHERE id=?", (uid,))
                conn.commit()
            
            try:
                bot.edit_message_text(f"🎁 ТВОЙ ПРИЗ:\n{win_car['name']}!", uid, msg.message_id)
            except:
                bot.send_message(uid, f"🎁 ТВОЙ ПРИЗ:\n{win_car['name']}!")
            
            log_debug('case', uid, f"Открыл автокейс, получил {win_car['name']}")
            check_event_completion(uid)
        else:
            bot.answer_callback_query(call.id, "❌ Мало денег!", show_alert=True)
    
    elif case_type == 'house':
        price = 4000000
        if u_dict['balance'] >= price:
            # Проверяем, какие дома уже есть
            available_houses = []
            for hid, house in HOUSES.items():
                if u_dict.get(f'house_{hid}', 0) == 0:
                    available_houses.append(hid)
            
            if not available_houses:
                bot.answer_callback_query(call.id, "❌ У вас уже есть все дома!", show_alert=True)
                return
            
            with get_db() as conn:
                conn.execute("UPDATE users SET balance=balance-?, cases_opened = cases_opened + 1 WHERE id=?", (price, uid))
                conn.commit()
            
            # Анимация
            msg = bot.send_message(uid, "🏡 Крутим кейс...\n[⬜️⬜️⬜️⬜️⬜️⬜️⬜️]")
            for i in range(5):
                time.sleep(0.2)
                filled = "🟩" * (i+1) * 2
                empty = "⬜️" * (7 - (i+1)*2)
                try:
                    bot.edit_message_text(f"🏡 Крутим кейс...\n[{filled}{empty}]", uid, msg.message_id)
                except:
                    pass
            
            win_k = random.choice(available_houses)
            win_house = HOUSES[win_k]
            
            with get_db() as conn:
                conn.execute(f"UPDATE users SET house_{win_k} = 1 WHERE id=?", (uid,))
                conn.commit()
            
            try:
                bot.edit_message_text(f"🎁 ТВОЙ ПРИЗ:\n{win_house['name']}!\n✨ Эффект: {win_house['bonus']}", uid, msg.message_id)
            except:
                bot.send_message(uid, f"🎁 ТВОЙ ПРИЗ:\n{win_house['name']}!\n✨ Эффект: {win_house['bonus']}")
            
            log_debug('case', uid, f"Открыл кейс недвижимости, получил {win_house['name']}")
            check_event_completion(uid)
        else:
            bot.answer_callback_query(call.id, "❌ Мало денег!", show_alert=True)
    
    elif case_type == 'property':
        price = 8000000
        if u_dict['balance'] >= price:
            with get_db() as conn:
                conn.execute("UPDATE users SET balance=balance-?, cases_opened = cases_opened + 1 WHERE id=?", (price, uid))
                conn.commit()
            
            # Анимация
            msg = bot.send_message(uid, "💎 Крутим кейс...\n[⬜️⬜️⬜️⬜️⬜️⬜️⬜️]")
            for i in range(5):
                time.sleep(0.2)
                filled = "🟩" * (i+1) * 2
                empty = "⬜️" * (7 - (i+1)*2)
                try:
                    bot.edit_message_text(f"💎 Крутим кейс...\n[{filled}{empty}]", uid, msg.message_id)
                except:
                    pass
            
            # Учитываем бонус от автоимперии
            weights = [33, 33 * car_bonus, 34]
            prize_type = random.choices(['biz', 'car', 'house'], weights=weights)[0]
            
            if prize_type == 'biz':
                biz_k = random.choice(list(BIZ.keys()))
                biz = BIZ[biz_k]
                
                with get_db() as conn:
                    conn.execute(f"UPDATE users SET {biz_k}={biz_k}+1 WHERE id=?", (uid,))
                    conn.commit()
                
                try:
                    bot.edit_message_text(f"🎁 ТВОЙ ПРИЗ:\nБизнес: {biz['name']}!", uid, msg.message_id)
                except:
                    bot.send_message(uid, f"🎁 ТВОЙ ПРИЗ:\nБизнес: {biz['name']}!")
                
                log_debug('case', uid, f"Открыл имущественный кейс, получил бизнес {biz['name']}")
            
            elif prize_type == 'car':
                car_k = random.choice(list(CARS.keys()))
                car = CARS[car_k]
                
                with get_db() as conn:
                    conn.execute(f"UPDATE users SET {car_k}={car_k}+1 WHERE id=?", (uid,))
                    conn.commit()
                
                try:
                    bot.edit_message_text(f"🎁 ТВОЙ ПРИЗ:\n{car['name']}!", uid, msg.message_id)
                except:
                    bot.send_message(uid, f"🎁 ТВОЙ ПРИЗ:\n{car['name']}!")
                
                log_debug('case', uid, f"Открыл имущественный кейс, получил машину {car['name']}")
                check_event_completion(uid)
            
            else:  # house
                available_houses = []
                for hid, house in HOUSES.items():
                    if u_dict.get(f'house_{hid}', 0) == 0:
                        available_houses.append(hid)
                
                if available_houses:
                    win_k = random.choice(available_houses)
                    win_house = HOUSES[win_k]
                    
                    with get_db() as conn:
                        conn.execute(f"UPDATE users SET house_{win_k} = 1 WHERE id=?", (uid,))
                        conn.commit()
                    
                    try:
                        bot.edit_message_text(f"🎁 ТВОЙ ПРИЗ:\n{win_house['name']}!\n✨ Эффект: {win_house['bonus']}", uid, msg.message_id)
                    except:
                        bot.send_message(uid, f"🎁 ТВОЙ ПРИЗ:\n{win_house['name']}!\n✨ Эффект: {win_house['bonus']}")
                    
                    log_debug('case', uid, f"Открыл имущественный кейс, получил дом {win_house['name']}")
                else:
                    with get_db() as conn:
                        conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (price, uid))
                        conn.commit()
                    
                    try:
                        bot.edit_message_text(f"🎁 У вас уже есть все дома!\n💵 Возврат {price:,}$", uid, msg.message_id)
                    except:
                        bot.send_message(uid, f"🎁 У вас уже есть все дома!\n💵 Возврат {price:,}$")
            
            check_event_completion(uid)
        else:
            bot.answer_callback_query(call.id, "❌ Мало денег!", show_alert=True)

# ========== КАЗИНО ==========
@bot.message_handler(func=lambda message: message.text == "🎰 Казино")
def casino_menu(message):
    forward_all_messages(message)
    bot.send_message(
        message.chat.id,
        "🎰 КАЗИНО\n\nВыбери слот или введи свою ставку:",
        reply_markup=casino_kb()
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('casino_'))
def casino_callback(call):
    uid = call.from_user.id
    action = call.data.replace('casino_', '')
    
    if action == 'custom':
        msg = bot.send_message(uid, "💰 Введите сумму ставки:")
        bot.register_next_step_handler(msg, process_custom_bet)
        bot.answer_callback_query(call.id)
        return
    
    slot_map = {
        'classic': 'classic',
        'vip': 'vip',
        'mega': 'mega',
        'giga': 'giga',
        'legendary': 'legendary',
        'cosmic': 'cosmic'
    }
    
    if action in slot_map:
        slot_id = slot_map[action]
        play_casino(uid, slot_id, call)

def process_custom_bet(message):
    uid = message.chat.id
    try:
        bet = int(message.text)
        if bet < 1000 or bet > 999999999999999:
            bot.send_message(uid, "❌ Ставка должна быть от 1000 до 10,000,000$")
            return
        
        slot = {
            'name': '🎲 Своя ставка',
            'bet': bet,
            'mult': 1.5,
            'desc': 'x1.5 к выигрышу',
            'emoji': '🎲'
        }
        
        play_casino_custom(uid, slot)
    except ValueError:
        bot.send_message(uid, "❌ Введите число!")

def play_casino(uid, slot_id, call=None):
    collect_profit(uid)
    u = get_user(uid)
    slot = SLOTS[slot_id]
    
    bonuses = get_user_bonuses(uid)
    luck_bonus = bonuses['casino_luck'] / 100
    
    if u['balance'] >= slot['bet']:
        win_chance = 0.4 + luck_bonus
        win = random.random() < win_chance
        
        if win:
            win_amount = int(slot['bet'] * slot['mult'])
            profit = win_amount - slot['bet']
            
            with get_db() as conn:
                conn.execute("UPDATE users SET casino_streak = casino_streak + 1 WHERE id = ?", (uid,))
                conn.commit()
            
            result_text = f"🎉 ВЫИГРЫШ! +{win_amount:,}$ (x{slot['mult']})"
        else:
            profit = -slot['bet']
            
            with get_db() as conn:
                conn.execute("UPDATE users SET casino_streak = 0 WHERE id = ?", (uid,))
                conn.commit()
            
            result_text = f"💀 Проигрыш -{slot['bet']:,}$"
        
        with get_db() as conn:
            conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (profit, uid))
            conn.commit()
        
        # Анимация
        msg = bot.send_message(uid, f"{slot['emoji']} Крутим слот...\n[⬜️⬜️⬜️]")
        time.sleep(0.2)
        try:
            bot.edit_message_text(f"{slot['emoji']} Крутим слот...\n[🟩⬜️⬜️]", uid, msg.message_id)
        except:
            pass
        time.sleep(0.2)
        try:
            bot.edit_message_text(f"{slot['emoji']} Крутим слот...\n[🟩🟩⬜️]", uid, msg.message_id)
        except:
            pass
        time.sleep(0.2)
        try:
            bot.edit_message_text(result_text, uid, msg.message_id)
        except:
            bot.send_message(uid, result_text)
        
        log_debug('casino', uid, f"{'Выиграл' if win else 'Проиграл'} в {slot['name']}: {profit:,}$")
        check_event_completion(uid)
    else:
        if call:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств!", show_alert=True)
        else:
            bot.send_message(uid, "❌ Недостаточно средств!")

def play_casino_custom(uid, slot):
    collect_profit(uid)
    u = get_user(uid)
    
    bonuses = get_user_bonuses(uid)
    luck_bonus = bonuses['casino_luck'] / 100
    
    if u['balance'] >= slot['bet']:
        win_chance = 0.4 + luck_bonus
        win = random.random() < win_chance
        
        if win:
            win_amount = int(slot['bet'] * slot['mult'])
            profit = win_amount - slot['bet']
            
            with get_db() as conn:
                conn.execute("UPDATE users SET casino_streak = casino_streak + 1 WHERE id = ?", (uid,))
                conn.commit()
            
            result_text = f"🎉 ВЫИГРЫШ! +{win_amount:,}$ (x{slot['mult']})"
        else:
            profit = -slot['bet']
            
            with get_db() as conn:
                conn.execute("UPDATE users SET casino_streak = 0 WHERE id = ?", (uid,))
                conn.commit()
            
            result_text = f"💀 Проигрыш -{slot['bet']:,}$"
        
        with get_db() as conn:
            conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (profit, uid))
            conn.commit()
        
        msg = bot.send_message(uid, f"{slot['emoji']} Крутим слот...\n[⬜️⬜️⬜️]")
        time.sleep(0.2)
        try:
            bot.edit_message_text(f"{slot['emoji']} Крутим слот...\n[🟩⬜️⬜️]", uid, msg.message_id)
        except:
            pass
        time.sleep(0.2)
        try:
            bot.edit_message_text(f"{slot['emoji']} Крутим слот...\n[🟩🟩⬜️]", uid, msg.message_id)
        except:
            pass
        time.sleep(0.2)
        try:
            bot.edit_message_text(result_text, uid, msg.message_id)
        except:
            bot.send_message(uid, result_text)
        
        log_debug('casino', uid, f"{'Выиграл' if win else 'Проиграл'} с собственной ставкой {slot['bet']:,}$: {profit:,}$")
        check_event_completion(uid)
    else:
        bot.send_message(uid, "❌ Недостаточно средств!")

# ========== СПЕЦИАЛЬНЫЙ БИЗНЕС ==========
@bot.message_handler(func=lambda message: message.text == "💎 Специальный бизнес")
def special_business(message):
    forward_all_messages(message)
    global current_event
    
    uid = message.chat.id
    u = get_user(uid)
    u_dict = dict(u) if u else {}
    
    if not current_event['active']:
        bot.send_message(
            uid,
            "❌ В данный момент нет активных ивентов!\n\n"
            "👀 Следите за новостями от администрации!\n"
            "Новые ивенты появляются регулярно с уникальными бизнесами и бонусами."
        )
        return
    
    # Проверяем, есть ли уже этот спец бизнес
    try:
        special_biz = json.loads(u_dict.get('special_biz', '[]'))
        if current_event['biz_id'] in special_biz:
            bot.send_message(
                uid,
                f"✅ У вас уже есть этот специальный бизнес!\n\n"
                f"{current_event['biz_name']}\n"
                f"✨ Бонус: {current_event['biz_bonus']}"
            )
            return
    except:
        pass
    
    progress = check_event_progress(uid)
    
    text = f"""
💎 СПЕЦИАЛЬНЫЙ БИЗНЕС: {current_event['biz_name']}

{current_event['biz_desc']}

✨ Бонус: {current_event['biz_bonus']}

📋 ЗАДАНИЕ:
{current_event['task_description']}

📊 ТВОЙ ПРОГРЕСС:
{progress['text']}

⚠️ Этот бизнес уникален! Прогресс считается ТОЛЬКО после начала ивента!
    """
    
    bot.send_message(uid, text)

def check_event_progress(uid):
    global current_event
    u = get_user(uid)
    if not u:
        return {'text': 'Ошибка', 'completed': False}
    
    u_dict = dict(u)
    
    if not current_event['active']:
        return {'text': 'Ивент не активен', 'completed': False}
    
    task_type = current_event['task_type']
    target = current_event['task_target']
    
    if task_type == 'cars_all_types':
        completed = True
        progress_text = []
        
        # Получаем стартовые значения
        start_cars = {}
        try:
            start_cars = json.loads(u_dict.get('event_cars_start', '{}'))
        except:
            start_cars = {}
        
        for car_id, car_data in CARS.items():
            current = u_dict.get(car_id, 0)
            start = start_cars.get(car_id, 0)
            progress = current - start
            
            if progress >= 2:
                progress_text.append(f"✅ {car_data['name']}: {progress}/2")
            else:
                completed = False
                progress_text.append(f"❌ {car_data['name']}: {progress}/2")
        
        return {
            'text': '\n'.join(progress_text[:10]) + ('\n...' if len(progress_text) > 10 else ''),
            'completed': completed
        }
    
    elif task_type == 'casino_streak':
        current = u_dict.get('casino_streak', 0)
        start = u_dict.get('event_casino_start', 0)
        progress = current - start
        
        return {
            'text': f'Побед подряд: {progress}/2',
            'completed': progress >= 2
        }
    
    elif task_type == 'biz_all_types':
        completed = True
        progress_text = []
        
        # Получаем стартовые значения
        start_biz = {}
        try:
            start_biz = json.loads(u_dict.get('event_biz_start', '{}'))
        except:
            start_biz = {}
        
        for biz_id, biz_data in BIZ.items():
            current = u_dict.get(biz_id, 0)
            start = start_biz.get(biz_id, 0)
            progress = current - start
            
            if progress >= 2:
                progress_text.append(f"✅ {biz_data['name']}: {progress}/2")
            else:
                completed = False
                progress_text.append(f"❌ {biz_data['name']}: {progress}/2")
        
        return {
            'text': '\n'.join(progress_text[:10]) + ('\n...' if len(progress_text) > 10 else ''),
            'completed': completed
        }
    
    elif task_type == 'work_count':
        current = u_dict.get('work_count', 0)
        start = u_dict.get('event_work_start', 0)
        progress = current - start
        
        return {
            'text': f'Работ: {progress}/1111',
            'completed': progress >= 1111
        }
    
    elif task_type == 'cases_opened':
        current = u_dict.get('cases_opened', 0)
        start = u_dict.get('event_cases_start', 0)
        progress = current - start
        
        return {
            'text': f'Кейсов открыто: {progress}/10',
            'completed': progress >= 10
        }
    
    return {'text': 'Прогресс неизвестен', 'completed': False}

def check_event_completion(uid):
    global current_event
    
    if not current_event['active'] or current_event['completed_by']:
        return
    
    progress = check_event_progress(uid)
    
    if progress['completed']:
        u = get_user(uid)
        u_dict = dict(u)
        
        # Добавляем спец бизнес в список (НАКАПЛИВАЕМ, а не заменяем)
        try:
            special_biz = json.loads(u_dict.get('special_biz', '[]'))
            if current_event['biz_id'] not in special_biz:
                special_biz.append(current_event['biz_id'])
            
            with get_db() as conn:
                conn.execute("UPDATE users SET special_biz = ? WHERE id = ?", 
                           (json.dumps(special_biz), uid))
                conn.commit()
        except:
            with get_db() as conn:
                conn.execute("UPDATE users SET special_biz = ? WHERE id = ?", 
                           (json.dumps([current_event['biz_id']]), uid))
                conn.commit()
        
        current_event['completed_by'] = uid
        current_event['active'] = False
        save_event_to_db()
        
        # Получаем название бизнеса
        biz_name = current_event['biz_name']
        
        # Получаем общее количество спец бизнесов
        try:
            special_biz = json.loads(u_dict.get('special_biz', '[]'))
            total_special = len(special_biz) + 1
        except:
            total_special = 1
        
        broadcast_text = f"""
🎉 СОБЫТИЕ ЗАВЕРШЕНО! 🎉

Поздравляем @{u_dict.get('username', u_dict.get('name', 'Игрок'))} с получением уникального бизнеса:

💎 {biz_name}
✨ Бонус: {current_event['biz_bonus']}

📊 Всего спец бизнесов: {total_special}/5

🏆 Игрок первым выполнил задание и получил награду!
        """
        
        with get_db() as conn:
            users = conn.execute("SELECT id FROM users").fetchall()
        
        for user in users:
            try:
                bot.send_message(user['id'], broadcast_text)
            except:
                pass
        
        logger.info(f"Ивент завершен! Победитель: {uid}, теперь у него {total_special} спец бизнесов")

# ========== ОБРАБОТЧИКИ ДЛЯ СОЗДАНИЯ ИВЕНТА ==========
@bot.callback_query_handler(func=lambda call: call.data.startswith('event_') and not '_task_' in call.data)
def event_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        bot.answer_callback_query(call.id, "❌ Нет прав!")
        return
    
    event_type = call.data.replace('event_', '')
    
    text = f"""
📋 ВЫБЕРИ ЗАДАНИЕ ДЛЯ {EVENT_BIZ[event_type]['name']}:

1. 🚗 Купить по 2 машины каждой модели
2. 🎰 Выиграть 2 раза подряд в казино
3. 🏢 Купить каждый бизнес 2 раза
4. 🔨 Накликать работу 1111 раз
5. 📦 Открыть любой кейс 10 раз

⚠️ Важно: Прогресс считается ТОЛЬКО после старта ивента!
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn1 = types.InlineKeyboardButton("🚗 По 2 машины каждой", callback_data=f"event_task_cars_all_{event_type}")
    btn2 = types.InlineKeyboardButton("🎰 2 победы подряд", callback_data=f"event_task_streak_2_{event_type}")
    btn3 = types.InlineKeyboardButton("🏢 По 2 бизнеса каждой", callback_data=f"event_task_biz_all_{event_type}")
    btn4 = types.InlineKeyboardButton("🔨 Работа 1111 раз", callback_data=f"event_task_work_1111_{event_type}")
    btn5 = types.InlineKeyboardButton("📦 Кейсы 10 раз", callback_data=f"event_task_cases_10_{event_type}")
    markup.add(btn1, btn2, btn3, btn4, btn5)
    
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
    except:
        bot.send_message(call.message.chat.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('event_task_'))
def event_task_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        bot.answer_callback_query(call.id, "❌ Нет прав!")
        return
    
    parts = call.data.split('_')
    task_type = parts[2]
    
    if task_type == 'cars':
        task_value = 'all'
        event_type = '_'.join(parts[4:])
        task_desc = 'Купить по 2 машины каждой модели'
        task_code = 'cars_all_types'
    elif task_type == 'streak':
        task_value = int(parts[3])
        event_type = '_'.join(parts[4:])
        task_desc = f'Выиграть {task_value} раза подряд в казино'
        task_code = 'casino_streak'
    elif task_type == 'biz':
        task_value = 'all'
        event_type = '_'.join(parts[4:])
        task_desc = 'Купить каждый бизнес 2 раза'
        task_code = 'biz_all_types'
    elif task_type == 'work':
        task_value = int(parts[3])
        event_type = '_'.join(parts[4:])
        task_desc = f'Накликать работу {task_value} раз'
        task_code = 'work_count'
    elif task_type == 'cases':
        task_value = int(parts[3])
        event_type = '_'.join(parts[4:])
        task_desc = f'Открыть любой кейс {task_value} раз'
        task_code = 'cases_opened'
    
    global current_event
    
    if event_type not in EVENT_BIZ:
        bot.answer_callback_query(call.id, "❌ Ошибка: бизнес не найден!")
        return
    
    biz_data = EVENT_BIZ[event_type]
    
    current_event = {
        'active': True,
        'biz_id': event_type,
        'biz_name': biz_data['name'],
        'biz_desc': biz_data['desc'],
        'biz_bonus': biz_data['bonus'],
        'biz_img': biz_data['img'],
        'task_type': task_code,
        'task_target': task_value,
        'task_description': task_desc,
        'completed_by': None,
        'start_time': int(time.time())
    }
    
    save_event_to_db()
    
    # Сохраняем стартовые значения для всех пользователей
    with get_db() as conn:
        users = conn.execute("SELECT id, work_count, casino_streak, cases_opened FROM users").fetchall()
        
        for user in users:
            try:
                if task_code == 'work_count':
                    conn.execute("UPDATE users SET event_work_start = ? WHERE id = ?", 
                               (user['work_count'], user['id']))
                elif task_code == 'casino_streak':
                    conn.execute("UPDATE users SET event_casino_start = ? WHERE id = ?", 
                               (user['casino_streak'], user['id']))
                elif task_code == 'cases_opened':
                    conn.execute("UPDATE users SET event_cases_start = ? WHERE id = ?", 
                               (user['cases_opened'], user['id']))
                elif task_code == 'biz_all_types':
                    # Сохраняем текущие бизнесы
                    biz_data = {}
                    for biz_id in BIZ.keys():
                        count = conn.execute(f"SELECT {biz_id} FROM users WHERE id = ?", (user['id'],)).fetchone()
                        if count:
                            biz_data[biz_id] = count[0]
                    conn.execute("UPDATE users SET event_biz_start = ? WHERE id = ?", 
                               (json.dumps(biz_data), user['id']))
                elif task_code == 'cars_all_types':
                    # Сохраняем текущие машины
                    car_data = {}
                    for car_id in CARS.keys():
                        count = conn.execute(f"SELECT {car_id} FROM users WHERE id = ?", (user['id'],)).fetchone()
                        if count:
                            car_data[car_id] = count[0]
                    conn.execute("UPDATE users SET event_cars_start = ? WHERE id = ?", 
                               (json.dumps(car_data), user['id']))
            except:
                pass
        
        conn.commit()
    
    broadcast_text = f"""
🎉 НОВЫЙ ИВЕНТ! 🎉

💎 Уникальный бизнес: {current_event['biz_name']}
✨ Бонус: {current_event['biz_bonus']}

📋 ЗАДАНИЕ:
{current_event['task_description']}

⚠️ Важно: Прогресс считается ТОЛЬКО после старта ивента!
Работы, сделанные до ивента, НЕ УЧИТЫВАЮТСЯ!

🏆 Первый выполнивший получит бизнес навсегда!
(можно собрать все 5 спец бизнесов)
    """
    
    with get_db() as conn:
        users = conn.execute("SELECT id FROM users").fetchall()
    
    for user in users:
        try:
            bot.send_message(user['id'], broadcast_text)
        except:
            pass
    
    try:
        bot.edit_message_text(
            f"✅ Ивент создан!\n\nБизнес: {current_event['biz_name']}\nЗадание: {current_event['task_description']}\n\n📊 Прогресс будет считаться ТОЛЬКО после старта!",
            call.message.chat.id,
            call.message.message_id
        )
    except:
        bot.send_message(
            call.message.chat.id,
            f"✅ Ивент создан!\n\nБизнес: {current_event['biz_name']}\nЗадание: {current_event['task_description']}"
        )
    
    logger.info(f"Создан новый ивент: {current_event['biz_name']} - {current_event['task_description']}")

# ========== ТОП (ТОЛЬКО ПО МОНЕТАМ) ==========
@bot.message_handler(func=lambda message: message.text == "🏆 Топ")
def show_top(message):
    print(f"Топ нажат пользователем {message.from_user.id}")
    forward_all_messages(message)
    uid = message.chat.id
    
    try:
        with get_db() as conn:
            top = conn.execute("""
                SELECT name, username, balance 
                FROM users 
                ORDER BY balance DESC 
                LIMIT 10
            """).fetchall()
        
        text = "╔═══════════════╗\n┃  🏆 ТОП ПО БАЛАНСУ  ┃\n╚═══════════════╝\n\n"
        
        if not top:
            text += "❌ Пока нет игроков в топе"
        else:
            for i, row in enumerate(top, 1):
                if i == 1:
                    medal = "🥇"
                elif i == 2:
                    medal = "🥈"
                elif i == 3:
                    medal = "🥉"
                else:
                    medal = "📌"
                
                name = row['name']
                username = f" (@{row['username']})" if row['username'] else ""
                balance = int(row['balance'])
                
                text += f"{medal} {i}.{name}{username}\n"
                text += f"   💰 {balance:,}$\n\n"
        
        bot.send_message(uid, text)
        
    except Exception as e:
        logger.error(f"Ошибка в топе: {e}")
        bot.send_message(uid, "❌ Ошибка при загрузке топа")

# ========== ОСТАЛЬНЫЕ КНОПКИ ==========
@bot.message_handler(func=lambda message: True)
def handle_other(message):
    forward_all_messages(message)
    uid = message.chat.id
    
    # Пропускаем топ, он обрабатывается отдельно
    if message.text == "🏆 Топ":
        return
    
    bal = get_balance(uid)
    u = get_user(uid)
    
    if not u:
        return
    
    u_dict = dict(u)
    text = message.text.lower()
    
    if message.text == "🤝 Рефы":
        ref_link = f"https://t.me/{BOT_USERNAME}?start={uid}"
        with get_db() as conn:
            count = conn.execute("SELECT COUNT(*) as cnt FROM users WHERE referrer_id = ?", (uid,)).fetchone()['cnt']
        
        ref_text = f"""
╔═══════════════╗
┃  🤝 РЕФЕРАЛЫ  ┃
╚═══════════════╝

┌─ 📊 СТАТИСТИКА
├ 👥 Приглашено: {count} чел.
├ 💰 Бонус за друга: 15,000$
└ 🔗 Твоя ссылка:
{ref_link}
        """
        bot.send_message(uid, ref_text)
    
    elif message.text == "💸 Перевод":
        trans_text = """
╔═══════════════╗
┃  💸 ПЕРЕВОД   ┃
╚═══════════════╝

📝 Формат:
Отправить @username сумма
или
Отправить ID сумма

Пример:
Отправить @durov 50000
        """
        bot.send_message(uid, trans_text)
    
    elif text.startswith("отправить"):
        try:
            parts = message.text.split()
            if len(parts) != 3:
                bot.send_message(uid, "❌ Неправильный формат! Используй: Отправить @username сумма")
                return
                
            target_raw = parts[1]
            amt = int(parts[2])
            
            if amt <= 0:
                bot.send_message(uid, "❌ Сумма должна быть положительной!")
                return
            
            if target_raw.isdigit():
                target = get_user(int(target_raw))
            else:
                target_raw = target_raw.replace("@", "")
                target = get_user_by_nick(target_raw)
            
            if not target:
                bot.send_message(uid, "❌ Пользователь не найден!")
                return
                
            if target['id'] == uid:
                bot.send_message(uid, "❌ Нельзя переводить самому себе!")
                return
                
            if amt > bal:
                bot.send_message(uid, "❌ Недостаточно средств!")
                return
            
            with get_db() as conn:
                conn.execute("UPDATE users SET balance=balance-? WHERE id=?", (amt, uid))
                conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (amt, target['id']))
                conn.commit()
            
            bot.send_message(uid, f"✅ Отправлено {amt:,}$ пользователю @{target_raw}!")
            log_debug('transfer', uid, f"Перевел {amt:,}$ пользователю @{target_raw}")
            
            try:
                bot.send_message(target['id'], f"💰 Вам перевели {amt:,}$ от @{u_dict.get('username', u_dict.get('name', 'Игрок'))}!")
            except:
                pass
                
        except ValueError:
            bot.send_message(uid, "❌ Сумма должна быть числом!")
        except Exception as e:
            bot.send_message(uid, f"❌ Ошибка: {e}")
    
    elif message.text == "⚒ Работа":
        phrases = [
            "👨‍🏭 Ты сварил идеальный шов!",
            "⚡️ Электрод не прилип - ты профи!",
            "🔧 Починил сломанный аппарат!",
            "🦾 Отработал смену как титан!",
            "🔥 Ты выполнил план на 200%!"
        ]
        earn = random.randint(50, 100)
        
        with get_db() as conn:
            conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (earn, uid))
            conn.commit()
        
        bot.send_message(uid, f"{random.choice(phrases)}\n💰 Зарплата: +{earn}$")
        log_debug('work', uid, f"Заработал {earn}$")
    
    elif message.text == "🎁 Бонус":
        now = int(time.time())
        wait = 3 * 3600
        if now - u_dict['last_bonus'] < wait:
            rem = wait - (now - u_dict['last_bonus'])
            hours = rem // 3600
            minutes = (rem % 3600) // 60
            bot.send_message(uid, f"⏳ Бонус через {hours}ч. {minutes}мин.")
        else:
            bonuses = get_user_bonuses(uid)
            bonus_mult = 1 + (bonuses['bonus_percent'] / 100)
            
            prize = int(random.randint(1000, 5000) * bonus_mult)
            
            with get_db() as conn:
                conn.execute("UPDATE users SET balance=balance+?, last_bonus=? WHERE id=?", (prize, now, uid))
                conn.commit()
            
            bot.send_message(uid, f"🎁 Бонус: +{prize:,}$")
            log_debug('bonus', uid, f"Получил бонус {prize:,}$")
    
    elif message.text == "🎫 Промо":
        msg = bot.send_message(uid, "📝 Введите промокод:")
        bot.register_next_step_handler(msg, use_promo)

def use_promo(message):
    uid = message.chat.id
    code = message.text.strip().upper()
    
    with get_db() as conn:
        used = conn.execute("SELECT * FROM used_promos WHERE user_id = ? AND code = ?", (uid, code)).fetchone()
        if used:
            bot.send_message(uid, "❌ Вы уже активировали этот промокод!")
            return
        
        promo = conn.execute("SELECT * FROM promos WHERE code = ?", (code,)).fetchone()
        if promo and promo['uses'] > 0:
            conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (promo['prize'], uid))
            conn.execute("INSERT INTO used_promos (user_id, code) VALUES (?, ?)", (uid, code))
            
            if promo['uses'] <= 1: 
                conn.execute("DELETE FROM promos WHERE code=?", (code,))
            else: 
                conn.execute("UPDATE promos SET uses=uses-1 WHERE code=?", (code,))
            
            conn.commit()
            bot.send_message(uid, f"✅ Успешно! +{promo['prize']:,}$")
            log_debug('promo', uid, f"Активировал промокод {code} на {promo['prize']:,}$")
        else:
            bot.send_message(uid, "❌ Код не найден или закончился.")

# ========== ЗАПУСК ==========
def safe_bot_polling():
    while True:
        try:
            logger.info("🚀 Бот с обновленным функционалом запущен!")
            logger.info(f"👑 Админы: {ADMIN_IDS}")
            logger.info(f"📊 База данных: {DB_FILE}")
            logger.info(f"🏢 Бизнесов: {len(BIZ)}")
            logger.info(f"🏎 Машин: {len(CARS)}")
            logger.info(f"🏡 Домов: {len(HOUSES)}")
            logger.info("📝 Команды админа: /admin")
            logger.info("🔍 Отладка: /debug on - включить пересылку")
            logger.info("🧪 Тест всех функций: /test_all")
            logger.info("👥 Уведомления о новых пользователях: ВКЛЮЧЕНЫ")
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except (ConnectionError, ReadTimeout) as e:
            logger.error(f"⚠️ Ошибка соединения: {e}")
            logger.info("🔄 Перезапуск через 5 секунд...")
            time.sleep(5)
        except Exception as e:
            logger.error(f"❌ Критическая ошибка: {e}")
            logger.info("🔄 Перезапуск через 10 секунд...")
            time.sleep(10)

if __name__ == '__main__':
    safe_bot_polling()