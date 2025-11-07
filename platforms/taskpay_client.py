"""
TaskPay Platform Integration - Production Real API Client
Использует Playwright для обхода anti-bot защиты
"""
import asyncio
import json
import logging
import random
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Dict, Any

from automation.taskpay_browser import TaskPayStealthBrowser

logger = logging.getLogger(__name__)


@dataclass
class Task:
    """Модель задания"""
    id: str
    title: str
    description: str
    price: float
    category: str
    deadline: datetime
    difficulty: str
    requirements: Dict[str, Any]
    platform: str = "TaskPay"
    url: str = ""
    completion_time: int = 30  # minutes

    @property
    def profit_per_hour(self) -> float:
        """Расчет доходности для приоритизации"""
        hours = max(self.completion_time / 60, 0.1)
        return self.price / hours


@dataclass
class Session:
    """Модель сессии пользователя"""
    user_id: str
    email: str
    token: str
    cookies: List[Dict]
    is_authenticated: bool
    balance: float = 0.0
    rating: float = 0.0
    completed_tasks: int = 0


class TaskPayRealClient:
    """Production-ready клиент для TaskPay"""

    # TODO: Заменить на реальный URL TaskPay
    BASE_URL = "https://taskpay.ru"

    def __init__(
        self,
        email: str,
        password: str,
        proxy: Optional[str] = None,
        demo_mode: bool = False
    ):
        self.email = email
        self.password = password
        self.proxy = proxy
        self.demo_mode = demo_mode
        self.browser: Optional[TaskPayStealthBrowser] = None
        self.is_authenticated = False
        self.session: Optional[Session] = None

        # Rate limiting
        self.RATE_LIMIT = 30  # запросов в минуту
        self.last_request_time = datetime.min
        self.request_count = 0

        logger.info(f"TaskPayRealClient initialized for {email} (demo={demo_mode})")

    async def __aenter__(self):
        await self.login()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.logout()

    async def _check_rate_limit(self):
        """Строгое соблюдение rate limit"""
        now = datetime.now()
        if now - self.last_request_time < timedelta(seconds=2):
            await asyncio.sleep(2)

        self.request_count += 1
        if self.request_count >= self.RATE_LIMIT:
            await asyncio.sleep(60)
            self.request_count = 0

        self.last_request_time = datetime.now()

    async def login(self) -> Session:
        """Авторизация через браузер"""
        logger.info(f"🔐 Logging in {self.email} (demo={self.demo_mode})")

        if self.demo_mode:
            # Demo режим
            self.session = Session(
                user_id="demo_user_001",
                email=self.email,
                token="demo_token_12345",
                cookies=[],
                is_authenticated=True,
                balance=1250.50,
                rating=4.8,
                completed_tasks=42
            )
            self.is_authenticated = True
            logger.info(f"✅ Demo login successful")
            return self.session

        # Production режим - РЕАЛЬНЫЙ ЛОГИН
        logger.info(f"🌐 Production mode: starting browser automation for {self.email}")
        
        try:
            # Запуск stealth браузера
            logger.info("🚀 Launching stealth browser...")
            self.browser = TaskPayStealthBrowser(proxy=self.proxy, headless=False)  # headless=False для дебага
            await self.browser.start()
            logger.info("✅ Browser started successfully")

            # 1. Открываем главную
            logger.info(f"📡 Navigating to {self.BASE_URL}")
            if not self.browser or not self.browser.page:
                raise Exception("Browser not initialized")
            await self.browser.page.goto(self.BASE_URL, wait_until="domcontentloaded")
            logger.info(f"✅ Page loaded: {self.browser.page.url}")
            await self.browser.human_like_delay(2000, 3000)

            # 2. Ищем и кликаем кнопку "Войти" (пробуем разные селекторы)
            logger.info("🔍 Looking for login button...")
            login_selectors = [
                'a[href="/login"]',
                'a[href="/auth/login"]', 
                'button:has-text("Войти")',
                'a:has-text("Войти")',
                '.login-button',
                '#login-btn'
            ]
            
            login_clicked = False
            for selector in login_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Found login button: {selector}")
                        await self.browser.click_human(selector)
                        login_clicked = True
                        break
                except:
                    continue
            
            if not login_clicked:
                logger.warning("⚠️ Login button not found, assuming already on login page")
            
            await self.browser.page.wait_for_load_state("networkidle", timeout=10000)
            logger.info(f"📍 Current URL: {self.browser.page.url}")

            # 3. Ввод email (пробуем разные селекторы)
            logger.info("⌨️ Entering email...")
            email_selectors = [
                'input[name="email"]',
                'input[type="email"]',
                'input[placeholder*="email" i]',
                'input[id="email"]',
                '#login-email'
            ]
            
            email_entered = False
            for selector in email_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Found email field: {selector}")
                        await self.browser.human_like_typing(selector, self.email, wpm=35)
                        email_entered = True
                        break
                except:
                    continue
            
            if not email_entered:
                raise Exception("❌ Email field not found on page")
            
            await self.browser.human_like_delay(500, 1000)

            # 4. Ввод пароля (пробуем разные селекторы)
            logger.info("🔑 Entering password...")
            password_selectors = [
                'input[name="password"]',
                'input[type="password"]',
                'input[placeholder*="пароль" i]',
                'input[id="password"]',
                '#login-password'
            ]
            
            password_entered = False
            for selector in password_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Found password field: {selector}")
                        await self.browser.human_like_typing(selector, self.password, wpm=40)
                        password_entered = True
                        break
                except:
                    continue
            
            if not password_entered:
                raise Exception("❌ Password field not found on page")
            
            await self.browser.human_like_delay(1000, 1500)

            # 5. Клик кнопки "Войти" (submit)
            logger.info("🚀 Clicking submit button...")
            submit_selectors = [
                'button[type="submit"]',
                'button:has-text("Войти")',
                'input[type="submit"]',
                '.submit-button',
                '#submit-login'
            ]
            
            submit_clicked = False
            for selector in submit_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Found submit button: {selector}")
                        await self.browser.click_human(selector)
                        submit_clicked = True
                        break
                except:
                    continue
            
            if not submit_clicked:
                raise Exception("❌ Submit button not found")

            # 6. Ждем успешного редиректа или проверяем URL
            logger.info("⏳ Waiting for successful login...")
            try:
                # Пробуем дождаться редиректа на дашборд
                await self.browser.page.wait_for_url(
                    f"{self.BASE_URL}/dashboard",
                    timeout=15000
                )
                logger.info("✅ Redirected to dashboard")
            except Exception as redirect_error:
                # Проверяем текущий URL - может быть другой путь
                current_url = self.browser.page.url
                logger.info(f"📍 Current URL after login: {current_url}")
                
                # Проверяем наличие ошибок на странице
                error_selectors = ['.error-message', '.alert-danger', '.login-error', '#error-msg']
                error_msg = None
                
                for err_selector in error_selectors:
                    try:
                        if await self.browser.page.query_selector(err_selector):
                            error_msg = await self.browser.page.text_content(err_selector)
                            break
                    except:
                        continue
                
                if error_msg:
                    logger.error(f"❌ Login failed: {error_msg}")
                    raise Exception(f"Login failed: {error_msg}")
                
                # Если нет ошибки и URL изменился - считаем успешным
                if current_url != f"{self.BASE_URL}/login" and "/login" not in current_url:
                    logger.info("✅ Login appears successful (URL changed)")
                else:
                    raise Exception(f"Login may have failed - still on login page: {current_url}")

            # 7. Получаем токен
            token = await self.browser.page.evaluate(
                "() => localStorage.getItem('auth_token')"
            )

            if not token:
                raise Exception("Token not found")

            # 8. Загружаем профиль
            await self._load_account_profile()

            if not self.session:
                raise Exception("Session not created after login")
            logger.info(f"✅ Logged in, balance: {self.session.balance}₽")
            self.is_authenticated = True
            return self.session

        except Exception as e:
            logger.error(f"❌ Login error: {e}")
            
            # Сохраняем скриншот для дебага
            if self.browser and self.browser.page:
                try:
                    screenshot_path = f"logs/taskpay_login_error_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    await self.browser.page.screenshot(path=screenshot_path)
                    logger.info(f"📸 Screenshot saved: {screenshot_path}")
                except:
                    pass
            
            if self.browser:
                await self.browser.stop()
            raise

    async def logout(self):
        """Выход с очисткой"""
        if self.browser:
            await self.browser.stop()
        self.is_authenticated = False
        logger.info("🚪 Logged out")

    async def _load_account_profile(self):
        """Парсинг профиля"""
        if not self.browser or not self.browser.page or not self.browser.context:
            raise Exception("Browser not initialized")
        await self.browser.page.goto(f"{self.BASE_URL}/profile")
        await self.browser.human_like_delay()

        # Парсим данные
        balance_text = await self.browser.page.text_content('.balance-amount')
        balance = float(re.sub(r'[^\d.]', '', balance_text or '0'))

        rating_text = await self.browser.page.text_content('.rating-value')
        rating = float(rating_text or '0')

        tasks_text = await self.browser.page.text_content('.completed-tasks')
        completed = int(re.findall(r'\d+', tasks_text or '0')[0]) if tasks_text else 0

        cookies = await self.browser.context.cookies()

        self.session = Session(
            user_id=self.email,
            email=self.email,
            token=cookies[0]['value'] if cookies else '',
            cookies=cookies,
            is_authenticated=True,
            balance=balance,
            rating=rating,
            completed_tasks=completed
        )

    async def get_available_tasks(self, limit: int = 20) -> List[Task]:
        """Получить доступные задания"""
        if self.demo_mode:
            logger.info(f"[DEMO] Fetching {limit} tasks")
            return self._get_demo_tasks(limit)

        await self._check_rate_limit()

        try:
            if not self.browser or not self.browser.page:
                raise Exception("Browser not initialized")
            await self.browser.page.goto(f"{self.BASE_URL}/tasks")
            await self.browser.human_like_delay(1500, 2500)

            # Скроллим страницу
            for _ in range(random.randint(1, 3)):
                await self.browser.page.mouse.wheel(0, 400)
                await self.browser.human_like_delay(500, 1000)

            # Парсим задачи
            task_cards = await self.browser.page.query_selector_all('.task-card')
            tasks = []

            for card in task_cards[:limit]:
                try:
                    task_id = await card.get_attribute('data-task-id')
                    title = await card.query_selector('.task-title')
                    price = await card.query_selector('.task-price')

                    tasks.append(Task(
                        id=task_id,
                        title=await title.text_content(),
                        description=await card.text_content(),
                        price=float(re.sub(r'[^\d.]', '', await price.text_content())),
                        category=await card.get_attribute('data-category') or 'general',
                        deadline=datetime.now() + timedelta(days=1),
                        difficulty='medium',
                        requirements={},
                        url=f"{self.BASE_URL}/task/{task_id}"
                    ))
                except Exception as e:
                    logger.warning(f"Failed to parse task: {e}")

            logger.info(f"✅ Found {len(tasks)} tasks")
            return tasks

        except Exception as e:
            logger.error(f"❌ Error fetching tasks: {e}")
            return []

    def _get_demo_tasks(self, limit: int) -> List[Task]:
        """Демо задания"""
        demo_tasks = []
        categories = ["Тестирование", "Копирайтинг", "Опросы", "Проверка сайтов"]

        for i in range(min(limit, 20)):
            demo_tasks.append(Task(
                id=f"demo_task_{i+1:03d}",
                title=f"Демо задание #{i+1}",
                description=f"Описание демо-задания {i+1}",
                price=round(random.uniform(50, 500), 2),
                category=random.choice(categories),
                deadline=datetime.now() + timedelta(days=1),
                difficulty=random.choice(['easy', 'medium', 'hard']),
                requirements={},
                completion_time=random.randint(15, 60)
            ))

        return demo_tasks

    async def execute_task(self, task_id: str, solution_data: Dict[str, Any]) -> bool:
        """Выполнить задание с продвинутой обработкой форм"""
        if self.demo_mode:
            logger.info(f"[DEMO] Executing task: {task_id}")
            await asyncio.sleep(random.uniform(1, 3))
            return random.random() > 0.1

        await self._check_rate_limit()

        try:
            # Открываем задание
            logger.info(f"📂 Открытие задания {task_id}")
            if not self.browser or not self.browser.page:
                raise Exception("Browser not initialized")
            await self.browser.page.goto(f"{self.BASE_URL}/task/{task_id}")
            await self.browser.human_like_delay(2000, 3000)

            # Ищем и кликаем кнопку "Начать" (разные варианты)
            start_selectors = [
                'button:has-text("Начать")',
                'button:has-text("Приступить")',
                'a:has-text("Начать")',
                '.start-task-btn',
                '#start-button'
            ]
            
            started = False
            for selector in start_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Найдена кнопка старта: {selector}")
                        await self.browser.click_human(selector)
                        started = True
                        break
                except:
                    continue
            
            if not started:
                logger.warning("⚠️ Кнопка 'Начать' не найдена, пропускаем")
            
            await self.browser.human_like_delay(1000, 2000)

            # Заполняем форму с умной обработкой типов полей
            logger.info(f"📝 Заполнение формы ({len(solution_data)} полей)")
            
            for field_name, value in solution_data.items():
                try:
                    # Пробуем разные селекторы для поля
                    field_selectors = [
                        f'input[name="{field_name}"]',
                        f'textarea[name="{field_name}"]',
                        f'select[name="{field_name}"]',
                        f'#{field_name}',
                        f'[data-field="{field_name}"]'
                    ]
                    
                    field_found = False
                    for selector in field_selectors:
                        element = await self.browser.page.query_selector(selector)
                        if element:
                            # Определяем тип элемента
                            tag_name = await element.evaluate('el => el.tagName.toLowerCase()')
                            input_type = await element.evaluate('el => el.type') if tag_name == 'input' else None
                            
                            # Заполняем в зависимости от типа
                            if tag_name == 'select':
                                # Dropdown - выбираем значение
                                await element.select_option(str(value))
                                logger.debug(f"  ✓ Select '{field_name}': {value}")
                            
                            elif input_type == 'checkbox':
                                # Checkbox - ставим галочку если True
                                if value:
                                    await element.check()
                                logger.debug(f"  ✓ Checkbox '{field_name}': {value}")
                            
                            elif input_type == 'radio':
                                # Radio - кликаем если значение совпадает
                                await element.click()
                                logger.debug(f"  ✓ Radio '{field_name}': {value}")
                            
                            elif tag_name == 'textarea':
                                # Textarea - печатаем как человек
                                await self.browser.human_like_typing(selector, str(value), wpm=45)
                                logger.debug(f"  ✓ Textarea '{field_name}': {len(str(value))} символов")
                            
                            else:
                                # Обычный input - печатаем как человек
                                await self.browser.human_like_typing(selector, str(value), wpm=40)
                                logger.debug(f"  ✓ Input '{field_name}': {value}")
                            
                            field_found = True
                            await self.browser.human_like_delay(500, 1200)
                            break
                    
                    if not field_found:
                        logger.warning(f"  ⚠️ Поле '{field_name}' не найдено")
                
                except Exception as field_error:
                    logger.warning(f"  ⚠️ Ошибка заполнения поля '{field_name}': {field_error}")
                    continue
            
            # Скролл вниз перед отправкой
            await self.browser.page.mouse.wheel(0, 300)
            await self.browser.human_like_delay(800, 1500)

            # Отправка формы (разные варианты кнопок)
            logger.info("📤 Отправка формы...")
            submit_selectors = [
                'button:has-text("Отправить")',
                'button:has-text("Завершить")',
                'button[type="submit"]',
                'input[type="submit"]',
                '.submit-btn',
                '#submit-button'
            ]
            
            submitted = False
            for selector in submit_selectors:
                try:
                    if await self.browser.page.query_selector(selector):
                        logger.info(f"✅ Найдена кнопка отправки: {selector}")
                        await self.browser.click_human(selector)
                        submitted = True
                        break
                except:
                    continue
            
            if not submitted:
                logger.error("❌ Кнопка отправки не найдена!")
                return False

            # Проверка успеха (расширенный список индикаторов)
            logger.info("⏳ Ожидание результата...")
            success_selectors = [
                '.success-message',
                '.task-completed',
                '.alert-success',
                '[data-status="success"]',
                ':has-text("Задание выполнено")',
                ':has-text("Успешно")'
            ]
            
            for selector in success_selectors:
                try:
                    if not self.browser or not self.browser.page:
                        break
                    await self.browser.page.wait_for_selector(selector, timeout=10000)
                    logger.info(f"✅ Задание {task_id} выполнено успешно!")
                    return True
                except:
                    continue
            
            # Проверка на ошибки
            error_selectors = [
                '.error-message',
                '.alert-danger',
                '[data-status="error"]',
                ':has-text("Ошибка")',
                ':has-text("Отклонено")'
            ]
            
            for selector in error_selectors:
                error_element = await self.browser.page.query_selector(selector)
                if error_element:
                    error_text = await error_element.text_content()
                    logger.warning(f"⚠️ Задание отклонено: {error_text}")
                    return False
            
            logger.warning(f"⚠️ Неопределенный статус задания {task_id}")
            return False

        except Exception as e:
            logger.error(f"❌ Ошибка выполнения задания {task_id}: {e}")
            
            # Сохраняем скриншот для дебага
            if self.browser and self.browser.page:
                try:
                    screenshot_path = f"logs/taskpay_task_error_{task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    await self.browser.page.screenshot(path=screenshot_path)
                    logger.info(f"📸 Скриншот ошибки: {screenshot_path}")
                except:
                    pass
            
            return False

    async def check_ban_status(self) -> bool:
        """Проверка бана"""
        if self.demo_mode:
            return False

        try:
            await self.browser.page.goto(f"{self.BASE_URL}/profile")
            await self.browser.human_like_delay()

            ban_banner = await self.browser.page.query_selector('.ban-banner')
            if ban_banner:
                reason = await ban_banner.text_content()
                logger.critical(f"🚨 ACCOUNT BANNED: {reason}")
                return True

            return False
        except:
            return False

    async def close(self):
        """Закрытие"""
        await self.logout()