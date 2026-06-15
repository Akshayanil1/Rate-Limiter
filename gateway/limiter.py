import time
import redis
import os
import logging
from typing import Optional

logger = logging.getLogger("rate-limiter")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
DEFAULT_LIMIT = int(os.getenv("RATE_LIMIT_RPM", "60"))
WINDOW_SIZE = 60  # sliding window in seconds


def get_redis() -> redis.Redis:
    return redis.from_url(REDIS_URL, decode_responses=True)


def get_client_key(identifier: str) -> str:
    return f"ratelimit:{identifier}"


def is_whitelisted(r: redis.Redis, identifier: str) -> bool:
    return r.sismember("ratelimit:whitelist", identifier)


def is_banned(r: redis.Redis, identifier: str) -> bool:
    return r.exists(f"ratelimit:ban:{identifier}")


def get_limit(r: redis.Redis, identifier: str) -> int:
    custom = r.get(f"ratelimit:limit:{identifier}")
    return int(custom) if custom else DEFAULT_LIMIT


def sliding_window_check(r: redis.Redis, identifier: str) -> dict:
    key = get_client_key(identifier)
    now = time.time()
    window_start = now - WINDOW_SIZE

    pipe = pipe = r.pipeline()
    pipe.zremrangebyscore(key, 0, window_start)
    pipe.zadd(key, {str(now): now})
    pipe.zcard(key)
    pipe.expire(key, WINDOW_SIZE + 1)
    results = pipe.execute()

    request_count = results[2]
    limit = get_limit(r, identifier)
    allowed = request_count <= limit
    remaining = max(0, limit - request_count)

    return {
        "allowed": allowed,
        "limit": limit,
        "remaining": remaining,
        "count": request_count,
        "retry_after": 0 if allowed else int(WINDOW_SIZE - (now % WINDOW_SIZE)),
    }


def token_bucket_check(r: redis.Redis, identifier: str, capacity: int = 10, refill_rate: float = 1.0) -> dict:
    key = f"bucket:{identifier}"
    now = time.time()

    tokens = r.hget(key, "tokens")
    last_refill = r.hget(key, "last_refill")

    if tokens is None:
        tokens = capacity - 1
        r.hset(key, mapping={"tokens": tokens, "last_refill": now})
        r.expire(key, int(capacity / refill_rate) + 1)
        return {"allowed": True, "remaining": int(tokens), "limit": capacity}

    tokens = float(tokens)
    last_refill = float(last_refill)
    elapsed = now - last_refill
    tokens = min(capacity, tokens + elapsed * refill_rate)

    if tokens < 1:
        r.hset(key, mapping={"tokens": tokens, "last_refill": now})
        return {"allowed": False, "remaining": 0, "limit": capacity, "retry_after": int((1 - tokens) / refill_rate) + 1}

    tokens -= 1
    r.hset(key, mapping={"tokens": tokens, "last_refill": now})
    return {"allowed": True, "remaining": int(tokens), "limit": capacity}
