"""
Environment Loader - Auto-detection of Replit/Server Environment
"""
import os
import secrets
import logging

logger = logging.getLogger(__name__)


def load_repl_config():
    """Auto-detection and configuration of environment"""
    
    # Check if running on Replit
    if "REPLIT_DB_URL" in os.environ:
        # We're on Replit
        repl_slug = os.environ.get("REPL_SLUG", "taskpay")
        repl_owner = os.environ.get("REPL_OWNER", "user")
        replit_cluster = os.environ.get("REPLIT_CLUSTER", "replit.dev")
        
        os.environ["REPL_URL"] = f"https://{repl_slug}-{repl_owner}.{replit_cluster}"
        
        # Use Replit's secure key if available, otherwise generate
        if not os.environ.get("MASTER_KEY"):
            os.environ["MASTER_KEY"] = os.environ.get("REPL_ID", secrets.token_urlsafe(32))
        
        logger.info(f"🔧 Replit detected: {os.environ['REPL_URL']}")
        logger.info(f"🔑 Master key configured")
        
    else:
        # Server environment
        os.environ.setdefault("REPL_URL", "http://localhost:5000")
        
        if not os.environ.get("MASTER_KEY"):
            # Generate master key
            master_key = secrets.token_urlsafe(32)
            os.environ["MASTER_KEY"] = master_key
            logger.warning(f"⚠️ Generated temporary MASTER_KEY: {master_key}")
            logger.warning("⚠️ Set MASTER_KEY in .env for production!")
        
        logger.info(f"🔧 Server environment: {os.environ['REPL_URL']}")
    
    # Auto-detect demo mode
    if not os.environ.get("DEMO_MODE"):
        # If no TaskPay credentials, enable demo mode
        if not os.environ.get("TASKPAY_ACCOUNTS"):
            os.environ["DEMO_MODE"] = "true"
            logger.warning("⚠️ No TASKPAY_ACCOUNTS found, enabling DEMO_MODE")
        else:
            os.environ["DEMO_MODE"] = "false"
    
    # Set defaults
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
    os.environ.setdefault("WARMUP_MODE", "true")
    os.environ.setdefault("MAX_EARNINGS_PER_DAY", "50")
    
    logger.info("✅ Environment configuration loaded successfully")
    
    return {
        "repl_url": os.environ.get("REPL_URL"),
        "master_key": os.environ.get("MASTER_KEY"),
        "demo_mode": os.environ.get("DEMO_MODE") == "true",
        "redis_url": os.environ.get("REDIS_URL"),
    }


def get_taskpay_accounts():
    """Parse and return TaskPay accounts from environment"""
    import json
    
    accounts_str = os.environ.get("TASKPAY_ACCOUNTS", "[]")
    
    if not accounts_str or accounts_str == "[]":
        logger.warning("⚠️ TASKPAY_ACCOUNTS не настроен или пустой")
        logger.info("💡 Добавьте в Secrets:")
        logger.info('   TASKPAY_ACCOUNTS=[{"email":"your@email.com","password":"your_password"}]')
        return []
    
    try:
        accounts = json.loads(accounts_str)
        logger.info(f"✅ Загружено {len(accounts)} TaskPay аккаунтов")
        
        # Валидация аккаунтов
        valid_accounts = []
        for i, acc in enumerate(accounts):
            if not acc.get("email") or not acc.get("password"):
                logger.error(f"❌ Аккаунт #{i+1} невалиден (нет email или password)")
                continue
            logger.info(f"   ✓ Аккаунт {i+1}: {acc['email'][:3]}***@{acc['email'].split('@')[1] if '@' in acc['email'] else '***'}")
            valid_accounts.append(acc)
        
        return valid_accounts
    except json.JSONDecodeError as e:
        logger.error(f"❌ Ошибка парсинга TASKPAY_ACCOUNTS: {e}")
        logger.error(f"   Строка: {accounts_str[:100]}...")
        return []
