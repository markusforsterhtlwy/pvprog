"""Source-specific DC calibration; measured weather inputs remain unmodified."""

import hashlib
import json

import numpy as np

from .config import RadiationCalibration
from .weather import ICON_MODEL, MODEL


def calibration_factors(settings, models, array_id, ghi, dhi):
    """Resolve every minute, including ICON holes and the end of its coverage."""
    beam, diffuse, delay = (np.ones(len(models)), np.ones(len(models)), np.zeros(len(models)))
    if settings.enabled:
        cloud = np.clip(
            (np.divide(dhi, ghi, out=np.ones(len(ghi)), where=ghi > 0) - 0.3) / 0.5, 0, 1
        )
        for model, profile in settings.profiles.items():
            mask = models == model
            beam[mask] = profile.beam_gain
            diffuse[mask] = 1 + (profile.diffuse_gain_diffuse_rich - 1) * cloud[mask]
            delay[mask] = profile.release_minutes.get(array_id, 0)
    return beam, diffuse, delay


def released_sun(visible, delays, *, history=0):
    """Continuous geometric visibility, independent of weather model transitions."""
    ix = np.arange(len(visible))
    age = ix - np.maximum.accumulate(np.where(~visible, ix, -1)) - 0.5
    return visible[history:] & (age[history:] > delays)


def preset_signature(config):
    """Ignore labels/IDs; bind the optional reference preset to its measured plant."""

    def stable(value):
        # HA converts percent inputs to fractions; ignore float roundoff only.
        if isinstance(value, float):
            return round(value, 10)
        if isinstance(value, dict):
            return {key: stable(item) for key, item in value.items()}
        if isinstance(value, list):
            return [stable(item) for item in value]
        return value

    site = config.site.model_dump(mode="json")
    site.pop("name")
    arrays = []
    for array in config.arrays:
        row = array.model_dump(mode="json")
        row.pop("id")
        inverter = next(i for i in config.inverters if i.id == row.pop("inverter_id"))
        row["inverter"] = inverter.model_dump(mode="json", exclude={"id"})
        arrays.append(row)
    physical = {
        "site": site,
        "arrays": sorted(arrays, key=lambda row: json.dumps(row, sort_keys=True)),
        "horizon_source": config.horizon.source,
        "horizon_profile": config.horizon.voibos.profile,
    }
    return hashlib.sha256(json.dumps(stable(physical), sort_keys=True).encode()).hexdigest()


# Only a fingerprint is bundled; coordinates and names are not global defaults.
REFERENCE_2026_SIGNATURE = "3a8c88f2e6ac513490183502450a4999d21963ad1e0cf10d22f4cedfe0438688"


def reference_preset(config):
    """Offer the analysed values only for the matching site and physical plant.

    This is an explicit UI default, never an automatic runtime override.
    Different sites start disabled and neutral.
    """
    if preset_signature(config) != REFERENCE_2026_SIGNATURE:
        return RadiationCalibration()
    values = {
        MODEL: (1.0102680227156133, 0.6823739615987117, 29.23630659979275, 15.225565373060046),
        ICON_MODEL: (1.057729673027772, 0.8842718401914362, 29.481461376349895, 15.39369890986229),
    }
    return RadiationCalibration.model_validate(
        {
            "enabled": True,
            "profiles": {
                model: {
                    "beam_gain": beam,
                    "diffuse_gain_diffuse_rich": diffuse,
                    "release_minutes": {
                        a.id: first if a.peak_power_kwp == 7.4 else second for a in config.arrays
                    },
                }
                for model, (beam, diffuse, first, second) in values.items()
            },
        }
    )
