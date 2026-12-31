import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import load_config
from .demo import demo_forecast
from .service import build_forecast, serve
from .storage import write_json


def main(argv=None) -> int:
    # Windows consoles and redirected JSON must use the same UTF-8 encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="PVPROG – lokale PV-Grundprognose")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "forecast", "serve", "horizon"):
        command = sub.add_parser(name)
        command.add_argument("--config", type=Path, required=True)
        if name != "validate":
            command.add_argument("--data-dir", type=Path, default=Path("data"))
        if name == "forecast":
            command.add_argument("--output", type=Path)
            command.add_argument("--demo", action="store_true", help="Synthetisches Offline-Wetter")
            command.add_argument("--start", help="ISO-Zeitpunkt mit Zeitzone, nur für --demo")
        if name == "serve":
            command.add_argument("--host", default="127.0.0.1")
            command.add_argument("--port", type=int, default=8765)
            command.add_argument("--refresh-seconds", type=int, default=900)
        if name == "horizon":
            command.add_argument("--output", type=Path, default=Path("data/horizon.json"))
            command.add_argument(
                "--offline", action="store_true", help="Nur vorhandene Voibos-Profile verwenden"
            )
            command.add_argument("--force", action="store_true", help="Voibos-Profile neu abrufen")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        config = load_config(args.config)
        if args.command == "validate":
            print(
                f"Konfiguration gültig: {len(config.arrays)} Flächen, "
                f"{len(config.inverters)} Wechselrichter"
            )
            return 0
        if args.command == "serve":
            if not 300 <= args.refresh_seconds <= 900:
                parser.error("--refresh-seconds muss zwischen 300 und 900 liegen")
            if not 0 <= args.port <= 65535:
                parser.error("--port muss zwischen 0 und 65535 liegen")
            serve(
                config,
                args.data_dir,
                host=args.host,
                port=args.port,
                refresh_seconds=args.refresh_seconds,
            )
            return 0
        if args.command == "horizon":
            from .voibos import load_voibos_horizons

            if config.horizon.source != "voibos":
                parser.error("horizon benötigt horizon.source=voibos")
            if args.offline and args.force:
                parser.error("--offline und --force können nicht kombiniert werden")
            profiles, metadata = load_voibos_horizons(
                config, args.data_dir, offline=args.offline, force=args.force
            )
            write_json(
                args.output,
                {
                    "schema_version": 1,
                    "metadata": metadata,
                    "profiles": {
                        key: [point.model_dump() for point in profile]
                        for key, profile in profiles.items()
                    },
                },
            )
            print(f"Voibos-Horizonte geschrieben: {args.output}")
            return 0
        if args.start and not args.demo:
            parser.error("--start ist nur zusammen mit --demo erlaubt")
        if args.demo:
            start = args.start or datetime.now(timezone.utc).replace(second=0, microsecond=0)
            result = demo_forecast(config, start)
        else:
            result = build_forecast(config, args.data_dir)
        if args.output:
            write_json(args.output, result)
            print(f"Prognose geschrieben: {args.output}")
        else:
            print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as error:
        logging.error("%s", error)
        return 1
