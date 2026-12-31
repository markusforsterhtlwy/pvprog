# JSON-Ausgabe und HTTP-Schnittstelle

## Endpunkte und Zustände

| Endpunkt | Erfolgreiche Antwort | Nicht verfügbar |
|---|---|---|
| `GET /forecast` | HTTP 200, vollständige Prognose | HTTP 503 mit Status und Grund |
| `GET /health` | HTTP 200 mit `status` und `generated_at` | HTTP 503 |

Andere Pfade liefern HTTP 404. Antworten sind UTF-8-JSON mit `Cache-Control: no-store`. Netzwerkabrufe laufen im Hintergrund und blockieren keine HTTP-Anfrage.

`status` ist `ok`, wenn die letzte Aktualisierung erfolgreich war. Bei einem Abruffehler bleibt der letzte erfolgreiche Schnappschuss bis zu einem Wetterdatenalter von 30 Minuten mit `status: degraded` und Warnhinweis erreichbar. Ein veralteter PVGIS-Cache führt ebenfalls zu `degraded`. Nach 30 Minuten, vor der ersten erfolgreichen Berechnung oder bei nicht mehr gültiger Zeitabdeckung liefert der Dienst HTTP 503. Eine gespeicherte `forecast.json` wird nach einem Neustart nicht ungeprüft als aktuelle Prognose geladen.

Im Voibos-Modus enthält `horizon` das ausgewählte Profil, Beobachterhöhen je Modulfläche, Quellen-/Befliegungsangaben, tatsächliche Winkelauflösung und Cachezustände je Fläche. Veraltete Voibos-Profile führen ebenfalls zu `degraded`. Details: [Voibos und Horizontcache](voibos.md).

Der explizite flache Horizont ist eine konfigurierte Modellannahme mit Warnhinweis, kein Abruffehler. Demodaten werden nur über die Kommandozeile erzeugt und niemals als automatischer Ersatz in den Live-Dienst eingespeist.

Nach einem lokalen Tageswechsel liefert ein Schnappschuss des Vortags ebenfalls HTTP 503, bis die nächste Aktualisierung erfolgreich ist. So werden „heute“ und „morgen“ nicht versehentlich für den falschen Kalendertag angezeigt; bei unverändertem Standardtakt kann diese Lücke bis zu 15 Minuten dauern.

## Datenvertrag, Version 1

| Feld | Bedeutung |
|---|---|
| `schema_version` | Version des JSON-Datenvertrags, aktuell 1 |
| `generated_at` | Erstellungszeitpunkt der Berechnung in UTC |
| `forecast_start`, `forecast_end` | Exakte Grenzen des gewählten Prognosefensters in UTC |
| `forecast_days`, `forecast_hours` | Eingestellter Zeitraum: 1–7 Tage beziehungsweise 24–168 Stunden |
| `timezone` | `Europe/Vienna` für Kalenderauswertungen und Anzeige |
| `weather` | Quelle, Modell, Abrufzeit, Stundenauflösung und Strahlungszeitbezug |
| `weather.model_run_at` | Derzeit `null`: Der verwendete API-Abruf liefert keinen verlässlich zugeordneten Modelllaufzeitpunkt |
| `horizon` | Quelle, gegebenenfalls Abrufzeit, Cachezustand und Warnhinweis |
| `models`, `warnings` | Verwendete physikalische Modelle und Einschränkungen |
| `summary` | Leistungs-/Energiekennzahlen zum Zeitpunkt `as_of` |
| `direct_sun_windows` | Je Fläche alle Zeitfenster mit Sonne über dem Horizont; lokale Zeit mit UTC-Offset |
| `intervals` | `forecast_days × 96` lückenlose Intervalle zu je 15 Minuten; Standard 672 |
| `today_intervals` | Im Live-Betrieb zusätzlich der vollständige heutige lokale Kalendertag in 15-Minuten-Intervallen: 92, 96 oder 100 Einträge |

