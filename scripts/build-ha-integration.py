"""Synchronize the bundled engine and build a self-contained HA custom integration ZIP."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "pvprog"
ENGINE_FILES = (
    "__init__.py",
    "archive.py",
    "calibration.py",
    "config.py",
    "comparison.py",
    "diagnostics.py",
    "engine.py",
    "energy.py",
    "forecast.py",
    "horizon.py",
    "model_comparison.py",
    "radiation_calibration.py",
    "storage.py",
    "voibos.py",
    "weather.py",
    "weather_archive.py",
)
NOTICE_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md")


def build(*, check=False, output=None, layout="manual"):
    if layout not in ("manual", "marketplace"):
        raise ValueError("Unknown package layout")
    vendor = COMPONENT / "_engine"
    for name in ENGINE_FILES:
        source = (ROOT / "src" / "pvprog" / name).read_bytes()
        target = vendor / name
        if check:
            if not target.is_file() or target.read_bytes() != source:
                raise ValueError(f"Bundled engine is out of sync: {name}")
        else:
            vendor.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source)
    for name in NOTICE_FILES:
        source = (ROOT / name).read_bytes()
        target = COMPONENT / name
        if check:
            if not target.is_file() or target.read_bytes() != source:
                raise ValueError(f"Bundled notice is out of sync: {name}")
        else:
            target.write_bytes(source)
    if output:
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for path in sorted(COMPONENT.rglob("*")):
                if (
                    not path.is_file()
                    or "__pycache__" in path.parts
                    or (
                        path.suffix not in (".py", ".json", ".md", ".txt")
                        and path.name != "LICENSE"
                    )
                ):
                    continue
                base = COMPONENT if layout == "marketplace" else ROOT
                archive.write(path, path.relative_to(base).as_posix())
        print(f"Home Assistant integration written: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--layout", choices=("manual", "marketplace"), default="manual")
    parser.add_argument("--release-tag", help="Require this tag to match manifest.json")
    args = parser.parse_args()
    if args.release_tag:
        version = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]
        if args.release_tag != version:
            parser.error(
                f"Release tag {args.release_tag} does not match manifest version {version}"
            )
    build(check=args.check, output=args.output, layout=args.layout)
