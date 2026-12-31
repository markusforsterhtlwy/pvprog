"""Prepare public release notes and checksums after the CI checks pass."""

import hashlib
import json
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]


def prepare():
    version = json.loads(
        (ROOT / "custom_components/pvprog/manifest.json").read_text(encoding="utf-8")
    )["version"]
    output = ROOT / "dist"
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        copyfile(ROOT / name, output / name)
    files = [
        output / "pvprog.zip",
        output / "pvprog-home-assistant.zip",
        output / "LICENSE",
        output / "THIRD_PARTY_NOTICES.md",
        *sorted(output.glob("dependencies-*.json")),
    ]
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files
        ),
        encoding="utf-8",
    )
    (output / "release-notes.md").write_text(
        f"PVPROG {version}\n\n"
        "Native Home-Assistant-Integration zur PV-Ertragsprognose.\n\n"
        "- Marketplace/HACS: `pvprog.zip` wird direkt im Integrationsordner installiert.\n"
        "- Manuelle Installation: `pvprog-home-assistant.zip` nach `/config` entpacken.\n"
        "- Nach dem Update Home Assistant neu starten; "
        "Anlagenkonfiguration und Archive bleiben erhalten.\n"
        "- Pakete, Lizenzen und Datenquellen stehen in `THIRD_PARTY_NOTICES.md`.\n"
        "- `dependencies-*.json` dokumentieren die tatsächlich installierten CI-Pakete.\n"
        "- SHA-256-Prüfsummen stehen in `SHA256SUMS`.\n\n"
        "Aktuell: sieben Prognosetage, Prognose-/Ist-Archiv, tägliche Abweichungen, automatische "
        "Kalibrierung, optionale Strahlungsdiagnose sowie einstellbare Zählerlücken und "
        "Mindestabdeckung. Standard: 30 Minuten, Prozentgrenze ausgeschaltet.\n\n"
        "Installation und Einstellungen: "
        "https://github.com/markusforsterhtlwy/pvprog/blob/main/docs/home-assistant.md\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    prepare()