Jedes Intervall ist halboffen: `[start, end)`. `power_w` ist die mittlere AC-Leistung des Intervalls, `energy_kwh` dessen Energie. `arrays` enthält DC-Leistung, zugeordneten AC-Anteil und AC-Energie je Fläche; `inverters` enthält AC-Leistung und AC-Energie je Wechselrichter. AC-Anteile einer Fläche werden nach ihrem minutenweisen DC-Beitrag aufgeteilt. Sie sind keine getrennt simulierten elektrischen MPPT-Ergebnisse.

Eine gemeinsame Wechselrichtergrenze wird auf die Summe seiner Modulflächen angewendet. Die Ausgangsleistung wird danach gegebenenfalls zusätzlich durch `ac_limit_w` begrenzt. Die Energie wird aus Minutenleistungen integriert; die Ausgabe mittelt jeweils 15 dieser Werte. Kleine Summendifferenzen können durch Rundung entstehen.

`summary.forecast_power_w` ist die mittlere Leistung des **ersten Prognoseintervalls**, kein gemessener Momentanwert. `peak_power_w` und `peak_interval_start` beschreiben die höchste 15-Minuten-Mittelleistung im gesamten gewählten Prognosefenster. `energy_forecast_kwh` enthält den Ertrag dieses gesamten Fensters.

`summary.energy_today_kwh` ist die Modellprognose des gesamten heutigen Kalendertags in Europe/Vienna. Vergangene Stunden werden mit den abgerufenen Wetterdaten modelliert; Ist-Erzeugung wird nicht verwendet. `today_intervals` enthält diesen zusätzlichen Tagesverlauf und überlappt zeitlich mit `intervals`. Beide Listen dürfen nicht ungeprüft addiert werden. Aufrufe des Rechenkerns ohne `include_today=True` und die Offline-Demo liefern eine leere Tagesliste und `energy_today_kwh: null`. Das Intervallformat bleibt unverändert. Bei einem 25-Stunden-Tag kann die vollständige Tagesliste länger sein als ein ausgewähltes 24-Stunden-Fenster; die Energie-Schnittstelle begrenzt zukünftige Stunden auf `forecast_end`.

`energy_remaining_today_kwh` und `energy_tomorrow_kwh` verwenden lokale Kalendertage mit 23/24/25 Stunden. `energy_day_2_kwh` bis `energy_day_6_kwh` beschreiben die weiteren lokalen Kalendertage. Die nächsten 24 bzw. 48 Stunden sind dagegen feste Zeitdauern. Reicht der ausgewählte Zeitraum nicht für einen vollständigen Tag, ist dessen Tageswert `null`; für morgen gilt dann zusätzlich `tomorrow_complete: false`. Bei nur 24 Stunden ist `energy_next_48h_kwh: null`. Der Live-Betrieb kann die vollständige Tagesliste verwenden, um die Restproduktion bis Mitternacht auch am 25-Stunden-Tag korrekt zu berechnen.

Die Wetterquelle ist `geosphere_seamless`. `weather.model_components` nennt C-LAEF und ECMWF; `weather.model_transition` kennzeichnet den vom Anbieter gesteuerten Übergang ohne erfundenen Zeitstempel. Ein synthetischer Demolauf enthält entsprechende eigene Modellmetadaten.

## Rechenmodelle

Sonnenstand: NREL SPA; Einstrahlung: Perez mit getrennter direkter/diffuser Behandlung; Reflexionsverlust der Direktstrahlung: physikalisches IAM; Temperatur: Faiman; DC- und Wechselrichterleistung: PVWatts. Beschreibung und Parameter finden sich in der [pvlib-Dokumentation](https://pvlib-python.readthedocs.io/).

Bei Null-Diffusstrahlung wird die Perez-Himmelskomponente ausdrücklich auf null gesetzt, da das Verhältnis zur Bestimmung der Himmelsklarheit dort undefiniert ist. Andere ungültige Rechenwerte führen zu einem Fehler und werden nicht als null kaschiert. Nachts wird keine PV-Leistung erzeugt.

Die grobe diffuse Horizontkorrektur skaliert isotropen und Horizontanteil mit dem mittleren `cos²(Horizontwinkel)`; der zirkumsolare Anteil folgt der direkten Sichtbarkeit. Dies ist eine dokumentierte Näherung für die erste Grundprognose.
