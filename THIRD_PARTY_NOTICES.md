# Pakete, Lizenzen und Datenquellen

PVPROG selbst steht unter der [MIT-Lizenz](https://github.com/markusforsterhtlwy/pvprog/blob/main/LICENSE).
Drittanbieterpakete und Daten behalten ihre jeweiligen Lizenzen.

## Python-Pakete

Lokaler Nachweis: Python 3.10.6 auf Windows. Die Versionen stammen aus installierten Distributionsmetadaten. Sie sind kein versionsübergreifender Lock für Home Assistant.

Das HA-Manifest installiert pandas 2.3.3 und pvlib 0.15.2. Pydantic wird von Home Assistant bereitgestellt (im Zielsystem 2026.12.4: 2.14.4). Weitere Laufzeitabhängigkeiten löst Home Assistant auf. Der Standalone-Rechenkern deklariert zusätzlich NumPy, requests und tzdata ausdrücklich in pyproject.toml.

| Paket | Version im lokalen Nachweis | Verwendung | Lizenz laut Metadaten/Nachweisen |
|---|---|---|---|
| [annotated-types](https://pypi.org/project/annotated-types/0.8.0/) | 0.8.0 | runtime | MIT |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 | runtime | MPL-2.0 |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 | runtime | MIT |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | development/test | BSD-3-Clause |
| [exceptiongroup](https://pypi.org/project/exceptiongroup/1.3.2/) | 1.3.2 | development/test | MIT |
| [h5py](https://pypi.org/project/h5py/3.16.0/) | 3.16.0 | runtime | BSD-3-Clause |
| [idna](https://pypi.org/project/idna/3.22/) | 3.22 | runtime | BSD-3-Clause |
| [iniconfig](https://pypi.org/project/iniconfig/2.3.1/) | 2.3.1 | development/test | MIT |
| [numpy](https://pypi.org/project/numpy/2.2.6/) | 2.2.6 | runtime | BSD-3-Clause (additional bundled notices apply) |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | development/test | Apache-2.0 OR BSD-2-Clause |
| [pandas](https://pypi.org/project/pandas/2.3.3/) | 2.3.3 | runtime | BSD-3-Clause |
| [pip](https://pypi.org/project/pip/22.2.1/) | 22.2.1 | build/installer | MIT |
| [pluggy](https://pypi.org/project/pluggy/1.7.0/) | 1.7.0 | development/test | MIT |
| [pvlib](https://pypi.org/project/pvlib/0.15.2/) | 0.15.2 | runtime | BSD-3-Clause |
| [pydantic](https://pypi.org/project/pydantic/2.14.4/) | 2.14.4 | runtime | MIT |
| [pydantic_core](https://pypi.org/project/pydantic-core/2.50.5/) | 2.50.5 | runtime | MIT |
| [Pygments](https://pypi.org/project/pygments/2.21.1/) | 2.21.1 | development/test | BSD-2-Clause |
| [pytest](https://pypi.org/project/pytest/9.2.0/) | 9.2.0 | development/test | MIT |
| [python-dateutil](https://pypi.org/project/python-dateutil/3.0.0/) | 3.0.0 | runtime | Apache-2.0 OR BSD-3-Clause |
| [pytz](https://pypi.org/project/pytz/2026.6/) | 2026.6 | runtime | MIT |
| [requests](https://pypi.org/project/requests/2.34.2/) | 2.34.2 | runtime | Apache-2.0 |
| [ruff](https://pypi.org/project/ruff/0.17.8/) | 0.17.8 | development/test | MIT |
| [scipy](https://pypi.org/project/scipy/1.15.3/) | 1.15.3 | runtime | BSD-3-Clause (additional bundled notices apply) |
| [setuptools](https://pypi.org/project/setuptools/63.2.0/) | 63.2.0 | build/installer | MIT |
| [six](https://pypi.org/project/six/1.17.0/) | 1.17.0 | runtime | MIT |
| [tomli](https://pypi.org/project/tomli/2.5.0/) | 2.5.0 | development/test | MIT |
| [typing_extensions](https://pypi.org/project/typing-extensions/4.16.0/) | 4.16.0 | runtime | PSF-2.0 |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.5/) | 0.4.5 | runtime | MIT |
| [tzdata](https://pypi.org/project/tzdata/2026.6/) | 2026.6 | runtime | Apache-2.0; IANA time-zone data: public domain |
| [urllib3](https://pypi.org/project/urllib3/2.8.1/) | 2.8.1 | runtime | MIT |
| [voluptuous](https://pypi.org/project/voluptuous/0.16.0/) | 0.16.0 | development/test | BSD-3-Clause |

Originale Lizenztexte des lokalen Nachweises liegen unter [licenses/third_party](https://github.com/markusforsterhtlwy/pvprog/tree/main/licenses/third_party). Das maschinenlesbare Inventar einschließlich Abhängigkeitskanten steht unter [docs/dependency-inventory.json](https://github.com/markusforsterhtlwy/pvprog/blob/main/docs/dependency-inventory.json).
Die Lizenzdateien bleiben unverändert; es werden keine Bibliotheks-Binärdateien mit dem PVPROG-Integrations-ZIP ausgeliefert.

## Home Assistant und CI

| Paket/Werkzeug | Festgelegter Einsatz | Lizenz/Quelle |
|---|---|---|
| Home Assistant Core | Ziel 2026.12.4, zusätzlicher Laufzeittest 2026.10.4 | [Apache-2.0](https://github.com/home-assistant/core/blob/2026.12.4/LICENSE.md) |
| probatio | 0.13.0; HA-/Python-3.14-Konfigurationsdialoge | [MIT](https://pypi.org/project/probatio/0.13.0/) |
| pytest-homeassistant-custom-component | 0.13.375; Linux-Laufzeittests | [MIT und Apache-2.0 für HA-Testcode](https://pypi.org/project/pytest-homeassistant-custom-component/0.13.375/) |
| Python / Standardbibliothek | Entwicklung 3.10, HA-Tests 3.14 | [PSF-2.0 und enthaltene Hinweise](https://docs.python.org/3/license.html) |
| SQLite | Lokales Archiv über Python sqlite3 | [Public domain](https://sqlite.org/copyright.html) |
| actions/checkout, setup-python, upload-artifact, download-artifact | GitHub-Actions-Buildwerkzeuge | MIT; jeweilige LICENSE im actions-Repository |
| Git / GitHub CLI | Versionsverwaltung / Release-Veröffentlichung | [GPL-2.0](https://git-scm.com/about/free-and-open-source) / [MIT](https://github.com/cli/cli/blob/trunk/LICENSE) |

Die CI erzeugt zusätzlich vollständige Inventare aller dort installierten Python-Distributionen, einschließlich der transitiven Test- und HA-Abhängigkeiten. Diese JSON-Dateien werden als Workflow-Artefakte und bei Releases bereitgestellt. Die Abhängigkeiten von HA selbst sind Plattformbestandteile und werden nicht in PVPROG eingebettet. Fehlende/mehrdeutige Metadaten bleiben im Inventar ausdrücklich erkennbar.

## Zusätzliche Bestandteile in Bibliotheks-Wheels

Die Bibliothekslizenz allein beschreibt nicht zwingend das gesamte Wheel: NumPy/SciPy enthalten je nach Plattform unter anderem OpenBLAS/LAPACK (BSD-Hinweise), GCC-Laufzeitcode (GPL mit GCC Runtime Library Exception), MIT-, Zlib- und weitere Hinweise. h5py enthält zusätzliche HDF5-, LZF-, Python- und weitere Lizenztexte. Maßgeblich sind die Originaldateien des tatsächlich installierten Wheels; der lokale Nachweis bewahrt diese auf. Auch pip und setuptools verwalten eigene mitgelieferte Komponenten. Die Laufzeitpakete werden durch den Python-Paketmanager installiert.

## Wetter- und Horizontdaten

| Quelle | Lizenz / Nutzungsbedingung | Verwendung |
|---|---|---|
| Open-Meteo API-Daten | [CC BY 4.0](https://open-meteo.com/en/licence) | Wetterwerte, daraus berechnete PV-Prognosen |
| Öffentlicher Open-Meteo-Endpunkt | [Nichtkommerzielle API-Nutzung; Abrufgrenzen laut Tarif](https://open-meteo.com/en/pricing) | Dienstbedingungen sind von der Datenlizenz zu unterscheiden |
| DWD / GeoSphere / ECMWF über Open-Meteo | Quellenkennzeichnung des verwendeten Wettermodells (ICON-D2 oder GeoSphere Seamless) beibehalten | ICON-D2-/C-LAEF-/ECMWF-Wetterdaten |
| Voibos / geoland.at / Rechenraum GmbH | [CC BY 4.0 für die API-Ressourcen der Sonnenstandsanalyse](https://www.data.gv.at/datasets/e04221bc-7309-48b8-bffd-77655c626b8d?locale=de) | Horizontprofile aus Gelände-/Oberflächenmodellen |

Kennzeichnung: Wetterdaten von Open-Meteo / DWD / GeoSphere / ECMWF; Horizontdaten von Voibos / geoland.at / Rechenraum GmbH. PVPROG interpoliert, verschattet und modelliert diese Eingänge und wendet gegebenenfalls einen Kalibrierungsfaktor an. Die Ergebnisse sind abgeleitete Modellwerte. Lizenzlink: https://creativecommons.org/licenses/by/4.0/ .

Der Open-Meteo-Servercode steht unter AGPL-3.0; er wird hier nur als entfernter HTTP-Dienst genutzt und nicht mitgeliefert. Ebenso werden Voibos-Servercode und dessen Bibliotheken nicht in PVPROG eingebettet. Die API-Ressourcenlizenz gilt nicht pauschal für Anbieterhandbücher, Logos oder sämtliche Ausgangs-Rasterdaten. DGM-/BEV-Raster werden von der aktiven Integration nicht direkt importiert.
