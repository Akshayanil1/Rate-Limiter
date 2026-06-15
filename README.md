# Rate Limiter & API Gateway

Lightweight rate limiting gateway with Redis sliding window and token bucket algorithms.

## Architecture

```
Client → Nginx (proxy) → Rate Limiter Gateway (FastAPI) → Redis (counters)
                              ↓
                         Upstream App
```

## Quick Start

```bash
./scripts/deploy.sh start
```

## Rate Limiting Modes

| Mode | Algorithm | Best For |
|------|-----------|----------|
| `sliding_window` | Sorted set with timestamp | Accurate per-minute limits |
| `token_bucket` | Token refill per second | Burst-tolerant traffic |

Set via `RATE_LIMIT_MODE` env var.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/rate-limit/check` | Check current rate limit status |
| POST | `/admin/ban` | Ban an IP or API key |
| DELETE | `/admin/ban/{id}` | Unban |
| GET | `/admin/bans` | List all bans |
| POST | `/admin/whitelist` | Whitelist an IP |
| DELETE | `/admin/whitelist/{id}` | Remove from whitelist |
| GET | `/admin/whitelist` | List whitelisted |
| POST | `/admin/limit` | Set custom limit for an identifier |
| POST | `/admin/reset/{id}` | Reset a client's counter |

## Configuration

```bash
RATE_LIMIT_RPM=60          # Requests per minute (default)
RATE_LIMIT_MODE=sliding_window  # or token_bucket
```

## Response Headers

```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 45
X-RateLimit-Mode: sliding_window
Retry-After: 30  (only on 429)
```

## Admin Access

Admin endpoints (`/admin/*`) are restricted to private IPs by Nginx.

```bash
# Ban an IP
./scripts/deploy.sh ban 192.168.1.100

# Whitelist an IP
./scripts/deploy.sh whitelist 10.0.0.1
```
