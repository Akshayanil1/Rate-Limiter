import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient


@pytest.fixture
def mock_redis():
    mock = MagicMock()
    mock.ping.return_value = True
    mock.smembers.return_value = set()
    mock.exists.return_value = 0
    mock.get.return_value = None
    pipe = MagicMock()
    pipe.zremrangebyscore.return_value = pipe
    pipe.zadd.return_value = pipe
    pipe.zcard.return_value = 0
    pipe.expire.return_value = pipe
    pipe.execute.return_value = [0, 1, 0, True]
    mock.pipeline.return_value = pipe
    return mock


@pytest.fixture
def client(mock_redis):
    with patch("gateway.limiter.get_redis", return_value=mock_redis):
        with patch("gateway.main.get_redis", return_value=mock_redis):
            from gateway.main import app
            yield TestClient(app)


def test_health(client, mock_redis):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["redis"] == "connected"


def test_rate_limit_check(client, mock_redis):
    response = client.get("/rate-limit/check")
    assert response.status_code == 200
    data = response.json()
    assert "identifier" in data
    assert "status" in data


def test_banned_ip_returns_403(client, mock_redis):
    mock_redis.exists.return_value = 1
    response = client.get("/test")
    assert response.status_code == 403
    data = response.json()
    assert "Forbidden" in data["error"]


def test_whitelisted_ip_bypasses(client, mock_redis):
    mock_redis.smembers.return_value = {"127.0.0.1"}
    response = client.get("/test")
    assert response.status_code == 200


def test_admin_ban(client, mock_redis):
    response = client.post(
        "/admin/ban",
        json={"identifier": "10.0.0.1", "reason": "test ban"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "banned"


def test_admin_whitelist(client, mock_redis):
    response = client.post(
        "/admin/whitelist",
        json={"identifier": "10.0.0.2"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "whitelisted"


def test_admin_stats(client, mock_redis):
    mock_redis.keys.return_value = ["ratelimit:ban:10.0.0.1"]
    mock_redis.smembers.return_value = {"10.0.0.2"}
    response = client.get("/admin/stats")
    assert response.status_code == 200
    data = response.json()
    assert "banned_count" in data
    assert "whitelisted_count" in data
