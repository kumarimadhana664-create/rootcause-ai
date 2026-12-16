"""Security tests (GET-only enforcement, secret masking) and FastAPI endpoint tests."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import settings_manager
from backend.main import app
from backend.monitoring.prometheus_client import ReadOnlyPrometheusClient, ReadOnlyViolationError


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
def test_prometheus_client_blocks_all_non_get_methods(method: str) -> None:
    client = ReadOnlyPrometheusClient()
    with pytest.raises(ReadOnlyViolationError):
        client.execute_request(method, "http://localhost:9090/api/v1/query", params={"query": "up"})


def test_prometheus_client_executes_get_only() -> None:
    seen_methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_methods.append(request.method)
        if request.url.path.endswith("/status/runtimeinfo"):
            return httpx.Response(200, json={"status": "success"})
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"result": [{"value": [1700000000, "42.5"]}]},
            },
        )

    client = ReadOnlyPrometheusClient(transport=httpx.MockTransport(handler))
    ok, msg = client.check_health(base_url="http://prom.internal:9090")
    assert ok is True
    assert "GET-only" in msg
    val = client.query_instant("up", base_url="http://prom.internal:9090")
    assert val == 42.5
    assert seen_methods == ["GET", "GET"]


def test_read_only_mode_cannot_be_disabled_and_api_key_is_masked() -> None:
    updated = settings_manager.update(
        {
            "read_only_mode": False,
            "llm_api_key": "sk-super-secret-token-123",
        }
    )
    assert updated.read_only_mode is True
    masked = updated.masked_dict()
    assert masked["llm_api_key"] == "********"
    assert masked["has_api_key"] is True


def test_fastapi_endpoints_end_to_end() -> None:
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["read_only"]["read_only_enforced"] is True

        # Trigger flagship scenario via API
        sc_resp = client.post("/api/v1/simulator/scenario", json={"scenario": "db_connection_exhaustion"})
        assert sc_resp.status_code == 200

        run_resp = client.post("/api/v1/workflows/run", json={"scenario": "db_connection_exhaustion"})
        assert run_resp.status_code == 200
        payload = run_resp.json()
        assert payload["status"] == "incident_created"
        inc_id = payload["incident"]["incident_id"]

        inc_list = client.get("/api/v1/incidents")
        assert inc_list.status_code == 200
        assert any(i["incident_id"] == inc_id for i in inc_list.json())

        pdf_resp = client.get(f"/api/v1/incidents/{inc_id}/report.pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")

        csv_resp = client.get("/api/v1/incidents/export.csv")
        assert csv_resp.status_code == 200
        assert inc_id in csv_resp.text

        # Settings API must mask keys
        client.put("/api/v1/settings", json={"llm_api_key": "secret-key-xyz"})
        settings_resp = client.get("/api/v1/settings")
        assert settings_resp.status_code == 200
        assert "secret-key-xyz" not in settings_resp.text
        assert settings_resp.json()["llm_api_key"] == "********"
