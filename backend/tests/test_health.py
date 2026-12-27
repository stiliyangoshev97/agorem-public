"""The liveness endpoint, endpoint-level over the real app (httpx + ASGITransport).

`/api/health` must answer both GET and HEAD: a free HEAD-only uptime pinger (e.g. UptimeRobot's free
tier) uses HEAD to keep a free Render instance awake, and FastAPI's `@app.get` returns 405 on HEAD, so
the route is registered for both methods. It never touches the database (liveness, not readiness).
"""

from __future__ import annotations


class TestHealth:
    async def test_get_returns_ok(self, client):
        response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    async def test_head_is_allowed(self, client):
        response = await client.head("/api/health")
        assert response.status_code == 200

    async def test_head_on_ready_still_405(self, client):
        # readiness stays GET-only (it hits the DB); only liveness is the keep-alive target
        response = await client.head("/api/ready")
        assert response.status_code == 405
