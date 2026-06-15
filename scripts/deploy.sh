#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[deploy]${NC} $*"; }
warn() { echo -e "${YELLOW}[deploy]${NC} $*"; }
err()  { echo -e "${RED}[deploy]${NC} $*" >&2; }

check_deps() {
    for cmd in docker docker-compose; do
        if ! command -v "$cmd" &>/dev/null; then
            err "Missing: $cmd"
            exit 1
        fi
    done
    log "Dependencies verified"
}

setup_env() {
    if [[ ! -f .env ]]; then
        cat > .env <<EOF
RATE_LIMIT_RPM=60
RATE_LIMIT_MODE=sliding_window
REDIS_URL=redis://redis:6379/0
EOF
        log "Created .env with defaults"
    fi
}

start_services() {
    log "Building and starting services..."
    docker-compose down --remove-orphans 2>/dev/null || true
    docker-compose up -d --build
    log "Services started"
}

wait_for_healthy() {
    log "Waiting for gateway..."
    local max_wait=30 elapsed=0
    while [[ $elapsed -lt $max_wait ]]; do
        if curl -sf http://localhost/health > /dev/null 2>&1; then
            log "Gateway is healthy"
            return 0
        fi
        sleep 2
        elapsed=$((elapsed + 2))
        echo -n "."
    done
    err "Gateway did not start in time"
    docker-compose logs
    return 1
}

test_rate_limit() {
    log "Testing rate limit..."
    echo "  Single request:"
    curl -sf http://localhost/rate-limit/check | python3 -m json.tool 2>/dev/null || true
    echo ""
    log "Sending 5 rapid requests:"
    for i in $(seq 1 5); do
        status=$(curl -s -o /dev/null -w "%{http_code}" http://localhost/)
        echo "  Request $i: HTTP $status"
    done
}

ban_ip() {
    local ip="${1:?Usage: deploy.sh ban <ip>}"
    curl -sf -X POST http://localhost/admin/ban \
        -H "Content-Type: application/json" \
        -d "{\"identifier\":\"$ip\",\"reason\":\"manual ban\"}" | python3 -m json.tool
}

whitelist_ip() {
    local ip="${1:?Usage: deploy.sh whitelist <ip>}"
    curl -sf -X POST http://localhost/admin/whitelist \
        -H "Content-Type: application/json" \
        -d "{\"identifier\":\"$ip\"}" | python3 -m json.tool
}

show_status() {
    docker-compose ps
    echo ""
    log "Endpoints:"
    echo "  Check limit:  http://localhost/rate-limit/check"
    echo "  Admin stats:  http://localhost/admin/stats"
    echo "  Admin bans:   http://localhost/admin/bans"
    echo ""
    log "Config:"
    grep -E "RATE_LIMIT" .env
}

usage() {
    echo "Usage: $0 {start|stop|restart|status|test|ban <ip>|whitelist <ip>}"
}

case "${1:-start}" in
    start)
        check_deps; setup_env; start_services; wait_for_healthy; test_rate_limit; show_status
        ;;
    stop)    docker-compose down && log "Stopped" ;;
    restart) docker-compose down; docker-compose up -d --build; wait_for_healthy; show_status ;;
    status)  show_status ;;
    test)    test_rate_limit ;;
    ban)     ban_ip "${2:-}" ;;
    whitelist) whitelist_ip "${2:-}" ;;
    logs)    docker-compose logs -f "${2:-}" ;;
    *)       usage; exit 1 ;;
esac
