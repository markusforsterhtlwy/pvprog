"""Read an HA PVPROG archive and export quarter-hour diagnostics using only the stdlib."""

import argparse
import csv
import gzip
import json
import sqlite3
from pathlib import Path


def export(archive, output, *, array=None, format="csv"):
    records = []
    with sqlite3.connect(Path(archive).resolve().as_uri() + "?mode=ro", uri=True) as connection:
        for (blob,) in connection.execute(
            "SELECT payload_gzip FROM diagnostic_comparisons ORDER BY start, context"
        ):
            record = json.loads(gzip.decompress(blob))
            if format == "jsonl":
                records.append(record)
                continue
            row = {
                key: record.get(key)
                for key in (
                    "start",
                    "end",
                    "status",
                    "regime",
                    "forecast_power_w",
                    "raw_forecast_power_w",
                    "actual_power_w",
                    "error_w",
                    "raw_error_w",
                    "geosphere_raw_forecast_power_w",
                    "geosphere_raw_error_w",
                    "raw_absolute_error_improvement_w",
                    "calibration_factor",
                    "cloud_status",
                )
            }
            row.update(
                {"forecast_" + key: value for key, value in record.get("forecast", {}).items()}
            )
            row["actual_source"] = record.get("actual", {}).get("entity_id")
            row["coverage_percent"] = record.get("actual", {}).get("coverage_percent")
            row.update(record.get("weather", {}))
            if array is not None:
                detail = record.get("arrays", {}).get(array)
                if detail is None:
                    continue
                row["array_id"] = array
                row.update({"array_" + key: value for key, value in detail.items()})
            else:
                row["arrays_json"] = record.get("arrays", {})
            records.append(
                {
                    key: json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (dict, list))
                    else value
                    for key, value in row.items()
                }
            )
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open(
        "w", encoding="utf-8-sig" if format == "csv" else "utf-8", newline=""
    ) as handle:
        if format == "jsonl":
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        elif records:
            fields = list(dict.fromkeys(key for row in records for key in row))
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)
    return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--array",
        help="Expand one module area's geometry/radiation columns; powers remain plant-wide",
    )
    parser.add_argument("--format", choices=("csv", "jsonl"), default="csv")
    args = parser.parse_args()
    count = export(args.archive, args.output, array=args.array, format=args.format)
    print(f"Exported {count} quarters")
