from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from .limiter import get_redis

router = APIRouter(prefix="/admin", tags=["admin"])


class IPAction(BaseModel):
    identifier: str
    reason: Optional[str] = None


class SetLimit(BaseModel):
    identifier: str
    limit: int


@router.post("/ban")
async def ban_ip(action: IPAction):
    r = get_redis()
    r.set(f"ratelimit:ban:{action.identifier}", action.reason or "banned")
    return {"status": "banned", "identifier": action.identifier}


@router.delete("/ban/{identifier}")
async def unban_ip(identifier: str):
    r = get_redis()
    r.delete(f"ratelimit:ban:{identifier}")
    return {"status": "unbanned", "identifier": identifier}


@router.get("/bans")
async def list_bans():
    r = get_redis()
    keys = r.keys("ratelimit:ban:*")
    bans = []
    for key in keys:
        identifier = key.replace("ratelimit:ban:", "")
        reason = r.get(key)
        bans.append({"identifier": identifier, "reason": reason})
    return {"bans": bans, "count": len(bans)}


@router.post("/whitelist")
async def whitelist_ip(action: IPAction):
    r = get_redis()
    r.sadd("ratelimit:whitelist", action.identifier)
    return {"status": "whitelisted", "identifier": action.identifier}


@router.delete("/whitelist/{identifier}")
async def remove_whitelist(identifier: str):
    r = get_redis()
    r.srem("ratelimit:whitelist", identifier)
    return {"status": "removed", "identifier": identifier}


@router.get("/whitelist")
async def list_whitelist():
    r = get_redis()
    members = r.smembers("ratelimit:whitelist")
    return {"whitelisted": list(members), "count": len(members)}


@router.post("/limit")
async def set_custom_limit(action: SetLimit):
    r = get_redis()
    r.set(f"ratelimit:limit:{action.identifier}", action.limit)
    return {"status": "updated", "identifier": action.identifier, "limit": action.limit}


@router.delete("/limit/{identifier}")
async def remove_custom_limit(identifier: str):
    r = get_redis()
    r.delete(f"ratelimit:limit:{identifier}")
    return {"status": "removed", "identifier": identifier}


@router.post("/reset/{identifier}")
async def reset_client(identifier: str):
    r = get_redis()
    r.delete(f"ratelimit:{identifier}")
    r.delete(f"bucket:{identifier}")
    return {"status": "reset", "identifier": identifier}


@router.get("/stats")
async def admin_stats():
    r = get_redis()
    bans = r.keys("ratelimit:ban:*")
    whitelist = r.smembers("ratelimit:whitelist")
    limits = r.keys("ratelimit:limit:*")
    return {
        "banned_count": len(bans),
        "whitelisted_count": len(whitelist),
        "custom_limits_count": len(limits),
    }
