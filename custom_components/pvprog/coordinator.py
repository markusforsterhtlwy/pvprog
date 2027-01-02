"""One forecast refresh for all sensors; blocking I/O stays in the executor."""

import logging
import sqlite3
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Lock
from uuid import UUID
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ._engine.archive import ForecastArchive
from ._engine.calibration import CalibrationSettings, apply_calibration, fit_calibration
from ._engine.comparison import ComparisonSettings
from ._engine.config import Config
from .actuals import capture_actuals
from .const import DEFAULT_REFRESH_MINUTES, DOMAIN, VERSION

LOGGER = logging.getLogger(__name__)


class PVProgCoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        settings = entry.options or entry.data
        self.plant = Config.model_validate(settings["plant"])
        self.labels = settings.get("labels", {"arrays": {}, "inverters": {}})
        # HA protects ConfigEntry.data/options with MappingProxyType. Convert
        # the outer mapping before copying its nested JSON configuration.
        self.configuration = deepcopy(dict(settings))
        self.configuration["plant"] = self.plant.model_dump(mode="json")
        self.actual_sensors = settings.get("actual_sensors", {})
        self.entry_id = entry.entry_id
        self.entry = entry
        plant_id = UUID(settings["plant_id"]).hex
        self.data_dir = Path(hass.config.path(".storage", DOMAIN, plant_id))
        archive_settings = settings.get("archive", {})
        self.configuration["archive"] = {
            "enabled": archive_settings.get("enabled", True),
            "retention_days": archive_settings.get("retention_days", 90),
        }
        self.configuration["actual_sensors"] = deepcopy(self.actual_sensors)
        self.comparison_settings = ComparisonSettings.model_validate(settings.get("comparison", {}))
        self.configuration["comparison"] = self.comparison_settings.model_dump(mode="json")
        self.calibration_settings = CalibrationSettings.model_validate(
            settings.get("calibration", {})
        )
        self.configuration["calibration"] = self.calibration_settings.model_dump(mode="json")
        self.diagnostics_enabled = bool(settings.get("diagnostics", {}).get("enabled", False))
        self.configuration["diagnostics"] = {"enabled": self.diagnostics_enabled}
        self.archive = (
            ForecastArchive(
                self.data_dir / "archive.sqlite3", archive_settings.get("retention_days", 90)
            )
            if archive_settings.get("enabled", True)
            else None
        )
        self.actuals_archive_error = None
        self.comparison_data = None
        self.comparison_error = None
        self._comparison_updated = None
        self._comparison_running = False
        self.diagnostic_data = None
        self.diagnostic_error = None
        self._diagnostic_updated = None
        self._diagnostic_running = False
        self._worker_lock = Lock()
        self._force_horizon = False
        self._maintenance_task = None
        self._stopping = Event()
        yesterday = (
            datetime.now(timezone.utc).astimezone(ZoneInfo(self.plant.site.timezone)).date()
            - timedelta(days=1)
        ).isoformat()
        self.comparison_data = {
            "yesterday": {
                "date": yesterday,
                "status": "pending" if self.archive else "archive_disabled",
            },
            "days": [],
        }
        self.diagnostic_data = {
            "status": self._diagnostic_inactive_status() or "waiting",
            "groups": {},
        }
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=settings.get("refresh_minutes", DEFAULT_REFRESH_MINUTES)
            ),
        )

    def _compute(self):
        # Importing scientific libraries may read files; do this in the worker too.
        from ._engine.forecast import build_forecast
        from ._engine.voibos import load_voibos_horizons

        with self._worker_lock:
            if self._force_horizon:
                self._force_horizon = False
                load_voibos_horizons(self.plant, self.data_dir, force=True)
            data = (
                build_forecast(self.plant, self.data_dir, diagnostics=True)
                if self.diagnostics_enabled and self.archive
                else build_forecast(self.plant, self.data_dir)
            )
            calibration = self._calibrate(data)
            data = apply_calibration(data, self.plant, calibration)
            from ._engine.engine import summarize

            data["scopes"] = {"arrays": {}, "inverters": {}}
            for group, members in (
                ("arrays", self.plant.arrays),
                ("inverters", self.plant.inverters),
            ):
                for member in members:
                    rows = [
                        {
                            "start": row["start"],
                            "end": row["end"],
                            "power_w": row[group][member.id]["ac_power_w"],
                        }
                        for row in data["intervals"]
                    ]
                    today = [
                        {
                            "start": row["start"],
                            "end": row["end"],
                            "power_w": row[group][member.id]["ac_power_w"],
                        }
                        for row in data.get("today_intervals", [])
                    ]
                    data["scopes"][group][member.id] = summarize(
                        rows, data["forecast_start"], data["timezone"], today
                    )
            from ._engine.storage import write_json

            write_json(self.data_dir / "forecast.json", data)
            data["actual_sensors"] = self.actual_sensors
            if self.archive:
                try:
                    data["archive"] = self.archive.save_forecast(data, self.configuration, VERSION)
                except (OSError, sqlite3.Error, ValueError) as error:
                    LOGGER.exception("Prognosearchiv konnte nicht geschrieben werden")
                    data["archive"] = {"status": "error", "error": str(error)}
            else:
                data["archive"] = {"status": "disabled"}
            return data

    def _calibrate(self, data):
        settings = self.calibration_settings
        if not settings.enabled:
            return fit_calibration([], settings, status="disabled")
        if self.archive is None:
            return fit_calibration([], settings, status="archive_disabled")
        try:
            if self.comparison_error:
                return fit_calibration(
                    [],
                    settings,
                    status="archive_error",
                    diagnostics={"error": self.comparison_error},
                )
            samples, diagnostics = self.archive.calibration_samples(
                self.plant, self.actual_sensors, settings, data["weather"].get("model")
            )
            return fit_calibration(samples, settings, diagnostics=diagnostics)
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as error:
            LOGGER.exception("Kalibrierung konnte nicht berechnet werden")
            return fit_calibration(
                [], settings, status="archive_error", diagnostics={"error": str(error)}
            )

    def async_start_maintenance(self):
        """One lifecycle-managed background job; never hold integration startup open."""
        if self._stopping.is_set() or (
            self._maintenance_task is not None and not self._maintenance_task.done()
        ):
            return
        self._maintenance_task = self.entry.async_create_background_task(
            self.hass, self.async_record_actuals(), "PVPROG archive analysis"
        )

    def async_stop_maintenance(self):
        self._stopping.set()

    async def async_record_actuals(self, *, refresh=True):
        if self.archive:
            observations = capture_actuals(self.hass, self.actual_sensors)
            if observations:
                try:
                    await self.hass.async_add_executor_job(self.archive.save_actuals, observations)
                    self.actuals_archive_error = None
                except (OSError, sqlite3.Error, ValueError) as error:
                    LOGGER.exception("Ist-Werte konnten nicht archiviert werden")
                    self.actuals_archive_error = str(error)
        if refresh and not self._stopping.is_set():
            await self.async_refresh_comparisons()
            await self.async_refresh_diagnostics()

    def _diagnostic_inactive_status(self):
        return (
            "disabled"
            if not self.diagnostics_enabled
            else "archive_disabled"
            if self.archive is None
            else "no_power_sensor"
            if not self.actual_sensors.get("power")
            else None
        )

    def _diagnose(self, now):
        from ._engine.diagnostics import compare_archive

        return compare_archive(
            self.archive,
            self.plant,
            self.actual_sensors["power"],
            now=now,
            max_seconds=3.0,
            stop_event=self._stopping,
        )

    async def async_refresh_diagnostics(self):
        now = datetime.now(timezone.utc)
        boundary = now - timedelta(minutes=5)
        expected = boundary.replace(minute=boundary.minute // 15 * 15, second=0, microsecond=0)
        inactive = self._diagnostic_inactive_status()
        if self._diagnostic_running:
            return
        if (
            self._diagnostic_updated
            and now - self._diagnostic_updated < timedelta(minutes=15)
            and (inactive or self.diagnostic_data.get("period_end") == expected.isoformat())
            and self.diagnostic_data.get("analysis_complete", True)
        ):
            return
        self._diagnostic_running = True
        try:
            self.diagnostic_data = (
                {"status": inactive, "groups": {}}
                if inactive
                else await self.hass.async_add_executor_job(self._diagnose, now)
            )
            self.diagnostic_error = None
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as error:
            LOGGER.exception("Strahlungsdiagnose konnte nicht ausgewertet werden")
            self.diagnostic_error = str(error)
            self.diagnostic_data = {"status": "archive_error", "groups": {}}
        finally:
            self._diagnostic_updated = now
            self._diagnostic_running = False
        if self.data is not None:
            self.async_update_listeners()

    def _compare(self, now):
        return self.archive.compare_days(
            self.plant.site.timezone, now=now, settings=self.comparison_settings
        )

    async def async_refresh_comparisons(self):
        now = datetime.now(timezone.utc)
        yesterday = (
            now.astimezone(ZoneInfo(self.plant.site.timezone)).date() - timedelta(days=1)
        ).isoformat()
        if self._comparison_running:
            return
        if (
            self._comparison_updated
            and now - self._comparison_updated < timedelta(minutes=15)
            and self.comparison_data["yesterday"]["date"] == yesterday
            and self.comparison_data["yesterday"]["status"] != "pending"
        ):
            return
        self._comparison_running = True
        try:
            if self.archive:
                self.comparison_data = await self.hass.async_add_executor_job(self._compare, now)
            else:
                self.comparison_data = {
                    "yesterday": {"date": yesterday, "status": "archive_disabled"},
                    "days": [],
                }
            self.comparison_error = None
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as error:
            LOGGER.exception("Tagesvergleich konnte nicht berechnet werden")
            self.comparison_error = str(error)
            self.comparison_data = {
                "yesterday": {"date": yesterday, "status": "archive_error"},
                "days": [],
            }
        finally:
            self._comparison_updated = now
            self._comparison_running = False
        if self.data is not None:
            self.async_update_listeners()

    async def _async_update_data(self):
        LOGGER.debug("PVPROG: begin current forecast (%s)", self.plant.weather_mode)
        try:
            data = await self.hass.async_add_executor_job(self._compute)
            LOGGER.debug("PVPROG: current forecast ready")
            return data
        except (OSError, ValueError, KeyError) as error:
            raise UpdateFailed(f"PVPROG forecast failed: {error}") from error

    async def async_refresh_horizon(self):
        self._force_horizon = True
        await self.async_request_refresh()
