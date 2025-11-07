from fastapi import FastAPI, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
import os
import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

app = FastAPI(title="TaskPay Web Dashboard", docs_url=None, redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://web.telegram.org", "https://*.telegram.org", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

templates = Jinja2Templates(directory="web_panel/telegram")

MASTER_KEY = os.getenv("MASTER_KEY")
if not MASTER_KEY:
    logger.warning("⚠️  MASTER_KEY not set! Using demo key. SET IN PRODUCTION!")
    MASTER_KEY = 'demo-key-SET-IN-PRODUCTION'

def verify_master_key(key: str = Query(...)):
    """Проверка мастер-ключа"""
    if key != MASTER_KEY:
        raise HTTPException(status_code=401, detail="Invalid MASTER_KEY")
    return True

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, key: str = Depends(verify_master_key)):
    """Главная страница дашборда для Telegram Web App"""
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "web_app_version": "8.0",
        "master_key": MASTER_KEY
    })

@app.get("/api/status")
async def get_status(key: str = Depends(verify_master_key)):
    """Получение полного статуса системы"""
    try:
        from utils.redis_queue import RedisQueue
        queue = RedisQueue()
        
        balance = await queue.get("taskpay:balance:total") or "0"
        tasks_today = await queue.get("taskpay:tasks:today:count") or "0"
        earnings_today = await queue.get("taskpay:earnings:today") or "0"
        
        worker_keys = await queue.keys("worker_*:active")
        active_workers = len(worker_keys) if worker_keys else 0
        
        ban_detected = await queue.get("taskpay:ban:detected") or "false"
        
        accounts_raw = await queue.get("taskpay:accounts:all")
        accounts = json.loads(accounts_raw) if accounts_raw else []
        
        history = []
        for i in range(24):
            hour_key = f"taskpay:earnings:hour:{i}"
            hour_value = await queue.get(hour_key) or "0"
            history.append(float(hour_value))
        
        return {
            "success": True,
            "data": {
                "balance": float(balance),
                "earnings_today": float(earnings_today),
                "tasks_today": int(tasks_today),
                "active_workers": active_workers,
                "ban_detected": ban_detected == "true",
                "accounts": accounts,
                "hourly_history": history,
                "updated_at": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logging.error(f"Status error: {e}")
        return {"success": False, "error": str(e)}

@app.post("/api/workers/control")
async def control_workers(action: str, key: str = Depends(verify_master_key)):
    """Управление воркерами"""
    if action not in ["start", "stop", "resume"]:
        raise HTTPException(status_code=400, detail="Invalid action")
    
    try:
        from utils.redis_queue import RedisQueue
        queue = RedisQueue()
        
        await queue.set("workers:control:global", action, ttl=86400)
        return {"success": True, "action": action}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/emergency-stop")
async def emergency_stop(key: str = Depends(verify_master_key)):
    """Аварийная остановка"""
    try:
        from utils.emergency_stop import trigger_emergency_stop
        result = await trigger_emergency_stop()
        return {"success": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/logs")
async def get_logs(key: str = Depends(verify_master_key)):
    """Получение последних логов"""
    try:
        from utils.redis_queue import RedisQueue
        queue = RedisQueue()
        
        logs = await queue.lrange("logs:recent", 0, 99) or []
        return {"logs": logs}
    except Exception as e:
        return {"logs": [], "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 5000))
    uvicorn.run(app, host="0.0.0.0", port=port)
