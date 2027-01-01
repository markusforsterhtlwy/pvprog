"""Inventory installed distributions; optionally retain their original license notices."""

import argparse
import importlib.metadata as metadata
import json
import platform
import re
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {"pvlib", "numpy", "pandas", "pydantic", "requests", "tzdata"}
DEV = {"pytest", "ruff", "voluptuous", "probatio", "pytest-homeassistant-custom-component"}
KNOWN = {
    "numpy": "BSD-3-Clause (additional bundled notices apply)",
    "scipy": "BSD-3-Clause (additional bundled notices apply)",
    "pandas": "BSD-3-Clause",
    "colorama": "BSD-3-Clause",
    "python-dateutil": "Apache-2.0 OR BSD-3-Clause",
    "setuptools": "MIT",
    "exceptiongroup": "MIT",
    "tzdata": "Apache-2.0; IANA time-zone data: public domain",
    "pytest-homeassistant-custom-component": "MIT; extracted HA code: Apache-2.0",
}


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def closure(seeds, distributions):
    found, pending = set(), list(seeds)
    while pending:
        name = canonical(pending.pop())
        if name in found or name not in distributions:
            continue
        found.add(name)
        for value in distributions[name].requires or []:
            requirement = Requirement(value)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                pending.append(requirement.name)
    return found


def collect(*, licenses_dir=None):
    distributions = {
        canonical(d.metadata["Name"]): d
        for d in metadata.distributions()
        if d.metadata.get("Name") and canonical(d.metadata["Name"]) != "pvprog"
    }
    runtime = closure(RUNTIME, distributions)
    development = closure(DEV, distributions)
    packages = []
    for name, distribution in sorted(distributions.items()):
        item = distribution.metadata
        expression = item.get("License-Expression")
        declared = item.get("License") or ""
        license_name = KNOWN.get(name) or expression
        if not license_name:
            license_name = declared.strip() if len(declared) < 150 else None
        if not license_name:
            classifiers = [
                value.rsplit(" :: ", 1)[-1]
                for value in item.get_all("Classifier", [])
                if value.startswith("License ::")
            ]
            license_name = (
                "; ".join(classifiers) or "Not specified in metadata; inspect upstream license"
            )
        paths = []
        for file in distribution.files or []:
            in_license_directory = (
                any(part.endswith(".dist-info") for part in file.parts) and "licenses" in file.parts
            )
            if not in_license_directory and not file.name.upper().startswith(
                ("LICENSE", "LICENCE", "COPYING", "NOTICE")
            ):
                continue
            source = Path(distribution.locate_file(file))
            if not source.is_file() or source.suffix.lower() in (".py", ".pyc"):
                continue
            target_relative = Path(name) / str(file)
            if ".." in target_relative.parts or target_relative.is_absolute():
                raise ValueError("Unsafe license path in distribution metadata")
            if licenses_dir is not None:
                target = Path(licenses_dir) / target_relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.read_bytes())
            paths.append(target_relative.as_posix())
        role = (
            "runtime"
            if name in runtime
            else "development/test"
            if name in development
            else "build/installer"
            if name in ("pip", "setuptools")
            else "environment"
        )
        packages.append(
            {
                "name": item["Name"],
                "version": distribution.version,
                "role": role,
                "license": license_name,
                "license_expression": expression,
                "license_files": paths,
                "requires_dist": distribution.requires or [],
                "source": f"https://pypi.org/project/{name}/{distribution.version}/",
            }
        )
    return {
        "scope": "Installed Python distributions; environment-specific, not a universal HA lock",
        "python": platform.python_version(),
        "platform": platform.system(),
        "packages": packages,
    }


