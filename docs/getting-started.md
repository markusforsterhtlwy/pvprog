# Grundprognose starten

Für die native Einrichtung direkt in Home Assistant siehe [Home-Assistant-Integration](home-assistant.md). Diese Anleitung beschreibt den eigenständigen Python-/REST-Betrieb und die Offline-Demo.

## Installation

Benötigt wird Python ab 3.10. Im Projektverzeichnis unter PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item examples/config.example.json config.local.json
.\.venv\Scripts\python.exe -m pvprog validate --config config.local.json
```

Für den reinen Betrieb genügt `pip install .`. Unter Linux entsprechend `python3 -m venv .venv` und `.venv/bin/python` verwenden. Die geprüften Paketversionen stehen in [requirements-dev.lock.txt](../requirements-dev.lock.txt). Für dieselben Entwicklungsversionen zuerst `pip install -r requirements-dev.lock.txt`, anschließend `pip install -e . --no-deps` ausführen.

## Anlage konfigurieren

Die Beispieldaten beschreiben eine **fiktive** Ost-/Westanlage in Linz. Vor produktiver Nutzung `config.local.json` anpassen:

- `site`: Anlagenname, Koordinaten, Zeitzone, Albedo und Geländehöhe als Wert für andere Horizontmodi bzw. die Demo.
- `forecast_days`: Prognosezeitraum von 1–7 Tagen zu je 24 Stunden, standardmäßig 7. Live-Wetterdaten stammen aus GeoSphere Seamless.
- `inverters`: Eindeutige IDs, AC-Nennleistung in W, Wirkungsgrad als Bruchteil und optionale AC-Begrenzung.
- `arrays`: Modulflächen mit kWp, Neigung, Kompassazimut, Höhe über Gelände und Wechselrichter-ID.
- `arrays[].latitude` und `longitude`: Optionale eigene Modulposition; beide Werte gemeinsam setzen. Sonst gilt die Standortposition.
- `loss_fraction`: Sonstige DC-Verluste als Bruchteil, z. B. `0.08` für 8 %. Wechselrichterverluste werden separat gerechnet.
- `temperature_coefficient_per_k`: Beispielsweise `-0.0035` für −0,35 %/K.
- `temperature_u0` / `temperature_u1`: Faiman-Wärmeverlustparameter. Die Standardwerte 25 / 6,84 sind für eine belüftete Montage angesetzt.

Unbekannte Felder, ungültige Zahlen, doppelte IDs und nicht zugeordnete Wechselrichter werden abgelehnt.

## Voibos-Horizont einrichten

```powershell
.\.venv\Scripts\python.exe -m pvprog horizon --config config.local.json --output data/horizon.json
.\.venv\Scripts\python.exe -m pvprog horizon --config config.local.json --offline --output data/horizon.json
```

Der erste Aufruf richtet die Profile ein bzw. verwendet einen gültigen Cache. Der zweite arbeitet ausschließlich mit gespeicherten Profilen. `horizon.source: voibos` ist der Standard. `height_above_ground_m` wird als Beobachterhöhe über Gelände übergeben. Aus der Voibos-Geländehöhe und der Modulhöhe ergibt sich die absolute Höhe für den Sonnenstand. Liegt der Standort an derselben Position wie eine Modulfläche, wird die ermittelte Geländehöhe auch für den Wetterabruf verwendet.

Identische Positionen und Höhen teilen sich einen Abruf. Antworten werden standardmäßig 365 Tage gespeichert. `horizon --force` erneuert sie ausdrücklich. Details: [Voibos und Horizontcache](voibos.md).

Manuelle Hindernisse unter `arrays[].manual_horizon` ergänzen das Anbieterprofil:

```json
[
  {"azimuth_deg": 0, "elevation_deg": 0},
  {"azimuth_deg": 60, "elevation_deg": 0},
  {"azimuth_deg": 90, "elevation_deg": 15},
  {"azimuth_deg": 120, "elevation_deg": 0},
  {"azimuth_deg": 270, "elevation_deg": 0}
]
```

Winkel beziehen sich auf die tatsächliche Modulposition. Zwischen Punkten wird linear und über Nord hinweg periodisch interpoliert. Ein einzelner Punkt beschreibt deshalb einen konstanten Horizont über alle Richtungen. Bei einem örtlich begrenzten Hindernis auch freie Richtungen davor und danach eintragen.

Optional bleiben `horizon.source: flat` für einen ausdrücklich flachen Grundhorizont und `pvgis` als anderer Horizontanbieter verfügbar. Es gibt keinen automatischen Wechsel von Voibos auf einen flachen Horizont.

## Offline-Demo

```powershell
.\.venv\Scripts\python.exe -m pvprog forecast --config config.local.json --demo --start "2026-06-21T00:00:00+02:00" --output data/demo.json
```

Die Demo benötigt keinen Onlinezugriff und verwendet keinen Voibos-Horizont. Sie kombiniert synthetisches Klarhimmelwetter, konstante 20 °C und 2 m/s Wind mit den manuellen Horizonten. `status: demo` kennzeichnet sie ausdrücklich als **keine reale Wetterprognose**. `--start` ist nur im Demomodus erlaubt und benötigt eine Zeitzone.

## Echte Wetterprognose

```powershell
.\.venv\Scripts\python.exe -m pvprog forecast --config config.local.json --output data/forecast-once.json
```

Der Aufruf benötigt aktuelle Open-Meteo-Daten. Voibos wird nur bei fehlendem oder erneuerungsbedürftigem Profil angesprochen. Ein vorheriger `horizon`-Aufruf ist möglich, aber nicht erforderlich. Das Ergebnis enthält den über `forecast_days` gewählten Zeitraum, standardmäßig 168 Stunden in 672 Intervallen. Ein Live-Lauf schreibt zusätzlich `data/forecast.json` atomar; fehlgeschlagene Läufe überschreiben diese Datei nicht. Ohne `--output` wird das Ergebnis auf stdout ausgegeben. Fehler liefern Exitcode 1.

Verwendet wird `geosphere_claef_austria`. Quellen und Zeitbezug: [GeoSphere-API](https://open-meteo.com/en/docs/geosphere-austria-api) und [Wetterparameter](https://open-meteo.com/en/docs).

## REST-Dienst und Home Assistant

```powershell
.\.venv\Scripts\python.exe -m pvprog serve --config config.local.json --host 127.0.0.1 --port 8765
```

Der Dienst aktualisiert die Wetterprognose alle 900 Sekunden. `--refresh-seconds` erlaubt 300–900 Sekunden. Voibos verwendet den separaten langfristigen Horizontcache. Konfigurationsänderungen erfordern einen Neustart. Beendet wird mit Strg+C.

- `GET http://127.0.0.1:8765/forecast`: Prognose und Kennzahlen.
- `GET http://127.0.0.1:8765/health`: Zustand des Prognosediensts.

