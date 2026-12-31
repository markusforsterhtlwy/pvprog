# Voibos und Horizontcache

Voibos ist der Standardanbieter für den standortbezogenen Horizont. Nach dem Abruf nutzt die PV-Prognose die dauerhaft gespeicherten Profile. Ein eigener DGM-/DOM-Rasterimport ist nicht enthalten.

## Konfiguration

```json
"horizon": {
  "source": "voibos",
  "cache_days": 365,
  "voibos": {"profile": "combined", "retry_hours": 24}
}
```

`combined` verwendet das Maximum aus Gelände- und Oberflächenhorizont. `terrain` wählt nur Gelände, `surface` nur das Oberflächenprofil. Ein Wechsel benötigt keinen neuen Abruf, da die vollständige Antwort lokal gespeichert wird. Manuelle Stützpunkte ergänzen das gewählte Profil durch das richtungsweise Maximum.

## Abruf und Validierung

Der Adapter verwendet den dokumentierten [Voibos-Webservice](https://cdn.basemap.at/voibos_handbuch_user.pdf) mit `name=sonnengang`, `CRS=4326`, Längengrad/Breitengrad als Koordinate, `H` als Modulhöhe über Gelände und ausschließlich `Output=JSONDownload`.

Die geometrischen DTM-/DSM-Horizonte werden übernommen. Sonnenbahnen und Sonnenzeiten aus Voibos werden nicht für die PV-Berechnung verwendet; dafür bleibt NREL SPA in pvlib zuständig.

Die Antwort wird auf Erfolg, passende Position und Höhe, endliche zulässige Winkel und vollständige Rundumabdeckung geprüft. Im geprüften Beispiel liefert der Anbieter 360 Punkte in 1°-Schritten. Fehlende Winkel oder `n/a` werden nicht als freie Sicht interpretiert. Ein gleicher zusätzlicher 360°-Punkt wird als Abschluss des 0°-Punkts normalisiert; widersprüchliche doppelte Punkte werden abgelehnt. Negative Höhenwinkel werden auf den Mindesthorizont 0° begrenzt.

`abfragehoehe` enthält die Geländehöhe und die addierte Beobachterhöhe in Klammern. Diese Höhe wird gegen `height_above_ground_m` geprüft. Absolute Modulhöhe, Datenquelle, Befliegungsjahr und Anbieterversion erscheinen in den Prognosemetadaten.

## Speicherung und Erneuerung

Der Cache liegt unter `data/voibos/horizon-<Abfrageschlüssel>.json`. Der Schlüssel umfasst Längengrad, Breitengrad und Modulhöhe. Dachflächen mit identischer Abfrage teilen sich einen Abruf. Andere Höhen oder Positionen verwenden eigene Einträge.

Ein Eintrag enthält Datenvertragsversion, Abfrageparameter, Abrufzeitpunkt und ursprüngliche JSON-Antwort. Er wird atomar geschrieben und beim Lesen erneut validiert. Datenstand und Abrufdatum bleiben getrennt.

```powershell
.\.venv\Scripts\python.exe -m pvprog horizon --config config.local.json --output data/horizon.json
.\.venv\Scripts\python.exe -m pvprog horizon --config config.local.json --force --output data/horizon.json
.\.venv\Scripts\python.exe -m pvprog horizon --config config.local.json --offline --output data/horizon.json
```

`--offline` und `--force` schließen sich aus. Die Exportdatei enthält das ausgewählte Profil je Fläche und Metadaten. Vollständige Gelände-/Oberflächenprofile bleiben im Cache erhalten.

## Abruffehler

Ohne gültigen passenden Cache ist ein erfolgloser Abruf ein Fehler. Es wird kein flacher Horizont eingesetzt. Bei einem gültigen älteren Profil kann die Prognose mit diesem weiterlaufen; `horizon.stale` wird `true` und der REST-Dienst meldet `degraded`.

Nach einem fehlgeschlagenen Abruf verhindert eine gespeicherte Frist weitere automatische Versuche innerhalb von `retry_hours`, standardmäßig 24 Stunden. Das gilt auch beim ersten erfolglosen Einrichten. Mit `horizon --force` lässt sich nach Behebung des Problems ausdrücklich ein neuer Versuch starten.

Eine frische Profilantwort wird nicht mit jedem Wetterabruf erneut geladen. Die langfristige Cachefrist und begrenzten Wiederholungen halten die Nutzung des externen Diensts klein. Feste serverseitige Abrufgrenzen sind im Programm nicht als zugesicherte Dienstleistung hinterlegt.

## Grenzen

Die tatsächliche Winkelauflösung bleibt erhalten. Interpolation erzeugt keine feineren Umgebungsdaten. Neue Gebäude, aktuelle Vegetation und filigrane Hindernisse sind im Datenstand möglicherweise nicht enthalten. Modulposition und Montagehöhe müssen zur realen Anlage passen.

Der Live-Abruf für den fiktiven Linzer Beispielpunkt war erfolgreich. Damit ist die technische Erreichbarkeit geprüft, keine Verfügbarkeits- oder Genauigkeitsgarantie des externen Diensts zugesagt. Nutzungsbedingungen und Quellenkennzeichnung des Anbieters bleiben bei Weiterverteilung zu beachten.
