import asyncio
import logging
from typing import Optional, List
import os

logger = logging.getLogger(__name__)

try:
    import redis.asyncio as redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("redis.asyncio not available, using fallback")

class RedisQueue:
    """Очередь задач и метрики с Redis"""
    
    def __init__(self):
        self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        self._client = None
        self._fallback_storage = {}
    
    async def _get_client(self):
        """Получение Redis клиента"""
        if not REDIS_AVAILABLE:
            return None
        
        if self._client is None:
            try:
                self._client = redis.Redis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=5
                )
                await self._client.ping()
                logger.info("✅ Redis connected")
            except Exception as e:
                logger.error(f"Redis connection failed: {e}")
                self._client = None
        
        return self._client
    
    async def set(self, key: str, value: str, ttl: Optional[int] = None):
        """Установка значения"""
        client = await self._get_client()
        
        if client:
            try:
                if ttl:
                    await client.setex(key, ttl, value)
                else:
                    await client.set(key, value)
                return True
            except Exception as e:
                logger.error(f"Redis set error: {e}")
        
        self._fallback_storage[key] = value
        return True
    
    async def get(self, key: str) -> Optional[str]:
        """Получение значения"""
        client = await self._get_client()
        
        if client:
            try:
                value = await client.get(key)
                return value
            except Exception as e:
                logger.error(f"Redis get error: {e}")
        
        return self._fallback_storage.get(key)
    
    async def delete(self, key: str):
        """Удаление значения"""
        client = await self._get_client()
        
        if client:
            try:
                await client.delete(key)
                return True
            except Exception as e:
                logger.error(f"Redis delete error: {e}")
        
        if key in self._fallback_storage:
            del self._fallback_storage[key]
        return True
    
    async def incr(self, key: str, amount: int = 1) -> int:
        """Увеличение счетчика"""
        client = await self._get_client()
        
        if client:
            try:
                return await client.incrby(key, amount)
            except Exception as e:
                logger.error(f"Redis incr error: {e}")
        
        current = int(self._fallback_storage.get(key, 0))
        new_value = current + amount
        self._fallback_storage[key] = str(new_value)
        return new_value
    
    async def keys(self, pattern: str) -> List[str]:
        """Поиск ключей по паттерну"""
        client = await self._get_client()
        
        if client:
            try:
                keys = await client.keys(pattern)
                return [k.decode() if isinstance(k, bytes) else k for k in keys]
            except Exception as e:
                logger.error(f"Redis keys error: {e}")
        
        import fnmatch
        return [k for k in self._fallback_storage.keys() if fnmatch.fnmatch(k, pattern)]
    
    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        """Получение элементов списка"""
        client = await self._get_client()
        
        if client:
            try:
                return await client.lrange(key, start, end)
            except Exception as e:
                logger.error(f"Redis lrange error: {e}")
        
        value = self._fallback_storage.get(key, [])
        if isinstance(value, list):
            return value[start:end+1]
        return []
    
    async def lpush(self, key: str, value: str):
        """Добавление в начало списка"""
        client = await self._get_client()
        
        if client:
            try:
                return await client.lpush(key, value)
            except Exception as e:
                logger.error(f"Redis lpush error: {e}")
        
        if key not in self._fallback_storage:
            self._fallback_storage[key] = []
        
        if isinstance(self._fallback_storage[key], list):
            self._fallback_storage[key].insert(0, value)
        else:
            self._fallback_storage[key] = [value]
        
        return True
    
    async def set_metric(self, key: str, value: str, ttl: Optional[int] = None):
        """Установка метрики (алиас для set)"""
        return await self.set(key, value, ttl)
    
    async def get_metric(self, key: str) -> Optional[str]:
        """Получение метрики (алиас для get)"""
        return await self.get(key)
    
    async def close(self):
        """Закрытие соединения"""
        if self._client:
            await self._client.close()
            self._client = None
