"""Periodic refresh and a read-only HTTP API for Home Assistant REST sensors."""

import copy
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .config import Config
from .engine import utc_timestamp
from .forecast import build_forecast  # noqa: F401 - compatibility for existing callers

LOGGER = logging.getLogger(__name__)


class ForecastState:
    def __init__(self, *, max_age_seconds: int = 1800):
        self.lock = threading.Lock()
        self.forecast = None
        self.last_error = None
        self.max_age_seconds = max_age_seconds

    def refresh(self, builder):
        try:
            forecast = builder()
        except Exception as error:
            # Keep the last successful snapshot, but expose degradation and age.
            LOGGER.exception("Prognoseaktualisierung fehlgeschlagen")
            with self.lock:
                self.last_error = str(error)
            return False
        with self.lock:
            self.forecast = forecast
            self.last_error = None
        return True

    def response(self, *, now=None):
        now = utc_timestamp(now or datetime.now(timezone.utc))
        with self.lock:
            forecast = copy.deepcopy(self.forecast)
            last_error = self.last_error
        if forecast is None:
            return 503, {"status": "unavailable", "reason": "Noch keine erfolgreiche Prognose"}
        age = (now - utc_timestamp(forecast["weather"]["fetched_at"])).total_seconds()
        if (
            age > self.max_age_seconds
            or age < -60
            or utc_timestamp(forecast["forecast_end"]) <= now
            or utc_timestamp(forecast["forecast_start"]) > now + timedelta(minutes=1)
        ):
            return 503, {"status": "unavailable", "reason": "Prognosedaten sind veraltet"}
        local_timezone = forecast["timezone"]
        if (
            utc_timestamp(forecast["forecast_start"]).tz_convert(local_timezone).date()
            != now.tz_convert(local_timezone).date()
        ):
            return 503, {
                "status": "unavailable",
                "reason": "Kalendertag gewechselt; neue Prognose erforderlich",
            }
        degraded = bool(last_error or forecast["horizon"].get("stale"))
        forecast["status"] = "degraded" if degraded else "ok"
        forecast["weather_age_seconds"] = max(0, round(age))
        if last_error:
            forecast["warnings"].append("Aktualisierung fehlgeschlagen; letzte gültige Prognose")
        return 200, forecast


def make_server(state: ForecastState, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path not in ("/forecast", "/health"):
                status, payload = 404, {"error": "Unbekannter Endpunkt"}
            else:
                status, payload = state.response()
                if path == "/health":
                    payload = {
                        "status": payload["status"],
                        "generated_at": payload.get("generated_at"),
                        "reason": payload.get("reason"),
                    }
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, message, *args):
            LOGGER.info(message, *args)

    return ThreadingHTTPServer((host, port), Handler)


def serve(config: Config, data_dir: Path, *, host: str, port: int, refresh_seconds: int):
    state = ForecastState()
    stop = threading.Event()
    server = make_server(state, host, port)

    def refresh_loop():
        while not stop.is_set():
            state.refresh(lambda: build_forecast(config, data_dir))
            stop.wait(refresh_seconds)

    worker = threading.Thread(target=refresh_loop, name="pvprog-refresh", daemon=True)
    worker.start()
    LOGGER.info("PVPROG hört auf http://%s:%s/forecast", host, server.server_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        worker.join(timeout=2)
