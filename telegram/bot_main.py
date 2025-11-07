import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
ADMIN_ID = int(os.getenv('TELEGRAM_ADMIN_ID', '0'))
WEB_APP_URL = os.getenv('REPL_URL', 'http://localhost:5000')
MASTER_KEY = os.getenv('MASTER_KEY', 'default-key')

bot = None
dp = None

if API_TOKEN and API_TOKEN != 'YOUR_BOT_TOKEN':
    try:
        bot = Bot(token=API_TOKEN)
        dp = Dispatcher()
        logger.info("Telegram bot initialized")
    except Exception as e:
        logger.warning(f"Failed to initialize bot: {e}")
        bot = None
        dp = None
else:
    logger.warning("TELEGRAM_BOT_TOKEN not configured, bot disabled")

def get_main_menu() -> InlineKeyboardMarkup:
    """Главное меню с Web App кнопкой"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="📊 Открыть панель управления",
                web_app=WebAppInfo(url=f"{WEB_APP_URL}?key={MASTER_KEY}")
            )
        ],
        [
            InlineKeyboardButton(text="💰 Баланс", callback_data="balance"),
            InlineKeyboardButton(text="📋 Задачи", callback_data="tasks")
        ],
        [
            InlineKeyboardButton(text="🔍 Проверить бан", callback_data="check_ban"),
            InlineKeyboardButton(text="🚨 Стоп", callback_data="emergency_stop")
        ]
    ])

async def cmd_start(message: types.Message):
    """Стартовая команда"""
    welcome_text = """
🚀 **TaskPay Automation Bot v8.0**

Это бот для автоматического заработка на TaskPay.ru через браузерную эмуляцию.

**Функции:**
• 📊 Веб-панель управления (открыть кнопкой ниже)
• 💰 Просмотр баланса в реальном времени
• 📋 Доступные задания
• 🔍 Мониторинг бан-статуса
• 🚨 Аварийная остановка

**Безопасность:**
• Stealth browser
• Human-like behavior
• Proxy rotation
• Auto warmup
    """
    
    if ADMIN_ID > 0 and message.from_user.id != ADMIN_ID:
        await message.answer("❌ Доступ запрещен")
        return
    
    await message.answer(welcome_text, reply_markup=get_main_menu(), parse_mode="Markdown")

async def check_balance(callback: types.CallbackQuery):
    """Проверка баланса через inline"""
    await callback.answer("⏳ Загрузка...")
    
    try:
        from utils.redis_queue import RedisQueue
        queue = RedisQueue()
        balance = await queue.get("taskpay:balance:total") or "0"
        
        text = f"""
💰 **Текущий баланс:** {float(balance):.2f}₽
⏰ **Обновлено:** {datetime.now().strftime('%H:%M:%S')}
        """
        await callback.message.answer(text, reply_markup=get_main_menu(), parse_mode="Markdown")
        
    except Exception as e:
        logger.error(f"Balance check error: {e}")
        await callback.message.answer("❌ Ошибка при проверке баланса")

async def emergency_stop_callback(callback: types.CallbackQuery):
    """Аварийная остановка"""
    await callback.answer("🚨 Активация...", show_alert=True)
    
    try:
        from utils.emergency_stop import trigger_emergency_stop
        
        success = await trigger_emergency_stop()
        
        if success:
            await callback.message.answer(
                "✅ Emergency stop активирован! Все воркеры остановлены.",
                reply_markup=get_main_menu()
            )
            if bot and ADMIN_ID > 0:
                await bot.send_message(ADMIN_ID, f"🚨 Emergency stop triggered by {callback.from_user.id}")
        else:
            await callback.message.answer("❌ Ошибка активации emergency stop")
    except Exception as e:
        logger.error(f"Emergency stop error: {e}")
        await callback.message.answer("❌ Ошибка активации emergency stop")

async def check_ban_status(callback: types.CallbackQuery):
    """Проверка статуса бана"""
    await callback.answer("⏳ Проверка...", show_alert=False)
    
    try:
        from monitoring.ban_guardian import BanGuardian
        
        guardian = BanGuardian()
        is_banned = await guardian.check_all_accounts()
        
        if is_banned:
            await callback.message.answer(
                "🚨 **ОБНАРУЖЕН БАН!**\n\nСистема автоматически остановлена.",
                reply_markup=get_main_menu(),
                parse_mode="Markdown"
            )
        else:
            await callback.message.answer(
                "✅ Все аккаунты в норме. Бан не обнаружен.",
                reply_markup=get_main_menu()
            )
    except Exception as e:
        logger.error(f"Ban check error: {e}")
        await callback.message.answer("❌ Ошибка проверки бана")

async def show_tasks(callback: types.CallbackQuery):
    """Показать статистику задач"""
    await callback.answer("⏳ Загрузка...")
    
    try:
        from utils.redis_queue import RedisQueue
        queue = RedisQueue()
        
        tasks_today = await queue.get("taskpay:tasks:today:count") or "0"
        earnings_today = await queue.get("taskpay:earnings:today") or "0"
        
        text = f"""
📋 **Статистика за сегодня:**
• Выполнено заданий: {tasks_today}
• Заработано: {float(earnings_today):.2f}₽
⏰ **Обновлено:** {datetime.now().strftime('%H:%M:%S')}
        """
        await callback.message.answer(text, reply_markup=get_main_menu(), parse_mode="Markdown")
        
    except Exception as e:
        logger.error(f"Tasks check error: {e}")
        await callback.message.answer("❌ Ошибка при получении статистики")

async def send_admin_alert(message: str):
    """Отправка алерта админу"""
    if bot is None or ADMIN_ID == 0:
        logger.warning(f"Cannot send alert (bot disabled): {message}")
        return
    
    try:
        await bot.send_message(ADMIN_ID, message, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Failed to send admin alert: {e}")

def register_handlers():
    """Регистрация обработчиков"""
    if dp is None:
        return
    
    dp.message.register(cmd_start, Command("start"))
    dp.callback_query.register(check_balance, F.data == "balance")
    dp.callback_query.register(emergency_stop_callback, F.data == "emergency_stop")
    dp.callback_query.register(check_ban_status, F.data == "check_ban")
    dp.callback_query.register(show_tasks, F.data == "tasks")
    logger.info("Handlers registered")

async def start_bot():
    """Запуск бота"""
    if bot is None or dp is None:
        logger.warning("Telegram bot is disabled (no token configured)")
        while True:
            await asyncio.sleep(3600)
        return
    
    register_handlers()
    logger.info(f"🤖 Starting Telegram Bot with Web App: {WEB_APP_URL}")
    
    try:
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Bot polling error: {e}")
        while True:
            await asyncio.sleep(3600)

if __name__ == '__main__':
    asyncio.run(start_bot())
