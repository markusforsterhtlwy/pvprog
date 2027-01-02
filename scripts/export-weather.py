"""Export archived quarter-hour forecast inputs without geometry or actual sensors."""

import argparse
import csv
import gzip
import json
import sqlite3
from pathlib import Path

FIELDS = (
    "run_id",
    "archived_at",
    "integration_version",
    "generated_at",
    "fetched_at",
    "icon_fetched_at",
    "irradiance_unit",
    "cloud_unit",
    "radiation_time_basis",
    "cloud_time_basis",
    "weather_code_time_basis",
    "start",
    "end",
    "ghi",
    "dni",
    "dhi",
    "radiation_model",
    "radiation_resolution_minutes",
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "weather_code",
    "weather_condition",
    "cloud_status",
    "cloud_time",
    "cloud_field_models",
    "cloud_field_time_basis",
)


def export(archive, output, *, latest_only=False, format="csv"):
    output = Path(output)
    if output.resolve() == Path(archive).resolve():
        raise ValueError("Exportziel darf die Archivdatenbank nicht überschreiben")
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with sqlite3.connect(Path(archive).resolve().as_uri() + "?mode=ro", uri=True) as connection:
        query = "SELECT id, archived_at, payload_gzip FROM forecasts ORDER BY archived_at"
        if latest_only:
            query += " DESC LIMIT 1"
        with output.open(
            "w", encoding="utf-8-sig" if format == "csv" else "utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
            if format == "csv":
                writer.writeheader()
            for record_id, archived_at, blob in connection.execute(query):
                payload = json.loads(gzip.decompress(blob))
                data = payload["forecast"].get("weather_inputs", {})
                for interval in data.get("intervals", []):
                    row = {
                        "run_id": record_id,
                        "archived_at": archived_at,
                        "integration_version": payload.get("integration_version"),
                        "generated_at": data.get("generated_at"),
                        "fetched_at": data.get("fetched_at"),
                        "icon_fetched_at": data.get("icon_fetched_at"),
                        **{
                            field: data.get(field)
                            for field in (
                                "irradiance_unit",
                                "cloud_unit",
                                "radiation_time_basis",
                                "cloud_time_basis",
                                "weather_code_time_basis",
                            )
                        },
                        **interval,
                    }
                    if format == "jsonl":
                        handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                    else:
                        writer.writerow(
                            {
                                key: json.dumps(value, ensure_ascii=False)
                                if isinstance(value, (dict, list))
                                else value
                                for key, value in row.items()
                            }
                        )
                    count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--latest-only", action="store_true")
    parser.add_argument("--format", choices=("csv", "jsonl"), default="csv")
    args = parser.parse_args()
    count = export(args.archive, args.output, latest_only=args.latest_only, format=args.format)
    print(f"Exported {count} quarters")
