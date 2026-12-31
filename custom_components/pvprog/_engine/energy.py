"""Convert interval energy to HA's hourly Wh contract without gaps or double counting."""

from datetime import datetime, timedelta, timezone


def hourly_forecast(data):
    today = data.get("today_intervals", [])
    cutoff = datetime.fromisoformat(today[-1]["end"]).astimezone(timezone.utc) if today else None
    limit = datetime.fromisoformat(
        data.get("forecast_end", data["intervals"][-1]["end"])
    ).astimezone(timezone.utc)
    hours = {}
    for rows, full_day in ((today, True), (data["intervals"], False)):
        for row in rows:
            start = datetime.fromisoformat(row["start"]).astimezone(timezone.utc)
            end = datetime.fromisoformat(row["end"]).astimezone(timezone.utc)
            duration = (end - start).total_seconds()
            right = min(end, limit)
            left = max(start, cutoff) if cutoff is not None and not full_day else start
            if duration <= 0:
                raise ValueError("Invalid forecast interval")
            while left < right:
                hour = left.replace(minute=0, second=0, microsecond=0)
                stop = min(right, hour + timedelta(hours=1))
                key = hour.isoformat()
                hours[key] = hours.get(key, 0) + (
                    row["energy_kwh"] * 1000 * (stop - left).total_seconds() / duration
                )
                left = stop
    return {"wh_hours": {key: round(hours[key], 6) for key in sorted(hours)}}