def write_notices(snapshot, target):
    lines = [
        "# Pakete, Lizenzen und Datenquellen",
        "",
        "PVPROG selbst steht unter der [MIT-Lizenz](https://github.com/markusforsterhtlwy/pvprog/blob/main/LICENSE).",
        "Drittanbieterpakete und Daten behalten ihre jeweiligen Lizenzen.",
        "",
        "## Python-Pakete",
        "",
        f"Lokaler Nachweis: Python {snapshot['python']} auf {snapshot['platform']}. "
        "Die Versionen stammen aus installierten Distributionsmetadaten. "
        "Sie sind kein versionsübergreifender Lock für Home Assistant.",
        "",
        "Das HA-Manifest installiert pandas 2.3.3 und pvlib 0.15.2. "
        "Pydantic wird von Home Assistant bereitgestellt (im Zielsystem 2026.12.4: 2.14.4). "
        "Weitere Laufzeitabhängigkeiten löst Home Assistant auf. Der Standalone-Rechenkern "
        "deklariert zusätzlich NumPy, requests und tzdata ausdrücklich in pyproject.toml.",
        "",
        "| Paket | Version im lokalen Nachweis | Verwendung | Lizenz laut Metadaten/Nachweisen |",
        "|---|---|---|---|",
    ]
    for package in snapshot["packages"]:
        license_name = package["license"].replace("|", "/")
        lines.append(
            f"| [{package['name']}]({package['source']}) | {package['version']} | "
            f"{package['role']} | {license_name} |"
        )
    lines.extend(
        [
            "",
            "Originale Lizenztexte des lokalen Nachweises liegen unter "
            "[licenses/third_party]"
            "(https://github.com/markusforsterhtlwy/pvprog/tree/main/licenses/third_party). "
            "Das maschinenlesbare Inventar einschließlich Abhängigkeitskanten steht unter "
            "[docs/dependency-inventory.json](https://github.com/markusforsterhtlwy/pvprog/blob/main/docs/dependency-inventory.json).",
            "Die Lizenzdateien bleiben unverändert; es werden keine Bibliotheks-Binärdateien "
            "mit dem PVPROG-Integrations-ZIP ausgeliefert.",
            "",
            "## Home Assistant und CI",
            "",
            "| Paket/Werkzeug | Festgelegter Einsatz | Lizenz/Quelle |",
            "|---|---|---|",
            "| Home Assistant Core | Ziel 2026.12.4, zusätzlicher Laufzeittest 2026.10.4 | "
            "[Apache-2.0](https://github.com/home-assistant/core/blob/2026.12.4/LICENSE.md) |",
            "| probatio | 0.13.0; HA-/Python-3.14-Konfigurationsdialoge | "
            "[MIT](https://pypi.org/project/probatio/0.13.0/) |",
            "| pytest-homeassistant-custom-component | 0.13.375; Linux-Laufzeittests | "
            "[MIT und Apache-2.0 für HA-Testcode]"
            "(https://pypi.org/project/pytest-homeassistant-custom-component/0.13.375/) |",
            "| Python / Standardbibliothek | Entwicklung 3.10, HA-Tests 3.14 | "
            "[PSF-2.0 und enthaltene Hinweise](https://docs.python.org/3/license.html) |",
            "| SQLite | Lokales Archiv über Python sqlite3 | "
            "[Public domain](https://sqlite.org/copyright.html) |",
            "| actions/checkout, setup-python, upload-artifact, download-artifact | "
            "GitHub-Actions-Buildwerkzeuge | MIT; jeweilige LICENSE im actions-Repository |",
            "| Git / GitHub CLI | Versionsverwaltung / Release-Veröffentlichung | "
            "[GPL-2.0](https://git-scm.com/about/free-and-open-source) / "
            "[MIT](https://github.com/cli/cli/blob/trunk/LICENSE) |",
            "",
            "Die CI erzeugt zusätzlich vollständige Inventare aller dort installierten "
            "Python-Distributionen, einschließlich der transitiven Test- und HA-Abhängigkeiten. "
            "Diese JSON-Dateien werden als Workflow-Artefakte und bei Releases bereitgestellt. "
            "Die Abhängigkeiten von HA selbst sind Plattformbestandteile und werden nicht "
            "in PVPROG eingebettet. Fehlende/mehrdeutige Metadaten bleiben im Inventar "
            "ausdrücklich erkennbar.",
            "",
            "## Zusätzliche Bestandteile in Bibliotheks-Wheels",
            "",
            "Die Bibliothekslizenz allein beschreibt nicht zwingend das gesamte Wheel: "
            "NumPy/SciPy enthalten je nach Plattform unter anderem OpenBLAS/LAPACK "
            "(BSD-Hinweise), GCC-Laufzeitcode (GPL mit GCC Runtime Library Exception), "
            "MIT-, Zlib- und weitere Hinweise. h5py enthält zusätzliche HDF5-, LZF-, "
            "Python- und weitere Lizenztexte. Maßgeblich sind die Originaldateien "
            "des tatsächlich installierten Wheels; der lokale Nachweis bewahrt diese auf. "
            "Auch pip und setuptools verwalten eigene mitgelieferte Komponenten. "
            "Die Laufzeitpakete werden durch den Python-Paketmanager installiert.",
            "",
            "## Wetter- und Horizontdaten",
            "",
            "| Quelle | Lizenz / Nutzungsbedingung | Verwendung |",
            "|---|---|---|",
            "| Open-Meteo API-Daten | "
            "[CC BY 4.0](https://open-meteo.com/en/licence) | "
            "Wetterwerte, daraus berechnete PV-Prognosen |",
            "| Öffentlicher Open-Meteo-Endpunkt | "
            "[Nichtkommerzielle API-Nutzung; Abrufgrenzen laut Tarif]"
            "(https://open-meteo.com/en/pricing) | "
            "Dienstbedingungen sind von der Datenlizenz zu unterscheiden |",
            "| DWD / GeoSphere / ECMWF über Open-Meteo | Quellenkennzeichnung des "
            "verwendeten Wettermodells (ICON-D2 oder GeoSphere Seamless) beibehalten | "
            "ICON-D2-/C-LAEF-/ECMWF-Wetterdaten |",
            "| Voibos / geoland.at / Rechenraum GmbH | "
            "[CC BY 4.0 für die API-Ressourcen der Sonnenstandsanalyse]"
            "(https://www.data.gv.at/datasets/e04221bc-7309-48b8-bffd-77655c626b8d?locale=de) | "
            "Horizontprofile aus Gelände-/Oberflächenmodellen |",
            "",
            "Kennzeichnung: Wetterdaten von Open-Meteo / DWD / GeoSphere / ECMWF; "
            "Horizontdaten von Voibos / geoland.at / Rechenraum GmbH. "
            "PVPROG interpoliert, verschattet und modelliert diese Eingänge und wendet "
            "gegebenenfalls einen Kalibrierungsfaktor an. Die Ergebnisse sind abgeleitete "
            "Modellwerte. Lizenzlink: https://creativecommons.org/licenses/by/4.0/ .",
            "",
            "Der Open-Meteo-Servercode steht unter AGPL-3.0; er wird hier nur als "
            "entfernter HTTP-Dienst genutzt und nicht mitgeliefert. Ebenso werden "
            "Voibos-Servercode und dessen Bibliotheken nicht in PVPROG eingebettet. "
            "Die API-Ressourcenlizenz gilt nicht pauschal für Anbieterhandbücher, "
            "Logos oder sämtliche Ausgangs-Rasterdaten. DGM-/BEV-Raster werden "
            "von der aktiven Integration nicht direkt importiert.",
            "",
        ]
    )
    Path(target).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--licenses-dir", type=Path)
    parser.add_argument("--notices", type=Path)
    args = parser.parse_args()
    snapshot = collect(licenses_dir=args.licenses_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if args.notices:
        write_notices(snapshot, args.notices)
    print(f"Inventoried {len(snapshot['packages'])} Python distributions")
