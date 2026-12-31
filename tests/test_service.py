import json
import threading
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from pvprog.service import ForecastState, make_server


def snapshot(now):
    return {
        "status": "ok",
        "timezone": "Europe/Vienna",
        "generated_at": now.isoformat(),
        "forecast_start": now.isoformat(),
        "forecast_end": (now + timedelta(hours=48)).isoformat(),
        "weather": {"fetched_at": now.isoformat()},
        "horizon": {},
        "warnings": [],
        "summary": {"forecast_power_w": 123},
    }


def test_failure_retains_recent_snapshot_but_expires_it():
    now = datetime.now(timezone.utc)
    state = ForecastState()
    assert state.response(now=now)[0] == 503
    state.refresh(lambda: snapshot(now))
    assert state.response(now=now)[1]["status"] == "ok"

    def offline():
        raise RuntimeError("network offline")

    assert not state.refresh(offline)
    code, data = state.response(now=now + timedelta(minutes=10))
    assert code == 200 and data["status"] == "degraded"
    assert len(data["warnings"]) == 1
    assert state.forecast["warnings"] == []
    assert state.response(now=now + timedelta(minutes=31))[0] == 503
    assert state.response(now=now - timedelta(minutes=5))[0] == 503
    state.refresh(lambda: snapshot(now + timedelta(minutes=15)))
    assert state.response(now=now + timedelta(minutes=16))[1]["status"] == "ok"


def test_http_api_success_unknown_path_and_unavailability():
    state = ForecastState()
    server = make_server(state, "127.0.0.1", 0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with pytest.raises(HTTPError) as failed:
            urlopen(base + "/forecast", timeout=5)
        assert failed.value.code == 503
        state.refresh(lambda: snapshot(datetime.now(timezone.utc)))
        with urlopen(base + "/forecast", timeout=5) as response:
            assert response.headers["Cache-Control"] == "no-store"
            assert json.load(response)["summary"]["forecast_power_w"] == 123
        with urlopen(base + "/health", timeout=5) as response:
            assert json.load(response)["status"] == "ok"
        with pytest.raises(HTTPError) as unknown:
            urlopen(base + "/missing", timeout=5)
        assert unknown.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_yesterdays_today_sensor_is_not_served_after_local_midnight():
    now = datetime(2026, 6, 21, 21, 59, tzinfo=timezone.utc)
    state = ForecastState()
    state.refresh(lambda: snapshot(now))
    code, payload = state.response(now=now + timedelta(minutes=2))
    assert code == 503
    assert "Kalendertag" in payload["reason"]
