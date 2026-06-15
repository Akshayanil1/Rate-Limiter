from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
import os
import logging

from .limiter import (
    get_redis,
    is_whitelisted,
    is_banned,
    sliding_window_check,
    token_bucket_check,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("rate-limit-gateway")

app = FastAPI(
    title="API Rate Limiter Gateway",
    description="Lightweight rate limiting gateway with Redis backend",
    version="1.0.0",
)

MODE = os.getenv("RATE_LIMIT_MODE", "sliding_window")


def get_identifier(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    api_key = request.headers.get("X-API-Key")
    if api_key:
        return f"apikey:{api_key}"
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path in ("/health", "/rate-limit/check", "/admin"):
        return await call_next(request)

    identifier = get_identifier(request)
    r = get_redis()

    try:
        r.ping()
    except Exception:
        return await call_next(request)

    if is_banned(r, identifier):
        return JSONResponse(
            status_code=403,
            content={"error": "Forbidden", "detail": "IP or API key is banned"},
        )

    if is_whitelisted(r, identifier):
        return await call_next(request)

    if MODE == "token_bucket":
        result = token_bucket_check(r, identifier)
    else:
        result = sliding_window_check(r, identifier)

    if not result["allowed"]:
        return JSONResponse(
            status_code=429,
            content={
                "error": "Too Many Requests",
                "detail": f"Rate limit exceeded. Max {result['limit']} requests per minute.",
                "retry_after": result.get("retry_after", 60),
            },
            headers={
                "X-RateLimit-Limit": str(result["limit"]),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Mode": MODE,
                "Retry-After": str(result.get("retry_after", 60)),
            },
        )

    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(result["limit"])
    response.headers["X-RateLimit-Remaining"] = str(result["remaining"])
    response.headers["X-RateLimit-Mode"] = MODE
    return response


@app.get("/health")
async def health():
    r = get_redis()
    try:
        r.ping()
        return {"status": "healthy", "redis": "connected", "mode": MODE}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "redis": "disconnected"})


@app.get("/rate-limit/check")
async def check_rate_limit(request: Request):
    identifier = get_identifier(request)
    r = get_redis()

    try:
        r.ping()
    except Exception:
        raise HTTPException(status_code=503, detail="Redis unavailable")

    if is_banned(r, identifier):
        return {"identifier": identifier, "status": "banned"}
    if is_whitelisted(r, identifier):
        return {"identifier": identifier, "status": "whitelisted", "unlimited": True}

    if MODE == "token_bucket":
        result = token_bucket_check(r, identifier)
    else:
        result = sliding_window_check(r, identifier)

    return {"identifier": identifier, "status": "allowed" if result["allowed"] else "limited", **result}


from .admin import router as admin_router
app.include_router(admin_router)
