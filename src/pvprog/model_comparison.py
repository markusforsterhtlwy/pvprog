"""Paired raw forecasts: identical geometry, issue time and observed energy."""

from .comparison import forecast_energy, timestamp


def paired_forecast(hybrid, reference):
    from .diagnostics import mean_power

    for row in hybrid.get("diagnostics", {}).get("intervals", []):
        row["geosphere_raw_forecast_power_w"] = mean_power(
            reference["intervals"], timestamp(row["start"]), timestamp(row["end"])
        )

    def compact(data):
        return {
            "radiation_calibration": data.get("radiation_calibration", {}),
            "intervals": [
                {key: row[key] for key in ("start", "end", "power_w", "energy_kwh")}
                for row in data["intervals"]
            ],
            "summary": data["summary"],
            "weather": data["weather"],
        }

    return {
        "version": 1,
        "basis": (
            "physical_calibrated_AC_same_issue_time_and_geometry"
            if any(f.get("radiation_calibration", {}).get("profiles") for f in (hybrid, reference))
            else "uncalibrated_AC_same_issue_time_and_geometry"
        ),
        "generated_at": hybrid["generated_at"],
        "hybrid": compact(hybrid),
        "geosphere": compact(reference),
    }


def daily_model_comparison(prediction, start, end, result):
    pair = prediction.get("model_comparison")
    if not pair:
        return {"status": "not_recorded"}
    try:
        energies = {
            name: forecast_energy(pair[name], start, end) for name in ("hybrid", "geosphere")
        }
        minutes = 0.0
        for segment in pair["hybrid"]["weather"].get("radiation_segments", []):
            if segment["model"] == "dwd_icon_d2":
                seconds = (
                    min(end, timestamp(segment["end"])) - max(start, timestamp(segment["start"]))
                ).total_seconds()
                minutes += max(0, seconds) / 60
        values = {
            "status": result["status"]
            if result["status"] != "ok"
            else ("ok" if minutes > 0 else "fallback"),
            "basis": pair["basis"],
            "generated_at": pair["generated_at"],
            "icon_minutes": round(minutes, 3),
            "hybrid_forecast_kwh": round(energies["hybrid"], 6),
            "geosphere_forecast_kwh": round(energies["geosphere"], 6),
        }
        if result["status"] == "ok":
            hybrid_error = result["actual_kwh"] - energies["hybrid"]
            reference_error = result["actual_kwh"] - energies["geosphere"]
            values.update(
                actual_kwh=result["actual_kwh"],
                hybrid_error_kwh=round(hybrid_error, 6),
                geosphere_error_kwh=round(reference_error, 6),
                absolute_error_improvement_kwh=round(abs(reference_error) - abs(hybrid_error), 6),
            )
        return values
    except (ValueError, KeyError, TypeError):
        return {"status": "invalid_forecast"}
