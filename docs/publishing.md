# GitHub-Pakete und Veröffentlichungen

Repository: https://github.com/markusforsterhtlwy/pvprog

Die native Integration bleibt unter `custom_components/pvprog`. Es gibt keinen zusätzlichen Server oder App-/Add-on-Baustein. `hacs.json` beschreibt das Repository und verweist auf das flach gepackte Release-Asset `pvprog.zip`. Die eigene Projektlizenz ist MIT; Drittanbieter- und Datenlizenzen stehen in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Pakete lokal erzeugen

```powershell
python scripts/build-ha-translations.py
python scripts/build-ha-integration.py --layout marketplace --output dist/pvprog.zip
python scripts/build-ha-integration.py --output dist/pvprog-home-assistant.zip
python scripts/build-ha-integration.py --check
python -m pytest -q
```

Das erste ZIP wird direkt in den Integrationsordner installiert. Das zweite enthält `custom_components/pvprog` für die manuelle Installation. Beide enthalten MIT-Lizenz und Drittanbieterhinweise; Bibliotheks-Binärdateien werden nicht eingebettet. Python-Abhängigkeiten installiert Home Assistant anhand des Manifests.

## Neue Version veröffentlichen

1. Version in `pyproject.toml`, `src/pvprog/__init__.py`, `custom_components/pvprog/const.py` und `manifest.json` einheitlich aktualisieren. Änderungen und gegebenenfalls nötige Anwenderschritte in Dokumentation und `scripts/prepare-release.py` berücksichtigen.
2. Übersetzungen und gebündelten Rechenkern aktualisieren, passende Tests ausführen und die Änderungen nach `main` übertragen.
3. Einen Tag anlegen, dessen Name exakt der Manifest-Version entspricht, beispielsweise `0.9.0`, und übertragen. Einen vorhandenen Tag nicht für eine andere Version wiederverwenden.

```powershell
git tag 0.9.0
git push origin 0.9.0
```

Der Workflow `Publish PVPROG release` führt vor dem Upload die Windows-Tests, HA-Laufzeittests und die Formularprüfung gegen HA 2026.12.4 aus. Erst wenn die Prüfungen erfolgreich sind, erstellt der Workflow die GitHub-Veröffentlichung mit beiden ZIPs, SHA-256-Prüfsummen, MIT-Lizenz, Drittanbieterhinweisen und den tatsächlich installierten CI-Paketinventaren. Der GitHub-eigene `GITHUB_TOKEN` erhält nur im Veröffentlichungsjob Schreibrechte; ein persönlicher Token ist dafür nicht nötig. Das Anlegen eines Tags allein ist noch kein installierbares ZIP-Release.

Eine fehlgeschlagene Prüfung verhindert die Veröffentlichung. Den Fehler auf einem neuen Commit beheben und einen neuen Versions-Tag veröffentlichen, wenn der alte Tag bereits öffentlich verteilt wurde. Bei einem noch nicht veröffentlichten Erstversuch die beabsichtigte Tag-/Release-Korrektur bewusst prüfen; der Workflow überschreibt bestehende veröffentlichte Releases nicht automatisch.

## Paket- und Lizenznachweise aktualisieren

```powershell
python scripts/collect-licenses.py --output docs/dependency-inventory.json --licenses-dir licenses/third_party --notices THIRD_PARTY_NOTICES.md
python scripts/build-ha-integration.py
```

Der lokale Nachweis umfasst alle installierten Python-Distributionen außer PVPROG selbst, Rollen und direkte Abhängigkeiten sowie unverändert kopierte Lizenzdateien. Er zeigt einen konkreten Entwicklungsstand und ersetzt keinen HA-Lock für andere Betriebssysteme. Bei Versionswechseln gegebenenfalls veraltete Lizenzverzeichnisse nach Prüfung entfernen. Die CI schreibt separate vollständige Inventare für ihre Windows- und HA-Umgebungen und stellt diese als Workflow-Artefakte bereit.

Die Wetterdatenlizenz (CC BY 4.0) und die Nutzungsbedingungen des öffentlichen Open-Meteo-Endpunkts sind unterschiedliche Dinge. Die Namensnennung und Kennzeichnung der Modelländerungen bleiben in Dokumentation, Sensorattribution und Archivmetadaten erhalten. Für die Voibos-API sind die API-Ressourcen im Datenkatalog mit CC BY 4.0 gekennzeichnet; daraus folgt keine pauschale Lizenz für Anbieterhandbücher, Logos oder alle Ausgangsdaten.

## Workflowstatus prüfen

```powershell
python scripts/github-status.py
python scripts/github-status.py --run-id 123456789
python scripts/github-status.py --tag 0.9.0
```

Das Hilfsskript nutzt gegebenenfalls den eingerichteten Git-Credential-Helper nur im Arbeitsspeicher für lesende GitHub-API-Aufrufe. Es gibt keine Tokens oder HTTP-Header aus. Die Liste der Pakete enthält keine privaten Anlagenkonfigurationen, Archivdaten oder `.env`-Dateien; diese gehören nicht ins öffentliche Repository.
