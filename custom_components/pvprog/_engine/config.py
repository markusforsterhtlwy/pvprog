"""Strict, versioned JSON configuration. Azimuths are clockwise from north."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Number = Annotated[float, Field(strict=True)]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
RadiationModel = Literal["geosphere_seamless", "dwd_icon_d2"]
ReleaseMinutes = Annotated[float, Field(strict=True, ge=0, le=60)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class HorizonPoint(Model):
    azimuth_deg: Number = Field(ge=0, lt=360)
    elevation_deg: Number = Field(ge=0, le=90)


class Site(Model):
    name: str = Field(min_length=1, max_length=100)
    latitude: Number = Field(ge=-90, le=90)
    longitude: Number = Field(ge=-180, le=180)
    elevation_m: Number = Field(ge=-500, le=9000)
    timezone: Literal["Europe/Vienna"] = "Europe/Vienna"
    albedo: Number = Field(default=0.2, ge=0, le=1)


class Inverter(Model):
    id: Identifier
    ac_power_w: Number = Field(gt=0, le=1e9)
    efficiency: Number = Field(default=0.96, gt=0, le=1)
    startup_dc_w: Number = Field(default=0, ge=0)
    ac_limit_w: Number | None = Field(default=None, ge=0)


class Array(Model):
    id: Identifier
    inverter_id: Identifier
    peak_power_kwp: Number = Field(gt=0, le=1e6)
    tilt_deg: Number = Field(ge=0, le=90)
    azimuth_deg: Number = Field(ge=0, lt=360)
    height_above_ground_m: Number = Field(default=8, ge=0, le=500)
    latitude: Number | None = Field(default=None, ge=-90, le=90)
    longitude: Number | None = Field(default=None, ge=-180, le=180)
    temperature_coefficient_per_k: Number = Field(default=-0.0035, ge=-0.02, le=0)
    loss_fraction: Number = Field(default=0.08, ge=0, lt=1)
    # Faiman coefficients for an open/rear-ventilated installation; configurable.
    temperature_u0: Number = Field(default=25, gt=0)
    temperature_u1: Number = Field(default=6.84, ge=0)
    manual_horizon: tuple[HorizonPoint, ...] = ()

    @model_validator(mode="after")
    def unique_horizon(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Flächenposition benötigt Breiten- und Längengrad zusammen")
        angles = [p.azimuth_deg for p in self.manual_horizon]
        if len(angles) != len(set(angles)):
            raise ValueError("Manueller Horizont enthält doppelte Azimute")
        return self


class VoibosSettings(Model):
    profile: Literal["combined", "terrain", "surface"] = "combined"
    retry_hours: int = Field(default=24, ge=1, le=168, strict=True)


class HorizonSettings(Model):
    source: Literal["voibos", "pvgis", "flat"] = "voibos"
    cache_days: int = Field(default=365, ge=1, le=3650, strict=True)
    voibos: VoibosSettings = VoibosSettings()


class RadiationProfile(Model):
    beam_gain: Number = Field(default=1, ge=0.6, le=1.5)
    diffuse_gain_diffuse_rich: Number = Field(default=1, ge=0.3, le=1.3)
    release_minutes: dict[Identifier, ReleaseMinutes] = Field(default_factory=dict)


class RadiationCalibration(Model):
    """Physical DC parameters scoped to this plant, keyed by actual radiation source."""

    enabled: bool = False
    profiles: dict[RadiationModel, RadiationProfile] = Field(default_factory=dict)


class Config(Model):
    schema_version: Literal[1] = 1
    forecast_days: int = Field(default=7, ge=1, le=7, strict=True)
    weather_mode: Literal["geosphere", "icon_d2_hybrid"] = "geosphere"
    compare_weather_models: bool = True
    site: Site
    inverters: tuple[Inverter, ...] = Field(min_length=1)
    arrays: tuple[Array, ...] = Field(min_length=1)
    horizon: HorizonSettings = HorizonSettings()
    radiation_calibration: RadiationCalibration = RadiationCalibration()

    @model_validator(mode="after")
    def consistent_ids(self):
        inverter_ids = [i.id for i in self.inverters]
        array_ids = [a.id for a in self.arrays]
        if len(inverter_ids) != len(set(inverter_ids)):
            raise ValueError("Wechselrichter-IDs müssen eindeutig sein")
        if len(array_ids) != len(set(array_ids)):
            raise ValueError("Modulflächen-IDs müssen eindeutig sein")
        if {a.inverter_id for a in self.arrays} != set(inverter_ids):
            raise ValueError(
                "Jede Fläche benötigt einen bekannten, jeder Wechselrichter eine Fläche"
            )
        for profile in self.radiation_calibration.profiles.values():
            if set(profile.release_minutes) - set(array_ids):
                raise ValueError("Standortkalibrierung enthält unbekannte Modulflächen")
        return self


def load_config(path: Path) -> Config:
    return Config.model_validate_json(path.read_text(encoding="utf-8-sig"))