Für Home Assistant auf einem anderen Rechner mit `--host 0.0.0.0` starten und in [home-assistant.yaml](../examples/home-assistant.yaml) `PVPROG_HOST` ersetzen. Die YAML unter dem vorhandenen `rest:`-Schlüssel zusammenführen. Grundlage: [RESTful-Integration](https://www.home-assistant.io/integrations/rest/).

Der Dienst ist lesend, ohne Authentifizierung oder TLS, für ein vertrauenswürdiges lokales Netz gedacht. Installation startet ihn nicht automatisch. Das YAML-Beispiel ist noch nicht in einer laufenden Home-Assistant-Instanz getestet.

## Grenzen und Prüfung

Stündliche Strahlungsmittel werden innerhalb ihrer Stunde konstant angesetzt. Sonnenstand, Verschattung und Leistung werden an Minutenmittelpunkten berechnet und auf 15 Minuten integriert. Sonnenauf-/untergang innerhalb einer Wetterstunde bleibt eine Näherung.

Diffuse Verschattung verwendet einen angenäherten Himmelsfaktor. Bypassdioden, elektrische Teilverschattung und exakte Sichtfaktoren geneigter Flächen fehlen. Voibos-Profile beschreiben den Datenstand des Anbieters; geänderte Vegetation und neue Gebäude können davon abweichen. Faiman nutzt die Windgeschwindigkeit in 10 m Höhe als Näherung und die berechnete Temperatur als Zelltemperatur.

Kalibrierung, Unsicherheitsperzentile, Schnee-/Nebelkorrektur und ein unabhängiger Wetter-Fallback fehlen noch. Kennzahlen beziehen sich auf `summary.as_of`; Prognoseenergiesensoren sind keine kumulativen Produktionszähler.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m ruff format --check src tests scripts
```

Tests arbeiten offline; ein HTTP-Test nutzt localhost. Opt-in-Liveprüfungen sind `python scripts/check-open-meteo.py` und `python scripts/check-voibos.py`. Sie verwenden die fiktive Linz-Anlage. Lokale Konfigurationen und Daten unter `data/` sind durch `.gitignore` ausgeschlossen.
