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
        f"PVPROG – Solar forecast Austria {version}\n\n"
        "Native Home-Assistant-Integration zur PV-Ertragsprognose.\n\n"
        "Änderungen in dieser Version:\n\n"
        "- Benennung passend zur Standortanalyse: Kalibrierparameter je Wettermodell, "
        "Direktfaktor, Diffusfaktor und Freigabeverzögerungen je Strang.\n"
        "- Die zusätzliche automatische Kalibrierung heißt im Menü jetzt "
        "Automatische AC-Korrektur. Bestehende Werte und Einstellungen bleiben erhalten.\n\n"
        "Weiterhin enthalten:\n\n"
        "- Standortkalibrierung vor dem Wechselrichter: getrennte Direkt-/Diffusfaktoren "
        "für ICON-D2 und GeoSphere sowie Schattenfreigabe je Modulfläche.\n"
        "- Auswahl nach tatsächlicher Strahlungsquelle, auch bei ICON-Lücken und Fallback; "
        "keine neue Freigabeverzögerung bei Modellwechseln.\n"
        "- Einstellungen pro Anlage, passende Referenzwerte vorbelegt; andere Standorte "
        "bleiben neutral. Vorhandene Installationen aktivieren die Werte in den Optionen.\n"
        "- Automatische AC-Kalibrierung verwendet nach Parameteränderungen einen neuen "
        "Lernkontext; Rohwetterdaten bleiben unverändert.\n\n"
        "- Wetter-Eingangsdaten je vollständiger UTC-Viertelstunde: GHI, DNI und DHI "
        "in W/m², Bewölkung in Prozent und Open-Meteo-WMO-Wetterstatus.\n"
        "- Automatische Speicherung mit jedem archivierten Prognoselauf; weder "
        "Strahlungsdiagnose noch Ist-Sensoren sind dafür erforderlich.\n"
        "- Validierte API-Originalreihen, Modellherkunft, Zeitbezug und "
        "15-/60-Minuten-Strahlungsauflösung bleiben nachvollziehbar.\n"
        "- Neue Sensoren für das aktuelle Viertelstundenintervall; Wetterdaten "
        "im Diagnose-Download und über scripts/export-weather.py als CSV/JSONL.\n"
        "- Bewölkung wird im 15-Minuten-API-Raster angefragt; mögliche Interpolation "
        "und Stunden-Fallbacks sind gekennzeichnet.\n\n"
        "- Marketplace/HACS: `pvprog.zip` wird direkt im Integrationsordner installiert.\n"
        "- Manuelle Installation: `pvprog-home-assistant.zip` nach `/config` entpacken.\n"
        "- Nach dem Update Home Assistant neu starten; "
        "Anlagenkonfiguration und Archive bleiben erhalten.\n"
        "- Pakete, Lizenzen und Datenquellen stehen in `THIRD_PARTY_NOTICES.md`.\n"
        "- `dependencies-*.json` dokumentieren die tatsächlich installierten CI-Pakete.\n"
        "- SHA-256-Prüfsummen stehen in `SHA256SUMS`.\n\n"
        "Installation und Einstellungen: "
        "https://github.com/markusforsterhtlwy/pvprog/blob/main/docs/home-assistant.md\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    prepare()
