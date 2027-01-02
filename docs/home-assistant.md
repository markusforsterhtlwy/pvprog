# PVPROG in Home Assistant

Die native Custom Integration berechnet die Prognose direkt in Home Assistant. Sie enthält dieselbe Rechenkette wie die Kommandozeile und benötigt keinen zusätzlichen PVPROG-Server. Voibos liefert die Horizontprofile, Open-Meteo die GeoSphere-Seamless-Wetterdaten aus C-LAEF und ECMWF. Die Einrichtung erfolgt über Dialoge, ohne YAML oder JSON bearbeiten zu müssen.

## Installation

**Marketplace / GitHub:** Das Repository ist für eine verwaltete Installation vorbereitet. Unter **Einstellungen → Marketplace** `https://github.com/markusforsterhtlwy/pvprog` als benutzerdefiniertes Repository vom Typ Integration hinzufügen und eine veröffentlichte Version installieren. Der Marketplace ist ab HA 2026.11 Bestandteil von Core; für dieses Paket ist HA 2026.12.4 als Mindestversion hinterlegt. Bei Verwendung von HACS die Repository-URL unter **Benutzerdefinierte Repositories**, Typ **Integration**, hinzufügen. Eine GitHub-Verbindung wird für benutzerdefinierte Repositories benötigt. Details zu diesem Installationsweg stehen in der [offiziellen Marketplace-Dokumentation](https://contributors.home-assistant.io/marketplace/how-it-works/).

Das automatisch verwendete Asset heißt **`pvprog.zip`** und enthält unmittelbar `manifest.json`, Python-Module und Übersetzungen. Es ist für den Marketplace-/HACS-Installer bestimmt. Das zusätzlich angebotene **`pvprog-home-assistant.zip`** enthält den Pfad `custom_components/pvprog` und ist für die manuelle Installation vorgesehen. Die Archive sind deshalb unterschiedlich aufgebaut.

**Vorhandene manuelle Installation übernehmen:** Dasselbe Repository mit derselben Domain `pvprog` hinzufügen und die gewünschte Version darüber installieren beziehungsweise erneut herunterladen. Den bestehenden PVPROG-Konfigurationseintrag behalten und Home Assistant danach vollständig neu starten. Konfigurationen liegen in den HA-Config-Entries; Profile und Archive liegen unter `.storage/pvprog` und werden nicht im Integrationsordner gespeichert. Anschließend bietet die Updateverwaltung neue veröffentlichte Versionen an. Updates können einen Neustart erfordern; das Ersetzen des Ordners allein lädt vorhandenen Python-Code nicht neu. Die Erkennung neuer Releases erfolgt zeitversetzt nach den Regeln des Marketplaces, nicht unmittelbar beim Upload.

Die folgenden manuellen Installationsschritte bleiben als Alternative erhalten. Pakete und Nutzungsbedingungen sind in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) aufgeführt.

**Update 0.11.0:** Speichert Wetter-Eingangsdaten mit jedem archivierten Prognoselauf: GHI/DNI/DHI im Viertelstundenraster, Bewölkung und Open-Meteo-WMO-Status mit Quellen- und Zeitangaben sowie validierten Originalreihen. Keine Aktivierung der umfangreichen Strahlungsdiagnose nötig. Fünf zusätzliche Sensoren zeigen das aktuelle Viertelstundenintervall. Diagnose-Download und `scripts/export-weather.py` ermöglichen die Auswertung ohne Ist-Sensoren. Update installieren und Home Assistant neu starten; unter **Archiv und Ist-Sensoren** die Archivierung aktiviert lassen.

**Update 0.10.1:** Behebt eine sehr lange Initialisierung mit Strahlungsdiagnose nach einem Wettermodellwechsel. Historische Vergleiche laufen nach dem Laden der Integration im Hintergrund. Ein Kontextindex verhindert wiederholtes Entpacken unpassender Prognosen; ältere Archive werden bei Bedarf schrittweise indiziert. Die Strahlungsanalyse nutzt kurze Arbeitsabschnitte und setzt unvollständige Auswertungen fort. Diagnosewerte können deshalb nach dem Start zunächst warten. Konfiguration und archivierte Daten bleiben erhalten. Update installieren und Home Assistant vollständig neu starten.

**Update 0.9.0:** Die maximale Zählerlücke und eine optionale Mindestabdeckung sind unter **Konfigurieren → Archiv und Ist-Sensoren** einstellbar. Den Integrationsordner ersetzen und Home Assistant vollständig neu starten. Bestehende Anlagen behalten 30 Minuten Lückentoleranz; die zusätzliche Prozentgrenze ist standardmäßig mit 0 deaktiviert. Nach einer Änderung im Anlagenmenü speichern. Die Qualitätsregeln werden mit der Konfiguration und den Tagesvergleichen archiviert.

**Update 0.8.1:** Kurze Messlücken kumulativer Erzeugungszähler verhindern den Tagesvergleich nicht mehr, wenn die Zählerdifferenz verwendbar ist. Den Ordner `custom_components/pvprog` ersetzen und Home Assistant vollständig neu starten. Zusätzliche Einstellungen sind nicht erforderlich. Ältere unvollständige Tagesvergleiche werden einmal mit der neuen Regel ausgewertet, soweit Prognose und Messwerte noch im Archiv liegen. Bereits erfolgreiche Ergebnisse bleiben unverändert.

**Update 0.8.0:** Ergänzt den optionalen Diagnosemodus. Nach dem Ersetzen von `custom_components/pvprog` Home Assistant vollständig neu starten. Vorhandene Konfigurationen und Archive bleiben erhalten. Unter **Konfigurieren → Strahlungsdiagnose** aktivieren und im Anlagenmenü speichern. Der Modus ist standardmäßig deaktiviert. Für Leistungsvergleiche unter **Archiv und Ist-Sensoren** die Archivierung aktivieren und die gemessene PV-Leistung zuordnen.

**Update 0.7.0:** Ergänzt eine standardmäßig aktivierte automatische Kalibrierung. Nach dem Ersetzen von `custom_components/pvprog` Home Assistant vollständig neu starten. Vorhandene Anlagen und Archive bleiben erhalten. Liegen bereits genügend geeignete Tage vor, wird die Korrektur beim nächsten Prognoselauf angewendet; andernfalls bleibt Faktor 1. Die Optionen stehen unter **Konfigurieren → Automatische Kalibrierung**.

**Update 0.6.0:** Ergänzt den täglichen Prognose-/Ist-Vergleich mit Sensoren für gestern. Den Ordner `custom_components/pvprog` ersetzen und Home Assistant vollständig neu starten. Vorhandene Konfigurationen und Archive bleiben erhalten; die zusätzliche Archivtabelle wird automatisch angelegt. Bereits ausgewählte Ist-Sensoren werden verwendet. Unter **Konfigurieren → Archiv und Ist-Sensoren** gegebenenfalls Archivierung aktivieren und Messsensoren zuordnen. Mindestens zwei Prognosetage und zwei Tage Aufbewahrung sind für den Tagesvergleich empfohlen; die Standards sieben beziehungsweise 90 Tage sind geeignet.

**Update 0.5.0:** Erweitert die Prognose standardmäßig auf sieben Tage mit GeoSphere Seamless. Unter **Konfigurieren → Prognoseeinstellungen → Prognosezeitraum** sind 1–7 Tage wählbar. Alte Einträge ohne Zeitraumangabe verwenden nach dem Update sieben Tage; bestehende Sensor-IDs, Ist-Sensoren und Archive bleiben erhalten. Nach dem Kopieren der neuen Version Home Assistant vollständig neu starten.

**Update 0.4.1:** Behebt `TypeError: cannot pickle 'mappingproxy' object` beim Start und im Optionsdialog. Den Integrationsordner durch Version 0.4.1 ersetzen und Home Assistant vollständig neu starten. Vorhandene Anlagenkonfigurationen bleiben erhalten.

**Update 0.4.0:** Ergänzt Prognosearchivierung und optionale Ist-Sensoren. Nach dem Kopieren der neuen Version und einem Neustart unter **Konfigurieren → Archiv und Ist-Sensoren** die Sensoren zuordnen. Das Prognosearchiv ist auch für bestehende Anlagen standardmäßig aktiviert; bisherige Prognosen werden nicht rückwirkend importiert.

Zusätzlich sind die Energie-Schnittstelle und **Ertrag heute** enthalten. Home Assistant bietet den PVPROG-Anlageneintrag nach dem Neustart als Solarprognoseanbieter an.

**Update 0.3.1:** Behebt einen Fehler beim Öffnen des Konfigurationsdialogs in HA Core 2026.12.4. Die Koordinatenfelder verwenden freie Dezimalwerte (`step: any`), weil Home Assistants Number-Selector numerische Schritte kleiner als 0,001 ablehnt. Zum Aktualisieren den Ordner `pvprog` ersetzen und Home Assistant neu starten; bereits gespeicherte Anlagendaten bleiben erhalten.

1. `dist/pvprog-home-assistant.zip` entpacken und den enthaltenen Ordner `custom_components/pvprog` nach `/config/custom_components/pvprog` kopieren. `/config` steht für das Konfigurationsverzeichnis deiner Home-Assistant-Installation. Die Datei `manifest.json` muss unmittelbar darin liegen.
2. Home Assistant neu starten. Beim ersten Laden installiert Home Assistant die im Manifest angegebenen Python-Abhängigkeiten; dafür ist Internetzugriff erforderlich.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → PVPROG** öffnen.
4. Standortdaten prüfen, mindestens einen Wechselrichter und eine Modulfläche hinzufügen und anschließend **Speichern** wählen. Jeder Wechselrichter muss mindestens eine zugeordnete Fläche haben.

Der Ordner kann alternativ direkt aus dem Projekt kopiert werden. PVPROG ist eine Custom Integration außerhalb von Home Assistant Core. Bei manuellen Updates den Ordner durch die neue Version ersetzen und Home Assistant neu starten; bei verwalteter Installation übernimmt der Marketplace beziehungsweise HACS diesen Schritt.

Mit **Samba share** kannst du den Ordner nach `\\homeassistant\config\custom_components\pvprog` kopieren. Falls nötig `custom_components` zuerst anlegen; `homeassistant` durch den eigenen Hostnamen oder die IP-Adresse ersetzen. Für Installation und Updates wird nur dieser eine PVPROG-Ordner benötigt.

Beim Speichern wird geprüft, ob passende Voibos-Profile vorhanden sind oder abgerufen werden können. Ein Fehler lässt den Dialog offen; erneutes Speichern wiederholt den Abruf ausdrücklich. Nach dem Speichern startet die erste Wetterabfrage und Berechnung. Schlägt sie fehl, versucht Home Assistant die Einrichtung später erneut; die Fehlermeldung steht im Home-Assistant-Protokoll.

## Anlage einrichten und ändern

Der Standortdialog übernimmt zunächst die Koordinaten und Höhe aus Home Assistant. Die Prognose verwendet für Kalenderkennzahlen die Zeitzone **Europe/Vienna**. Voibos liefert die Geländehöhe für die Berechnung; die eingegebene Standortshöhe bleibt ein Rückfallwert für andere Betriebsarten des Rechenkerns.

Standort und eigene Modulpositionen werden in **WGS84 (EPSG:4326)** als Dezimalgrad angegeben: beispielsweise Breitengrad `48.3069` und Längengrad `14.2858`. UTM-/Gauß-Krüger-Werte sind vorher umzurechnen. Die für Voibos nötige Reihenfolge Längengrad/Breitengrad übernimmt die Integration.

- **Wechselrichter:** Name, AC-Nennleistung in W, Wirkungsgrad in Prozent, DC-Einschaltgrenze und optionale AC-Leistungsbegrenzung. Eine Begrenzung auf 0 W ist möglich.
- **Modulflächen:** Name, Wechselrichter, Leistung in kWp, Neigung, Kompassazimut, Höhe über Gelände, Verluste in Prozent, Temperaturkoeffizient in %/K und Faiman-Montageparameter. Optional eigene Koordinaten aktivieren. Nord entspricht 0°, Ost 90°, Süd 180° und West 270°.
- **Einstellungen:** Prognosezeitraum von 1–7 Tagen zu je 24 Stunden (Standard 7), Aktualisierung alle 5–15 Minuten, Voibos-Gültigkeit (standardmäßig 365 Tage), Wiederholabstand nach Horizontfehlern (24 Stunden) und Profilwahl Gelände, Oberfläche oder kombiniert. Kombiniert verwendet das Maximum beider Profile.
- **Archiv und Ist-Sensoren:** Archiv aktivieren/deaktivieren, Aufbewahrung von 1–365 Tagen (Standard 90 Tage) und optionale Messsensoren der Gesamtanlage auswählen. Anschließend im Anlagenmenü **Speichern** wählen.
- **Automatische Kalibrierung:** Aktivieren/deaktivieren, Lernzeitraum (7–90 Tage, Standard 30), Mindestanzahl geeigneter Tage (3–30, Standard 7, höchstens so groß wie der Lernzeitraum) und optional das Lernen neu beginnen. Anschließend im Anlagenmenü **Speichern** wählen.
- **Strahlungsdiagnose:** Optionale Aufzeichnung der Strahlungsanteile, Bewölkung und berechneten Sonnensichtbarkeit. Standardmäßig deaktiviert. Benötigt ein aktiviertes Archiv; für den Viertelstundenvergleich ist zusätzlich der Ist-Leistungssensor erforderlich.

Über **Konfigurieren** am Integrationseintrag lassen sich die Daten später bearbeiten. Änderungen werden erst beim abschließenden Speichern übernommen. Interne IDs bleiben beim Umbenennen oder Ändern erhalten; bestehende Entitäts-IDs bleiben dadurch stabil. Vor dem Löschen eines Wechselrichters seine Flächen entfernen oder anderen Wechselrichtern zuordnen. Entitäten und zugehörige Geräte gelöschter Flächen beziehungsweise Wechselrichter werden beim erfolgreichen Neuladen bereinigt.

Bestehende Standalone-JSON-Dateien werden nicht automatisch importiert. Die native Integration hat ihre eigene Anlagenkonfiguration. Ein Editor für zusätzliche manuelle Horizontpunkte ist im Dialog noch nicht enthalten.

## Prognosesensoren

Für die **Gesamtanlage**, jeden **Wechselrichter** und jede **Modulfläche** entstehen dieselben Kennzahlen:

| Kennzahl | Einheit / Bedeutung |
|---|---|
| Prognoseleistung | W, erstes 15-Minuten-Intervall der Prognose |
| Ertrag heute | kWh des vollständigen heutigen Kalendertags, einschließlich modellierter vergangener Stunden |
| Energie nächste Stunde | kWh ab Prognosestart |
| Restenergie heute | kWh bis Mitternacht in Europe/Vienna |
| Energie morgen | kWh des nächsten Kalendertags |
| Energie nächste 24 / 48 Stunden | kWh ab Prognosestart |
| Ertrag im Prognosezeitraum | kWh über den gesamten gewählten Zeitraum |
| Ertrag in 2–6 Tagen | kWh des jeweiligen lokalen Kalendertags; zusätzliche Sensoren abhängig vom eingestellten Zeitraum |
| Spitzenleistung | W im Prognosezeitraum |
| Beginn des Spitzenintervalls | Zeitstempel |
| Prognoseintervalle | Anzahl; Attribut `forecast` enthält die Zeitreihe |

Die Kennzahlen beziehen sich auf den im Attribut `forecast_start` angegebenen Berechnungsbeginn und werden beim nächsten Abruf neu berechnet. Sie sind keine laufenden Produktionszähler. Die Energiesensoren haben deshalb keine `state_class` und sind nicht als gemessene Einspeisung für das Energie-Dashboard vorgesehen. Flächenwerte enthalten ihren Anteil an der gemeinsamen AC-Wechselrichterbegrenzung.

Sieben Tage bedeuten 168 Stunden ab Berechnungsbeginn, beispielsweise Dienstag 14 Uhr bis Dienstag der Folgewoche 14 Uhr. Zusätzlich ist der heutige Tag ab lokaler Mitternacht enthalten. Bei sieben Tagen entstehen Tagessensoren bis **Ertrag in 6 Tagen**, bei kürzeren Zeiträumen entsprechend weniger. Beim Verkürzen werden die nicht mehr benötigten zusätzlichen Tagessensoren aus der Registry entfernt; die übrigen Sensor-IDs bleiben stabil. Die Tagesattribute `date`, `period_start`, `period_end` und `complete` kennzeichnen ihren Bezug. Ein angeschnittener letzter Kalendertag erhält keinen vollständigen Tageswert. Seine Intervalle sind trotzdem im Prognoseverlauf enthalten. Bei nur einem Prognosetag kann die Kennzahl für die nächsten 48 Stunden nicht berechnet werden und bleibt leer. Spitzenleistung und Spitzenzeit beziehen sich auf den gesamten eingestellten Zeitraum.

GeoSphere Seamless bevorzugt C-LAEF im Nahbereich und ergänzt später ECMWF. Die Antwort stellt keine verlässliche exakte Zuordnung des Modellübergangs zu einzelnen Intervallen bereit; die Metadaten kennzeichnen den Übergang deshalb als vom Anbieter gesteuert. Mit größerem Vorhersageabstand nimmt die Unsicherheit zu. Die 15-Minuten-Ausgabe verfeinert die zeitliche Integration der PV-Berechnung und erzeugt keine zusätzliche meteorologische Auflösung.

**Ertrag heute** ist eine Ausnahme beim Zeitfenster: Die Berechnung umfasst lokale Mitternacht bis zur nächsten lokalen Mitternacht. Dazu werden auch Wetterdaten für die vergangenen Tagesstunden abgerufen und mit derselben Anlagen- und Horizontkonfiguration berechnet. An Sommerzeitwechseln sind das 23 beziehungsweise 25 Stunden. Der Wert entsteht vollständig aus dem Modell; die ausgewählten Ist-Sensoren werden nicht hineingemischt. Er aktualisiert sich bei jedem Lauf und ist keine vor Tagesbeginn festgehaltene Vorhersage. Der tägliche Prognosevergleich verwendet deshalb ausschließlich die ursprünglichen Zukunftsintervalle eines vor Tagesbeginn archivierten Laufs. Fehlen Wetterdaten für den vollständigen Berechnungszeitraum, wird keine verkürzte Tagesprognose als vollständiger Ertrag ausgegeben.

## Viertelstunden-Wetterarchiv: GHI, DNI, DHI und Bewölkung

Die Prognose zeichnet ihre Wetter-Eingangsdaten unabhängig von der optionalen, umfangreichen Strahlungsdiagnose auf. Unter **Konfigurieren → Archiv und Ist-Sensoren** die **Archivierung aktivieren**, damit jeder Prognoselauf einschließlich seiner Wetterdaten dauerhaft gespeichert wird. Ist-Sensoren und Strahlungsdiagnose sind dafür nicht erforderlich. Es gilt dieselbe Aufbewahrungsdauer wie für das Prognosearchiv.

Jeder Lauf enthält unter `weather_inputs` eine Zeitreihe vollständiger UTC-Viertelstunden für den Berechnungszeitraum einschließlich der modellierten vergangenen Stunden des heutigen Tags:

| Feld | Inhalt |
|---|---|
| `start`, `end` | Eindeutige UTC-Intervallgrenzen |
| `ghi`, `dni`, `dhi` | Die in der Berechnung verwendete mittlere Einstrahlung in W/m² |
| `radiation_model`, `radiation_resolution_minutes` | Tatsächliche Quelle: ICON-D2 mit 15 Minuten oder GeoSphere mit Stundenwerten |
| `cloud_cover` | Gesamtbewölkung von Open-Meteo in Prozent |
| `cloud_cover_low`, `cloud_cover_mid`, `cloud_cover_high` | Bewölkung der einzelnen Höhenlagen in Prozent, soweit geliefert |
| `weather_code`, `weather_condition` | Open-Meteo-WMO-Code und lesbare Kategorie, zum Beispiel 0/`clear`, 1/`mainly_clear`, 2/`partly_cloudy`, 3/`overcast`, 45/`fog` |
| `cloud_time` | Zeitpunkt des Bewölkungs-/Wetterwerts, am Intervallende |
| `cloud_field_models`, `cloud_field_time_basis` | Modell und Zeitbezug für jedes einzelne Bewölkungs-/Wetterfeld |
| `cloud_status` | Datenverfügbarkeit: `complete`, `partial` oder `missing` |

**Unterschiedlicher Zeitbezug:** Ein Strahlungswert für 11:00–11:15 ist ein Mittelwert über diese Viertelstunde. Der zugeordnete Bewölkungsgrad ist ein Momentanwert um 11:15, kein Viertelstundenmittel. Der WMO-Code wird mit seinem Anbieter-Zeitstempel übernommen und niemals numerisch gemittelt: Wolken-/Nebelcodes beziehen sich auf den Zeitpunkt, Niederschlagscodes können das vorangegangene Intervall beschreiben. Er kann auch Nebel, Niederschlag oder Gewitter beschreiben; er ist keine zweite Messung des Bewölkungsgrads.

Open-Meteo wird für Bewölkung und Wettercode direkt im 15-Minuten-API-Raster abgefragt. Im Hybridmodus werden verfügbare ICON-D2-Kontextwerte passend zur aktiven Strahlungsquelle bevorzugt; fehlende Felder kommen aus GeoSphere. Wo auch dort keine Viertelstundenwerte verfügbar sind, wird der Bewölkungsgrad aus Stunden-Momentanwerten interpoliert und ausdrücklich so gekennzeichnet. Bei WMO-Codes wird dann der vorherige Stundenwert übernommen. Nicht verfügbare Werte bleiben unbekannt und werden nicht als 0 % oder klarer Himmel gespeichert.

Ein 15-Minuten-API-Raster garantiert keine native Viertelstundenauflösung des zugrunde liegenden Modells. Die API kann Stundenwerte interpolieren. Die eigentliche native Bewölkungsauflösung wird nicht als bekannt ausgegeben. Die ursprünglichen API-Zeitstempel und validierten Werte bleiben zusätzlich unter `weather_inputs.provider_series` erhalten: `baseline_hourly`, `icon_radiation_15`, `baseline_clouds_15` und `icon_clouds_15`. Ungültige oder fehlende Werte werden als `null` gekennzeichnet. `generated_at`, `fetched_at` und `icon_fetched_at` dokumentieren Prognose- und Abrufzeitpunkte.

Die Wetterdaten sind archivierte **Modell-/Prognoseeingänge**, keine eigenen Wetterstationsmessungen. Sie verändern weder das physikalische PV-Modell noch die Kalibrierung. Ein gespeicherter Prognoselauf bleibt unverändert erhalten, auch wenn spätere Abrufe andere Wetterwerte liefern. Alte Läufe ohne dieses Datenfeld werden nicht nachträglich mit aktuellen Wetterdaten ergänzt.

Am Anlagengerät zeigen die Sensoren **Prognose GHI**, **Prognose DNI**, **Prognose DHI**, **Prognose Bewölkungsgrad** und **Prognose Bewölkungs-/Wetterstatus** die Werte des aktuellen Viertelstundenintervalls. Ihre Attribute enthalten Zeitgrenzen, WMO-Code, Datenquelle und zeitliche Auflösung. Die Werte sind Vorhersagen ohne kumulierende Zustandsklasse.

Über **PVPROG → ⋮ → Diagnose herunterladen** sind die aktuellen Viertelstundenwerte und ursprünglichen API-Reihen auch bei ausgeschalteter Strahlungsdiagnose zugänglich. Der Download enthält bis zu 800 Wetterintervalle; das reicht für den unterstützten Berechnungszeitraum. Das lokale Archiv behält alle Läufe innerhalb der gewählten Aufbewahrung.

Für die vollständige Auswertung aller gespeicherten Läufe eine Kopie von `.storage/pvprog/<Anlagen-ID>/archive.sqlite3` verwenden:

```powershell
python scripts/export-weather.py archive.sqlite3 wetter.csv
python scripts/export-weather.py archive.sqlite3 wetter-aktuell.csv --latest-only
python scripts/export-weather.py archive.sqlite3 wetter.jsonl --format jsonl
```

Jede Exportzeile enthält Lauf-ID, Archiv-/Prognosezeit und Zielintervall. Mehrere Prognosen für dieselbe Viertelstunde bleiben dadurch unterscheidbar. Der Export benötigt weder Ist-Leistung noch bereits berechnete Diagnosevergleiche und liest die Datenbank ausschließlich lesend.

## Optional ICON-D2 und Wettermodellvergleich

Unter **Konfigurieren → Prognoseeinstellungen → Wetterprognose** kannst du zwischen **GeoSphere Seamless (stündlich)** und **ICON-D2 (15 min) + GeoSphere Seamless** wählen. Anschließend in der Anlagenübersicht **Speichern** wählen. Bestehende Anlagen bleiben bei GeoSphere; das Update allein aktiviert ICON-D2 nicht.

Der Hybridmodus fragt GHI (`shortwave_radiation`), DNI (`direct_normal_irradiance`) und DHI (`diffuse_radiation`) als Viertelstundenmittel in W/m² über Open-Meteo ab. Ein Zeitstempel 11:15 beschreibt die vorangegangenen 15 Minuten, 11:00–11:15. Vollständige Strahlungstripel werden innerhalb ihres Viertelstundenintervalls konstant angesetzt. Sonnenstand, Verschattung und PV-Leistung werden weiterhin minütlich berechnet.

Die Zusatzabfrage ist auf höchstens 48 Stunden ab dem aktuellen Viertelstundenraster begrenzt. Die tatsächlich verfügbare Reichweite kann kürzer sein. Fehlende, negative oder ungültige Komponenten führen für das gesamte betroffene Strahlungstripel zum Rückfall auf GeoSphere; die weiteren Tage kommen ebenfalls aus GeoSphere Seamless. Bei einem ICON-Abruffehler bleibt die vollständige GeoSphere-Prognose verfügbar und der Prognosestatus wird eingeschränkt. Es werden keine ICON-Werte über ihren gültigen Zeitraum hinaus fortgeschrieben. Die sieben Tage und die Energie-Schnittstelle bleiben nutzbar.

Temperatur und Wind stammen auch im Hybridmodus aus GeoSphere Seamless. Der Leistungsvergleich untersucht damit den Einfluss der Strahlungsdaten. Bewölkung und WMO-Status werden separat aufgezeichnet; ihre Herkunft steht je Intervall im Wetterarchiv. Open-Meteo kann unter `dwd_icon_d2` auch ICON-D2-RUC-Daten verwenden. Diese Anbieterauswahl wird gekennzeichnet; ein nicht gelieferter Modelllaufzeitpunkt wird nicht als bekannt ausgegeben. Ein 15-Minuten-API-Raster ist außerdem keine Garantie für unabhängige native Vorhersagen jeder Größe: DNI wird vom Anbieter aus direkter Strahlung und Sonnengeometrie abgeleitet. Quellen: [DWD-Modelle und Strahlungsparameter](https://open-meteo.com/en/docs/dwd-api).

**GeoSphere-Referenzprognose parallel berechnen** aktiviert im Hybridmodus eine zweite Berechnung mit derselben Anlagenkonfiguration, demselben Horizont und identischem Ausgabezeitraum. Diese Option ist voreingestellt; sie hat im reinen GeoSphere-Modus keine Wirkung. Beide Varianten werden für den Vergleich **vor der automatischen AC-Korrektur** gespeichert. Aktive Standortparameter werden je Strahlungsmodell bereits in der DC-Berechnung angewendet; `model_comparison.basis` kennzeichnet diesen Fall als `physical_calibrated_AC_same_issue_time_and_geometry`. Die gewöhnlichen Prognosesensoren und das Energie-Dashboard verwenden zusätzlich die gegebenenfalls gelernte AC-Korrektur. Ein Wechsel des Wettermodus trennt die Kalibrierung von bisherigen Lerndaten; vorhandene Archive werden nicht gelöscht. Das Abschalten des Parallelvergleichs allein setzt die Kalibrierung nicht zurück.

Bei aktivem Hybridmodus entstehen am Anlagengerät zusätzliche Sensoren:

| Sensor | Bedeutung |
|---|---|
| Status Wettermodellvergleich | Aktiv, deaktiviert, wartend oder Rückfall auf GeoSphere |
| Hybrid-Rohprognose heute | Modellprognose vor automatischer AC-Korrektur; aktive Standortparameter enthalten |
| GeoSphere-Rohprognose heute | Entsprechende reine GeoSphere-Prognose aus derselben Berechnung |
| Rohprognosedifferenz heute | Hybrid minus GeoSphere, kWh; noch keine Bewertung anhand von Ist-Daten |
| Hybrid-Rohabweichung gestern | Ist-Ertrag minus Hybridprognose vor automatischer AC-Korrektur, kWh |
| GeoSphere-Rohabweichung gestern | Derselbe Ist-Ertrag minus GeoSphere-Prognose vor automatischer AC-Korrektur, kWh |
| Verringerung absoluter Fehler gestern | Absoluter GeoSphere-Fehler minus absoluter Hybridfehler, kWh; positiv bedeutet eine Verbesserung |
| Wettermodellvergleich Verlauf | Standardmäßig deaktiviert; Attribut `forecast` enthält beide Rohleistungsreihen in W mit identischen Intervallen |

Für Tagesfehler müssen **Archivierung**, ein geeigneter **Ist-Sensor** und der **Parallelvergleich** aktiviert sein. Bewertet wird ein vollständiger Kalendertag aus einem bereits **vor Tagesbeginn** archivierten Prognoselauf. Nach Aktivierung tagsüber sind daher normalerweise erst die folgenden vollständig prognostizierten Tage vergleichbar. Die gleichen Messqualitätsregeln gelten für beide Varianten. Fehlen verlässliche Ist-Daten, bleiben beide Fehler unbekannt. Historische Vergleiche ohne aufgezeichnete Referenz werden nicht nachträglich rekonstruiert.

Die Attribute der Tagesvergleichssensoren und des Tagesvergleich-Verlaufs enthalten `model_comparison`, unter anderem die beiden Tagesprognosen, Fehler und `icon_minutes`. Letzteres zeigt, wie viele Minuten des Tages tatsächlich ICON-Strahlungswerte nutzten. Ohne ICON-Anteil wird der Vergleich als `fallback` gekennzeichnet. Bei gleicher Wettergrundlage ist keine Aussage über einen Vorteil von ICON möglich.

Mit zusätzlich aktivierter **Strahlungsdiagnose** wird auch die GeoSphere-Rohleistung für jede vergleichbare feste Viertelstunde aufgezeichnet. Zu den Diagnosewerten kommen `geosphere_raw_forecast_power_w`, `geosphere_raw_error_w` und `raw_absolute_error_improvement_w`. Die Gruppenauswertung für sichtbare, verdeckte und wechselnde Sonne enthält die MAE beider Rohprognosen über dieselben gültigen Intervalle (`geosphere_raw_mae_w`, `hybrid_raw_paired_mae_w`, `raw_mae_improvement_w`). Die Werte sind über den Diagnose-Download und den CSV-Export verfügbar.

Der Diagnose-Download enthält die Modellvergleichsprognosen für bis zu 192 Intervalle je Variante sowie die Tagesauswertung. Im lokalen Archiv bleiben die vollständigen Prognosezeiträume innerhalb der gewählten Aufbewahrung erhalten. Quellen und tatsächliche 15-/60-Minuten-Strahlungsabschnitte stehen unter `weather.radiation_segments`. Die Parallelberechnung benötigt zusätzliche Rechenzeit und Archivspeicher. Die großen Zeitreihensensoren sollten bei Aktivierung vom Home-Assistant-Recorder ausgeschlossen werden.

## Energie-Dashboard

PVPROG enthält die von Home Assistant automatisch erkannte Energie-Plattform. Sie liefert über `async_get_solar_forecast` eine stündliche Zeitreihe in Wh unter `wh_hours`. Der heutige Tagesverlauf und die weitere Prognose bis zum gewählten Ende werden ohne Überlappung verbunden; Intervalle über Stundengrenzen werden anteilig aufgeteilt. Die Zeitstempel sind in UTC und bleiben beim Sommerzeitwechsel eindeutig. Die Schnittstelle liefert auch die zusätzlichen Tage; welche davon sichtbar sind, bestimmt die jeweilige Ansicht des Energie-Dashboards.

Nach dem Update:

1. Home Assistant vollständig neu starten und warten, bis PVPROG erfolgreich geladen ist.
2. Die Konfiguration des **Energie-Dashboards** öffnen, beispielsweise über **Einstellungen → Dashboards → Energie**.
3. Unter der Solarproduktion den vorhandenen Eintrag bearbeiten oder einen hinzufügen. Als Erzeugung den tatsächlichen PV-Ertragszähler verwenden.
4. Im Abschnitt für die Solarprognose den **PVPROG-Anlageneintrag mit deinem Anlagennamen** auswählen und speichern.

Eine zweite Prognoseintegration oder REST-Sensoren sind dafür nicht erforderlich. Die Zuordnung wird nicht automatisch in vorhandene Energie-Einstellungen geschrieben. Bei mehreren Solarproduktionszählern die Gesamtanlagenprognose nur einmal zuordnen, damit sie nicht mehrfach addiert wird. Die Ist-Sensorauswahl im PVPROG-Konfigurationsdialog steuert das lokale Archiv; sie ersetzt die Zuordnung des gemessenen Ertragszählers im Energie-Dashboard nicht.

Bei fehlender oder veralteter Prognose liefert die Schnittstelle keine nutzbare Zeitreihe. Die Prognosekurve im Energie-Dashboard wird durch Home Assistant aktualisiert; das PVPROG-Archiv ist dafür nicht erforderlich und darf deaktiviert sein.

Der Sensor **Prognoseintervalle** ist standardmäßig deaktiviert. Bei Bedarf unter den Entitäten des jeweiligen Geräts aktivieren. Sein Attribut `forecast` enthält je nach Zeitraum 96–672 Einträge mit `start`, `end`, `power_w` und `energy_kwh`. Die Zeitreihe kann für eigene Diagramme verwendet werden. Bei aktivierter Zeitreihe empfiehlt es sich, diese Entitäten von der Recorder-Aufzeichnung auszuschließen, damit die großen Attribute nicht dauerhaft archiviert werden.

Am Anlagengerät kommen **Letzte Berechnung**, **Prognosestatus** und die Schaltfläche **Voibos-Horizont aktualisieren** hinzu. Der Status kennzeichnet die Verwendung eines veralteten Horizontcaches und enthält Warnungen. Die Schaltfläche erzwingt einen Horizontabruf; Wetterdaten und Prognose werden anschließend ebenfalls aktualisiert.

Bei einem Aktualisierungsfehler werden Prognosesensoren als nicht verfügbar markiert. Auch ohne abgeschlossenen Abruf wird ihre Gültigkeit minütlich geprüft: Wetterdaten über 30 Minuten, ein abgelaufener Prognosezeitraum oder ein Prognosestart vom vorherigen lokalen Kalendertag führen zur Nichtverfügbarkeit. So bleibt nach Mitternacht kein Wert für „heute“ vom Vortag stehen.

## Täglicher Prognosevergleich

Am Gerät der **Gesamtanlage** entstehen diese zusätzlichen Sensoren. Die Ist-Sensorauswahl bezieht sich auf die Gesamtanlage; für einzelne Wechselrichter oder Modulflächen werden keine Messwerte abgeleitet.

| Sensor | Bedeutung |
|---|---|
| Prognose gestern zum Tagesbeginn | Vollständiger Tagesertrag aus dem letzten geeigneten archivierten Lauf, kWh |
| Ist-Ertrag gestern | Tageserzeugung aus vollständiger Messaufzeichnung, kWh |
| Ertragsabweichung gestern | Ist-Ertrag minus Prognose, kWh |
| Ertragsabweichung gestern in Prozent | 100 × (Ist-Ertrag − Prognose) / Prognose |
| Messabdeckung gestern | Anteil des Tages mit auswertbaren Messintervallen, % |
| Status Tagesvergleich | Ergebnis oder Grund für einen fehlenden Vergleich |
| Tagesvergleich Verlauf | Anzahl erfolgreicher Vergleiche unter den letzten 14 ausgewerteten Tagen; diese stehen im Attribut `days`. Standardmäßig deaktiviert. |

Beispiel: 20 kWh Prognose und 22 kWh Ist-Ertrag ergeben **+2 kWh / +10 %**. Bei 18 kWh Ist-Ertrag sind es **−2 kWh / −10 %**. Bei einer Prognose von 0 kWh bleibt die prozentuale Abweichung unbekannt; der absolute Fehler kann berechnet werden. Diese Sensoren sind Tageswerte ohne kumulierende `state_class`. Für die Solarproduktion im Energie-Dashboard bleibt der tatsächliche Erzeugungszähler zuständig.

**Referenzprognose:** Der ausgewählte Lauf muss sowohl vor beziehungsweise genau bei lokaler Mitternacht erstellt als auch bereits archiviert worden sein und den folgenden Kalendertag vollständig mit seinen ursprünglichen Zukunftsintervallen abdecken. Maßgeblich ist der neueste geeignete Erstellungszeitpunkt. Nachträglich berechnete vergangene Stunden aus **Ertrag heute** werden ausgeschlossen. Die Attribute enthalten Datum, Tagesgrenzen, Prognose-ID, Erstellungs-/Archivzeit und zeitlichen Vorlauf. Die Tage folgen der Anlagenzeitzone, einschließlich 23-/25-Stunden-Tagen beim Sommerzeitwechsel.

**Ist-Ertrag:** Ein vollständig aufgezeichneter Energiezähler wird bevorzugt. Andernfalls verwendet die Auswertung eine vollständig aufgezeichnete Leistungskurve und integriert diese nach der Trapezregel; kW-Messwerte werden zuvor in W umgerechnet. Zählerstände werden in kWh ausgewertet. Messreihen verschiedener Entitäts-IDs werden nicht verbunden. Mehrere gleichzeitig vollständige Quellen derselben Art ergeben einen mehrdeutigen Vergleich.

Bei **Leistung** werden nur zusammenhängende Intervalle zwischen gültigen, nicht negativen Messwerten im Abstand von höchstens fünf Minuten ausgewertet. `unknown`, `unavailable`, ungültige Einheiten und größere Messlücken werden nicht überbrückt. Die letzte Quellenmeldung muss höchstens 30 Minuten alt sein. Ein über Nacht nicht weiter meldender Leistungssensor kann deshalb eine unvollständige Messabdeckung verursachen; ein Erzeugungszähler ist vorzuziehen.

Bei **kumulativen Erzeugungszählern** (`total` oder `total_increasing`) kann ab Version 0.8.1 eine kurze Lücke überbrückt werden. Ab Version 0.9.0 lässt sich der maximale Abstand zweier gültiger Stände unter **Archiv und Ist-Sensoren → Maximale Zählerlücke** auf **5–180 ganze Minuten** einstellen; Standard sind 30 Minuten. Fehlende Aufzeichnungen sowie `unknown`, `unavailable` und fehlende Entitäten dürfen dazwischen liegen. Der Zähler muss monoton weiterlaufen, beide Endpunkte müssen dieselbe Zählerart besitzen und dürfen keine Änderung von `last_reset` zeigen. Ein in den Zwischenwerten sichtbarer Wechsel der Zählerart, Einheit oder Rücksetzungskennung verhindert die Überbrückung. Ungültige numerische Werte, negative Stände und widersprüchliche gleichzeitige Messungen werden nicht übersprungen. Messreihen unterschiedlicher Entitäts-IDs werden weiterhin nicht verbunden.

Innerhalb eines Tages enthält die Zählerdifferenz die in der Lücke erzeugte Energie bereits; eine angenommene Leistungskurve ist dafür nicht nötig. Beispiel: 100,0 kWh um 12:00 Uhr, vorübergehend `unavailable`, 101,2 kWh um 12:20 Uhr ergeben weiterhin 1,2 kWh Erzeugung. Eine unbemerkte Rücksetzung mit anschließendem Aufholen lässt sich aus Endpunkten allein nicht beweisen oder ausschließen; erkennbare Rücksetzungen werden deshalb nicht über eine Lücke hinweg geschätzt.

Längere Lücken über Mitternacht werden nicht überbrückt, weil ihre Energie nicht eindeutig einem Kalendertag zugeordnet werden kann. An Tagesgrenzen bleibt nur die bereits bei normalem Abtastabstand verwendete kurze lineare Zuordnung bis **fünf Minuten** erlaubt, wenn monotone Zählerstände ohne Rücksetzungshinweis die Grenze einschließen. Fehlende Randwerte oder größere Lücken lassen den Tag unvollständig. Diese kurze Grenzzuordnung ist eine Näherung.

Die Energie und Abweichung werden nur bei vollständiger zeitlicher Zuordnung des Tages ausgegeben; bei Zählern kann diese zulässige Überbrückungen enthalten. Ein Teil-Ertrag bleibt als Diagnose im Attribut `actual.partial_energy_kwh` erhalten.

**Optionale Prozentgrenze:** Unter **Mindestabdeckung ohne Zählerüberbrückung** kann zusätzlich ein Wert von 0–100 % gewählt werden; **0 = aus** erhält das bisherige Verhalten. Beispielsweise verlangt **97 %**, dass mindestens 97 % des Tages ohne zusätzliche Zählerüberbrückungen abgedeckt sind. Die übrigen höchstens 3 % müssen trotzdem vollständig durch zulässige Zählerdifferenzen abgedeckt sein. Es genügt nicht, nur 97 % zeitlich zuordnen zu können; eine Hochrechnung fehlender Energie erfolgt nicht. Bei einem normalen 24-Stunden-Tag entsprechen 3 % 43 Minuten und 12 Sekunden, an 23-/25-Stunden-Tagen entsprechend weniger/mehr. Jede einzelne Überbrückung muss zusätzlich unter der eingestellten maximalen Dauer bleiben. Mehrere kurze Lücken können gemeinsam die Prozentgrenze überschreiten.

Für eine verlässliche minütliche Aufzeichnung sind beispielsweise 30 Minuten Maximaldauer und 97 % Mindestabdeckung eine mögliche zusätzliche Qualitätskontrolle. Bei kumulativen Zählern enthält auch eine überbrückte Differenz bereits die erzeugte Energie; die Prozentgrenze begrenzt deshalb die Häufigkeit/Dauer von Aufzeichnungsunterbrechungen und ist kein direkter prozentualer Energiefehler. Der Grenzwert wird vor dem Runden der angezeigten Abdeckung geprüft.

Ist zwar die gesamte Tagesenergie zugeordnet, aber die Mindestabdeckung nicht erreicht, lautet der Status **Zählerabdeckung unter Mindestwert** (`insufficient_counter_coverage`). Dann bleiben Ist-Tageswert und Fehler leer; die bereits berechnete Energie steht unter `actual.partial_energy_kwh`. Eine vollständig gültige Leistungskurve kann weiterhin als alternative Ist-Quelle dienen. Die Prozentgrenze gilt ausschließlich für die kumulative Zählerauswertung, nicht für Leistungsintegration oder den Viertelstunden-Diagnosevergleich.

Zusätzliche Attribute unter `actual` machen die Herkunft sichtbar:

| Attribut | Bedeutung |
|---|---|
| `coverage_percent` | Auswertbare Tagesabdeckung einschließlich zulässiger Überbrückungen |
| `observed_coverage_percent` | Abdeckung ohne die zusätzlich überbrückten Zählerintervalle |
| `counter_gap_bridged_count` | Anzahl der überbrückten Zählerintervalle |
| `counter_gap_bridged_seconds` | Dem Tag zugeordnete Dauer dieser Intervalle in Sekunden |
| `counter_gap_longest_seconds` | Längster Abstand zwischen den gültigen Endpunkten einer Überbrückung |
| `counter_gap_boundary_interpolations` | Anzahl kurzer Überbrückungen mit anteiliger Zuordnung an einer Tagesgrenze |
| `counter_gap_limit_seconds` | Eingestellte Grenze für Zählerüberbrückung in Sekunden |
| `min_observed_coverage_percent` | Eingestellte Mindestabdeckung ohne zusätzliche Überbrückung |
| `time_coverage_complete` | Ob die Tagesenergie zeitlich vollständig zugeordnet werden konnte |
| `quality_passed` | Ob die optionale Mindestabdeckung eingehalten wird |
| `quality_reason` | Bei Unterschreitung: `observed_coverage_below_minimum` |

Rücksetzungen von `total_increasing` auf genau 0 und Rücksetzungen mit einem passenden, geänderten `last_reset` werden berücksichtigt. Ein positiver Zählerstand nach einem nicht erklärten Rücksprung ist mehrdeutig und erzeugt eine Messlücke. Die Differenzbildung kann ungemessene Energie zwischen dem letzten Wert und einer Rücksetzung nicht wiederherstellen; kurze Intervalle um Rücksetzungen und Mitternacht werden näherungsweise zugeordnet. `actual.method`, `actual.entity_id`, `actual.counter_resets` und `actual.ambiguous_resets` machen die Herkunft und Rücksetzungen sichtbar.

**Zeitpunkt und Verlauf:** Die Auswertung läuft beim Laden und anschließend spätestens alle 15 Minuten. Ab Mitternacht gelten die Sensoren für den gerade abgeschlossenen Tag; die ersten fünf Minuten dienen als Wartezeit für den Messwert nach der Tagesgrenze. In dieser Zeit steht der Status auf „Tagesabschluss ausstehend“. Danach zeigt ein unvollständiger Tag keine Abweichung. Nach dem Update werden vorhandene archivierte Tage automatisch nachberechnet. Erfolgreiche Ergebnisse bleiben bei gleichbleibenden Qualitätsregeln mit ihrer ursprünglichen Referenz gespeichert. Unvollständige Ergebnisse der letzten drei abgeschlossenen Tage werden erneut geprüft. Ältere unvollständige Ergebnisse werden beim Wechsel von der alten Auswertungsregel einmal erneut berechnet und danach wieder gespeichert. Dafür müssen Prognose und Ist-Daten noch vorhanden sein. Das Feld `actual_evaluation_version: 3` kennzeichnet die ab Version 0.9.0 verwendete Auswertung; Datenbank- und Vergleichsschema bleiben Version 1. Die Aufbewahrung der Tagesergebnisse richtet sich nach dem Tagesende und der eingestellten Archivfrist.

**Änderung der Qualitätsregeln:** Nach dem Speichern einer anderen Lückendauer oder Mindestabdeckung werden vorhandene Tagesvergleiche mit diesen Regeln neu ausgewertet, soweit die Eingabedaten noch vorliegen. Eine bereits verwendete Prognosereferenz wird dabei bevorzugt beibehalten; eine Qualitätsänderung sucht keinen günstigeren Prognoselauf. Frühere Ergebnisse bleiben pro Tag und Regelkombination in `daily_comparison_history` erhalten. Beim Zurückwechseln auf eine frühere Regel wird ein bereits erfolgreich abgeschlossenes Ergebnis dieser Regel wiederverwendet. `daily_comparisons` enthält jeweils das aktuell ausgewählte Ergebnis; die Kalibrierung verwendet nur erfolgreiche Ergebnisse der aktiven Auswertung. Bereits erfolgreiche ältere Ergebnisse ohne gespeicherte Regel gelten als Standard 30 Minuten / 0 %. Die Historie hat dieselbe Aufbewahrungsfrist wie die Tagesvergleiche.

| Status | Bedeutung |
|---|---|
| `ok` | Vollständiger Vergleich |
| `no_forecast` | Kein vor Tagesbeginn archivierter Lauf deckt den Tag vollständig ab |
| `no_actuals` | Keine Ist-Aufzeichnungen für den Tag |
| `incomplete_actuals` | Messlücken, veraltete Leistungsmeldungen oder nicht eindeutig behandelbare Rücksetzungen |
| `insufficient_counter_coverage` | Tagesenergie vollständig zugeordnet, aber zu wenig Abdeckung ohne Zählerüberbrückung |
| `ambiguous_actuals` | Mehrere vollständige Messreihen derselben Art |
| `invalid_forecast` | Passende Archivkandidaten sind beschädigt oder enthalten ungültige Intervalle |
| `archive_disabled` | Archivierung deaktiviert |
| `archive_error` | Archiv oder Auswertung konnte nicht gelesen beziehungsweise geschrieben werden |
| `pending` | Tagesabschluss ausstehend |

Für erste Ergebnisse muss vor einem Tagesbeginn eine vollständige Prognose archiviert worden sein und anschließend ein ganzer Tag an Ist-Daten vorliegen. Eine Erstinstallation am Nachmittag liefert deshalb üblicherweise erst am übernächsten Morgen einen vollständigen Vergleich. Mindestens zwei Prognosetage und zwei Tage Aufbewahrung einstellen; bei nur einem rollierenden Prognosetag kann die Referenz den nächsten Kalendertag nicht sicher abdecken. Bereits vorhandene vollständige Archive können sofort Ergebnisse liefern. Fehlende Aufzeichnungen werden nicht aus dem Home-Assistant-Recorder importiert. Die automatische Kalibrierung verwendet diese abgeschlossenen Vergleiche unter den folgenden zusätzlichen Bedingungen.

Ein bereits geladener Tagesvergleich bleibt bei einem aktuellen Wetterabruf-Fehler verfügbar. Unmittelbar nach Mitternacht wird kein älteres Tagesergebnis als „gestern“ angezeigt. Der optionale Verlaufssensor kann in den Entitätseinstellungen aktiviert werden; für langfristige Diagramme lassen sich auch die täglichen Abweichungssensoren im Home-Assistant-Recorder aufzeichnen.

## Kalibrierparameter je Wettermodell

Ab Version 0.12.0 lassen sich physikalische Korrekturen pro Anlage speichern. Ab 0.12.1 heißt der Menüpunkt **Konfigurieren → Kalibrierparameter je Wettermodell**. Die Parameter benötigen keine Ist-Sensoren und kein aktiviertes Archiv. Ein Home-Assistant-Konfigurationseintrag gehört zu einem Standort; seine Werte werden nicht auf andere Anlagen übertragen.

1. **Standortparameter aktivieren** und unter **Wettermodell** entweder **ICON-D2** oder **GeoSphere Seamless / Fallback** wählen.
2. Unter **Direktfaktor und Diffusfaktor** die beiden Faktoren bearbeiten.
3. Unter **Freigabeverzögerungen je Strang** die Stränge nacheinander auswählen und ihre **Freigabeverzögerung (Minuten)** nach dem geometrischen Schattenende eingeben. Bei der analysierten Anlage sind dies die Verzögerungen für MPP1 (7,4 kWp) und MPP2 (4,44 kWp).
4. Zur Übersicht zurückkehren, gegebenenfalls das andere Wettermodell bearbeiten und abschließend **Speichern** wählen.

Bei zwei Modulflächen sind dies vier Parameter je Wettermodell: zwei gemeinsame Strahlungsfaktoren und zwei Verzögerungen. Bei weiteren Flächen bekommt jede eine eigene Verzögerung. Ohne Profil gilt Faktor 1 und Verzögerung 0. Andere Standorte beginnen deaktiviert und neutral. Für die analysierte Referenzanlage werden die folgenden Werte nur dann angeboten, wenn Standort und physikalische Anlagenkonfiguration übereinstimmen; Namen und interne IDs dürfen abweichen. Die Werte werden erst durch Speichern übernommen, nicht automatisch beim Update aktiviert.

| Parameter | ICON-D2 | GeoSphere / Fallback |
|---|---:|---:|
| Direktfaktor | 1,057730 | 1,010268 |
| Diffusfaktor | 0,884272 | 0,682374 |
| Freigabeverzögerung 7,4-kWp-Fläche | 29,4815 min | 29,2363 min |
| Freigabeverzögerung 4,44-kWp-Fläche | 15,3937 min | 15,2256 min |

Diese Referenzwerte stammen aus der Prüfung 2026 mit 24 Stunden Vorlauf und Ausschluss der gemeldeten Schneetage. Sie sind keine allgemeingültigen ICON-/GeoSphere-Korrekturen und kein gesonderter Nachweis für andere Prognoseabstände oder RUC-Läufe.

Die Auswahl richtet sich minütlich nach der tatsächlich verwendeten **Strahlungsquelle**, nicht allein nach der Einstellung des Wettermodus. Sobald ICON-Strahlung fehlt oder dessen Kurzfristbereich endet, werden die GeoSphere-Parameter verwendet. Unbekannte oder synthetische Wettermodelle bleiben neutral. Ein Wettermodellwechsel startet die Freigabeverzögerung nicht neu. Auch bei einer Prognose, die mitten in einer Sonnenphase beginnt, berücksichtigt die Berechnung die vorausgehende geometrische Sichtbarkeit. Gelände- und Oberflächenhorizont bleiben vollständig erhalten.

Der Direktfaktor verändert direkte Einstrahlung vor IAM und Modultemperaturberechnung. Der Diffusfaktor wird abhängig vom Anteil DHI/GHI eingeblendet: bis 0,3 neutral, ab 0,8 vollständig, dazwischen linear. Die Verzögerung sperrt direkte und zirkumsolare Einstrahlung bis zur durchgehenden Sichtbarkeit über die eingestellte Dauer. Bodenreflexion wird nicht mit diesem Faktor skaliert. Daraus werden Modultemperatur und DC-Leistung neu berechnet; erst anschließend folgen Wechselrichterwirkungsgrad und AC-Begrenzung. Wetterarchiv und API-Originalwerte bleiben unverändert.

Die verwendeten Profile stehen in der Prognose und im Diagnose-Download unter `radiation_calibration`. Die automatische Tageskalibrierung darunter korrigiert zusätzlich die AC-Prognose. Änderungen aktiver Standortparameter erzeugen einen neuen Lernkontext; bisherige automatische AC-Faktoren werden dadurch nicht auf die geänderte Physik übertragen. Änderungen an Standort, Modulflächen, Wechselrichtern oder Horizontprofil deaktivieren bestehende Standortparameter im Einstellungsdialog, damit sie geprüft und bei Bedarf neu aktiviert werden können. Eine reine Umbenennung verändert die Physik nicht.

Im Standalone-Betrieb stehen die Werte in der Anlagenkonfiguration, beispielsweise:

```json
"radiation_calibration": {
  "enabled": true,
  "profiles": {
    "dwd_icon_d2": {
      "beam_gain": 1.057729673027772,
      "diffuse_gain_diffuse_rich": 0.8842718401914362,
      "release_minutes": {"mpp1": 29.481461376349895, "mpp2": 15.39369890986229}
    },
    "geosphere_seamless": {
      "beam_gain": 1.0102680227156133,
      "diffuse_gain_diffuse_rich": 0.6823739615987117,
      "release_minutes": {"mpp1": 29.23630659979275, "mpp2": 15.225565373060046}
    }
  }
}
```

Die Flächen-IDs müssen zu `arrays` dieser Anlage passen. Die Einstellungen gelten für deren Standort; für einen weiteren Standort wird eine eigene Konfiguration angelegt.

<a id="automatische-kalibrierung"></a>

## Automatische AC-Korrektur

Die Kalibrierung ist ab Version 0.7.0 standardmäßig aktiviert, auch für vorhandene Einträge. Sie schätzt eine systematische Abweichung der **Gesamtanlage** aus vergangenen, vollständig ausgewerteten Tagen. Ein Faktor größer als 1 erhöht die Prognose, ein Faktor kleiner als 1 senkt sie. Die aktuellen Ist-Messwerte werden nicht direkt in heutige Prognoseintervalle eingesetzt.

**Bedienung:** Unter **Konfigurieren → Automatische Kalibrierung** aktivieren/deaktivieren, den Lernzeitraum und die Mindestanzahl einstellen. Standard sind **mindestens sieben geeignete Tage innerhalb der letzten 30 abgeschlossenen Kalendertage**. Die Tage müssen nicht aufeinanderfolgen. Das Archiv und mindestens ein geeigneter Ist-Sensor müssen aktiviert sein. Die Aufbewahrung sollte länger als der Lernzeitraum sein, damit auch die Referenzprognose vor dem ältesten Tag erhalten bleibt; die voreingestellten 90 Tage sind für den 30-Tage-Lernzeitraum ausreichend.

**Geeignete Tage:** Grundlage sind vollständige Vergleiche mit Status `ok`, einer vor Tagesbeginn archivierten Referenz und vollständiger zeitlicher Ist-Zuordnung einschließlich zulässiger Zählerüberbrückungen. Der referenzierte Prognoselauf muss noch im Archiv liegen. Anlagenparameter, Horizontprofil, Wettermodell und verwendete Messquelle müssen zur aktuellen Konfiguration passen. Umbenennungen, Aktualisierungsintervalle und Änderungen des Prognosezeitraums beginnen das Lernen nicht neu. Änderungen etwa an Modulleistung, Neigung, Verlusten oder Wechselrichtergrenzen schließen frühere unpassende Konfigurationen aus. Ein geänderter Ist-Sensor wird nicht mit einer früheren Entitäts-ID vermischt. Ein Energiezähler wird wie beim Tagesvergleich bevorzugt; eine vollständige Leistungskurve kann ebenfalls zum Lernen dienen. Die Näherungen rund um Zählerrücksetzungen gelten weiterhin.

Der unkorrigierte Tagesertrag muss mindestens **1 kWh** betragen. Tage mit einem Verhältnis Ist/Rohprognose außerhalb von **0,25–4,0** werden ausgeschlossen, ebenso unvollständige, ungültige oder mehrdeutige Messungen. Nullerträge und extrem kleine Prognosen verändern dadurch den Faktor nicht. Der Zähler „Lerntage“ zeigt nur die nach diesen Filtern verwendeten Tage; ein formal vollständiger Tagesvergleich muss nicht zum Lernen geeignet sein.

**Berechnung:** Jeder geeignete Tag trägt einmal das Verhältnis `Ist-Ertrag / unkorrigierter Prognoseertrag` bei. Aus diesen Verhältnissen wird der Median gebildet. Bei `n` Lerntagen lautet der gedämpfte Faktor `Median^(n / (n + 7))`; anschließend wird auf **0,70–1,30** begrenzt. Beispiel: Ein Median von 1,20 ergibt bei sieben Tagen einen Faktor von ungefähr 1,095. Diese Dämpfung reduziert den Einfluss kurzer Lernphasen. Bis die Mindestanzahl erreicht ist, gilt Faktor **1,00**. Der Faktor wird bei jedem erfolgreichen Prognoselauf aus dem aktuellen Lernzeitraum neu bestimmt; neue Tagesvergleiche stehen spätestens nach der nächsten 15-Minuten-Auswertung zur Verfügung. Fallen ältere Tage aus dem Zeitraum, kann der Status wieder in die Lernphase wechseln.

**Wirkung:** Der Faktor korrigiert die modellierte AC-Leistung. Pro Wechselrichter bleiben die konfigurierte AC-Nennleistung und eine optionale Leistungsbegrenzung wirksam, auch bei einer Begrenzung auf 0 W. Die korrigierten Anteile der Modulflächen werden proportional zugeordnet; sie sind keine unabhängig aus Flächenmessungen gelernten Faktoren. DC-Modellwerte bleiben unverändert. Aus den korrigierten Intervallen werden alle Energie- und Leistungssensoren, Tageswerte und Spitzenwerte neu berechnet. Die Energie-Schnittstelle verwendet dieselbe korrigierte Zeitreihe. Auch der modellierte vollständige **Ertrag heute** erhält den aktuellen Faktor. Wegen der Wechselrichterbegrenzung muss die Energie nicht exakt um den nominellen Faktor steigen.

**Nachvollziehbarkeit und Neustart:** Im archivierten Prognosedokument stehen die angewendete Korrektur und die Lerntage unter `calibration`; die ursprünglichen Intervalle und Summen bleiben unter `uncalibrated` erhalten. Für das Lernen wird stets diese Rohprognose verwendet. Ältere Archive ohne Kalibrierung gelten als Rohprognosen. Der Tagesvergleich bewertet weiterhin die tatsächlich ausgegebene Prognose, also ab Aktivierung die korrigierte Prognose; abgeschlossene Vergleiche werden nicht nachträglich umgeschrieben. Ein HA-Neustart rekonstruiert die Kalibrierung aus dem Archiv. Es werden keine Produktionsmesswerte an Wetter- oder Horizontanbieter übertragen.

Mit **Lernen beim Speichern neu beginnen** werden nur Tage berücksichtigt, deren lokaler Tagesbeginn nach dem gespeicherten Neustartzeitpunkt liegt. Archive und frühere Vergleiche bleiben erhalten. Der Faktor bleibt zunächst 1, bis genügend neue vollständige Tage vorliegen. Das ist beispielsweise nach einer nicht durch Parameter abgebildeten Anlagenänderung oder einer neuen Horizontgrundlage sinnvoll. Durch Deaktivieren erhältst du wieder die physikalische Rohprognose.

Am Anlagengerät entstehen drei zusätzliche Diagnosesensoren:

| Sensor | Bedeutung |
|---|---|
| Kalibrierungsfaktor | Angewendeter Multiplikator, ohne Einheit |
| Kalibrierung Lerntage | Anzahl der aktuell verwendeten geeigneten Tage |
| Kalibrierungsstatus | `active`/Aktiv, `learning`/Lernphase, `disabled`/Deaktiviert, `archive_disabled`/Archiv deaktiviert oder `archive_error`/Archivfehler |

Die Attribute enthalten Methode, Grenzen, Median und Dämpfung bei aktiver Kalibrierung sowie die letzten bis zu 14 verwendeten Tage mit Rohprognose und Ist-Ertrag. Im Prognosearchiv ist die vollständige verwendete Stichprobe gespeichert. Bei einem Archivfehler fällt die Korrektur auf 1 zurück, während eine erfolgreiche Modellprognose verfügbar bleibt; der Prognosestatus kennzeichnet den Fehler.

Die Kalibrierung kann systematische Ertragsabweichungen verringern; sie korrigiert weder den zeitlichen Verlauf einzelner Wolken noch Schnee oder ungeplante Abschaltungen gezielt. Dauerhafte Abregelung, Sensordefekte oder falsche Messgrößen können auch bei robusten Filtern das Lernen beeinflussen. Bei solchen Änderungen das Lernen deaktivieren oder anschließend neu beginnen. Eine bessere Genauigkeit ist anhand späterer Tagesvergleiche zu prüfen.

## Optionale Strahlungsdiagnose

Der Diagnosemodus dient dazu, beispielsweise eine zu hohe Leistung bei Sonne hinter dem lokalen Horizont zu untersuchen. Er dokumentiert die vorhandene Berechnung. Die Horizontkorrektur, Wetterstrahlung und Kalibrierungslogik werden durch das Aktivieren nicht verändert. Strahlungs- und Bewölkungswerte sind **Modellwerte der Prognose**, keine lokalen Wettermessungen. Die tatsächliche PV-Leistung stammt aus dem ausgewählten Messsensor.

Zum Aktivieren:

1. **Einstellungen → Geräte & Dienste → PVPROG → Konfigurieren → Archiv und Ist-Sensoren** öffnen. Archiv aktivieren und **Gemessene PV-Leistung** der gesamten Anlage auswählen. kW werden automatisch in W umgerechnet. Ein Energiezähler allein reicht für diesen Leistungsvergleich nicht aus.
2. Unter **Strahlungsdiagnose** die Aufzeichnung aktivieren.
3. Im Anlagenmenü **Speichern** wählen und die nächste erfolgreiche Prognose abwarten.
4. Nach einer vollständig aufgezeichneten Viertelstunde und fünf Minuten Wartezeit kann der erste Vergleich entstehen. Alte Prognosen ohne Diagnoseaufzeichnung werden nicht rückwirkend ergänzt.

Ohne zugeordneten Leistungssensor können Strahlung und Geometrie bereits archiviert werden; der Vergleichsstatus lautet dann `no_power_sensor`. Bei deaktiviertem Archiv werden auch bei gewähltem Diagnosemodus keine zusätzlichen Diagnose-Wetterfelder angefordert. Deaktivieren des Modus beendet die zusätzliche Aufzeichnung und Auswertung; vorhandene Archivdaten bleiben bis zur regulären Aufbewahrungsfrist erhalten.

**Berechnete Sonnensichtbarkeit:** Für jede Modulfläche wird die scheinbare Sonnenhöhe mit dem am Sonnenazimut verwendeten Horizontwinkel verglichen. Dieser berücksichtigt das gewählte Voibos-Profil und gegebenenfalls manuelle Horizontpunkte. „Sichtbar“ bedeutet geometrisch oberhalb des lokalen Horizonts; Wolken ändern diese Kennzeichnung nicht. Es handelt sich nicht um eine beobachtete Sonnenscheinmessung.

| Kennzeichnung | Bedeutung innerhalb einer Viertelstunde |
|---|---|
| `visible` | Sonne während aller 15 Modellminuten über dem lokalen Horizont |
| `hidden` | Astronomisch Tag, aber während aller 15 Minuten hinter dem lokalen Horizont |
| `transition` | Sichtbarkeit oder Tag-/Nachtzustand wechselt innerhalb der Viertelstunde |
| `mixed` | Modulflächen haben unterschiedliche Zustände, ohne dass bereits ein Übergang vorliegt |
| `night` | Sonne während der gesamten Viertelstunde unter dem astronomischen Horizont |

Pro Fläche stehen `sun_visible`, `sun_visible_fraction` (0–1), `daylight_fraction`, Sonnenhöhe/-azimut, Horizontwinkel und minimaler/maximaler Abstand zum Horizont bereit. Zusätzlich bewahren `sun_visible_minutes`, `daylight_minutes`, `sun_elevation_minutes_deg`, `sun_azimuth_minutes_deg` und `horizon_minutes_deg` alle 15 einzelnen Entscheidungen beziehungsweise Winkel auf. Die Listen gehören zu den Zeitpunkten **Intervallbeginn + 30 Sekunden, danach jeweils eine Minute**. `sun_visible` ist nur bei vollständig sichtbarer Sonne wahr; bei einem Übergang ist die Minutenliste beziehungsweise der Sichtbarkeitsanteil maßgeblich. Für die Gesamtanlage gelten `visible` und `hidden` nur, wenn alle Flächen den entsprechenden Zustand haben. Nacht wird getrennt ausgewertet und nicht als lokale Verschattung behandelt.

**Strahlungsaufzeichnung:** Je Fläche und Viertelstunde werden folgende Mittelwerte in W/m² gespeichert:

| Felder | Bedeutung |
|---|---|
| `direct_before_w_m2`, `direct_after_w_m2` | Direkte Einstrahlung auf die Module vor/nach Horizontabschattung |
| `direct_effective_w_m2` | Direkter Anteil nach zusätzlicher Einfallswinkelkorrektur |
| `isotropic_before_w_m2`, `isotropic_after_w_m2` | Isotroper diffuser Himmelsanteil |
| `circumsolar_before_w_m2`, `circumsolar_after_w_m2` | Diffuser Anteil aus der Sonnenumgebung |
| `horizon_before_w_m2`, `horizon_after_w_m2` | Perez-Anteil der Horizontaufhellung |
| `sky_before_w_m2`, `sky_after_w_m2` | Gesamte diffuse Himmelseinstrahlung |
| `ground_before_w_m2`, `ground_after_w_m2` | Bodenreflexion; im aktuellen Modell vor/nach Horizontkorrektur identisch |
| `thermal_poa_w_m2`, `effective_poa_w_m2` | Einstrahlung für Temperatur- beziehungsweise elektrische Berechnung |

Zusätzlich werden `sky_view_factor` und die berechnete Zelltemperatur in °C gespeichert. Die Perez-Komponenten können vorzeichenbehaftete Korrekturterme enthalten; entscheidend für die Rechnung sind die gespeicherte gesamte Himmelsstrahlung und effektive Einstrahlung. Die Strahlungsanteile sind keine separat messbaren AC-Leistungsanteile und dürfen nicht als solche addiert werden.

Unter `weather` stehen die Eingänge GHI, DNI und DHI in W/m², Lufttemperatur, Windgeschwindigkeit sowie Gesamtbewölkung und tiefe/mittlere/hohe Bewölkung in Prozent. Strahlung verwendet wie bisher das Mittel der vorausgehenden Wetterstunde; Bewölkung wird zwischen den stündlichen Zeitpunkten interpoliert. Die unterschiedlichen Zeitbezüge entsprechen der [Open-Meteo-Schnittstelle](https://open-meteo.com/en/docs). Nicht gelieferte, ungültige oder außerhalb 0–100 % liegende Bewölkungswerte werden als `null` gespeichert. `cloud_status` kennzeichnet vollständige beziehungsweise teilweise verfügbare Daten. Unterstützt der Anbieter die angeforderten Wolkenschichten nicht, wird zunächst nur Gesamtbewölkung und danach nötigenfalls nur die bisherige Wetterabfrage versucht. Ein zusätzlicher Bewölkungs-Abschlagsfaktor wird nicht angewendet.

**Viertelstundenvergleich:** Die Zeitfenster sind fest in UTC auf `:00`, `:15`, `:30` und `:45` ausgerichtet. Dadurch bleiben sie auch beim Sommerzeitwechsel eindeutig. Aus den veröffentlichten 15-Minuten-Leistungsmitteln der Prognose werden die passenden Mittel für diese festen Fenster anteilig gebildet. Unvollständige Randfenster werden nicht als volle Viertelstunde ausgegeben. Sonnengeometrie und Strahlungsdiagnose verwenden dieselben Minuten der physikalischen Berechnung. Die Prognoseintervalle selbst können weiterhin bei einer anderen Minute beginnen.

Für jedes Fenster wird der neueste geeignete Prognoselauf verwendet, der **vor oder genau bei Intervallbeginn sowohl erstellt als auch archiviert** war. Der Lauf muss die Viertelstunde vollständig abdecken und zur Anlagenkonfiguration und ausgewählten Messquelle passen. Rückblickend modellierte Stunden aus **Ertrag heute** werden ausgeschlossen. Der Vergleich hält Prognose-ID, Erstellungs-/Archivzeit, Wettermodell, Rohprognose, korrigierte Prognose und Kalibrierungsfaktor fest.

Die Ist-Leistung wird aus den minütlich archivierten Leistungsmesswerten mit der Trapezregel über genau dieselbe Viertelstunde gemittelt. Es gelten dieselben Qualitätsgrenzen wie beim Tagesvergleich: höchstens fünf Minuten zwischen gültigen Werten, keine Überbrückung von `unknown`/`unavailable` und maximal 30 Minuten seit der letzten Quellenmeldung. Ein Messwert nach der Intervallgrenze muss vorliegen; die Auswertung wartet dafür mindestens fünf Minuten. Bei unvollständiger Abdeckung bleiben Ist-Mittel und Fehler leer. Zustände werden als `ok`, `no_forecast`, `invalid_forecast`, `no_actuals` oder `incomplete_actuals` gespeichert. Ein Leistungswert zum Intervallende allein wird nicht mit einer Viertelstundenprognose verglichen.

Der Fehler ist **Ist-Mittel minus Prognosemittel** in W. Ein negativer Wert bedeutet eine zu hohe Prognose. Zusätzlich wird der Fehler gegenüber der unkorrigierten Prognose gespeichert. Erfolgreiche Vergleiche bleiben unverändert archiviert. Beim Laden und anschließend mindestens viertelstündlich werden die letzten 48 Stunden ausgewertet beziehungsweise unvollständige Fenster erneut geprüft. Nach längerer Abschaltung werden ältere Lücken nicht automatisch nachgefüllt. Die Sensoren fassen die letzten 24 abgeschlossenen Stunden zusammen; je nach Fünf-Minuten-Wartezeit endet das Fenster fünf bis knapp 20 Minuten vor dem aktuellen Zeitpunkt.

Am Anlagengerät kommen diese Diagnosesensoren hinzu:

- **Status Strahlungsdiagnose:** deaktiviert, Archiv deaktiviert, keine Ist-Leistung, warte auf vergleichbare Viertelstunden, teilweise vergleichbar, vergleichbar oder Archivfehler.
- **Diagnose Abweichung Sonne sichtbar / Sonne verdeckt / Sonnenübergang / Flächen unterschiedlich:** mittlere vorzeichenbehaftete Abweichung in W für die jeweilige Gruppe. Ohne vollständigen Vergleich dieser Gruppe bleibt der Wert leer.

Die Attribute enthalten Gruppengröße, Anzahl vollständiger Vergleiche, mittleren Rohprognosefehler und mittleren absoluten Fehler (MAE) vor/nach Kalibrierung. Nacht erhält eine eigene Gruppe in den Attributen. `missing_cloud_intervals` zählt Fenster ohne verwendbaren Gesamtbewölkungswert; der Status „vergleichbar“ bezieht sich auf den Leistungsvergleich und garantiert keine vollständigen Wolkenschichten.

**Detaildaten herunterladen:** Im Menü des PVPROG-Integrationseintrags **Diagnosedaten herunterladen** wählen. Die Integration verwendet dafür Home Assistants [native Diagnosefunktion](https://contributors.home-assistant.io/core/integrations/diagnostics/). Der Download enthält bei aktiviertem Modus die ersten bis zu 96 festen Viertelstunden der letzten erfolgreichen Diagnoseprognose und die letzten bis zu 96 archivierten Vergleichsfenster der aktuellen Anlage/Messquelle. Darin sind insbesondere die Minutenlisten zur Sonnensichtbarkeit enthalten. Anlagenkonfiguration und Koordinaten werden nicht mitgeliefert; Quellen-Entitäts-IDs werden maskiert. Die Daten bleiben lokal, bis du sie selbst weitergibst.

Für längere Auswertungen kann `scripts/export-diagnostics.py` mit einer konsistenten Kopie von `/config/.storage/pvprog/<plant_id>/archive.sqlite3` auf einem Rechner mit Python ausgeführt werden. Das Skript benötigt keine Projektabhängigkeiten und öffnet die Datenbank nur lesend:

```powershell
python scripts/export-diagnostics.py archive.sqlite3 diagnose.csv
python scripts/export-diagnostics.py archive.sqlite3 diagnose-ost.csv --array ost
python scripts/export-diagnostics.py archive.sqlite3 diagnose.jsonl --format jsonl
```

Die tatsächlichen Flächen-IDs stehen im JSON-Download unter `arrays`; bei über den HA-Dialog angelegten Flächen sind das automatisch erzeugte IDs. `--array` ergänzt im CSV die Geometrie- und Strahlungsspalten dieser Fläche. Prognose-/Ist-Leistung und Fehler bleiben dabei ausdrücklich Werte der **Gesamtanlage**. Das CSV enthält unmaskierte lokale Messquellen-IDs; JSONL bewahrt die vollständigen verschachtelten Vergleichsdatensätze. Bei mehreren Konfigurationen beziehungsweise Messquellen können mehrere Datensätze für denselben Zeitpunkt existieren.

Alle Diagnoseprognosen und Vergleiche unterliegen der eingestellten Archivaufbewahrung. Die umfangreichen Strahlungs- und Minutenlisten vergrößern die Datenbank und die Rechen-/Schreibarbeit; deshalb ist der Modus optional. Kompakte Gruppensummen stehen als HA-Sensorattribute zur Verfügung, die vollständigen Zeitreihen im lokalen Archiv und Diagnose-Download. Der Modus führt noch keine neue Korrektur für verdeckte Sonne ein; die aufgezeichneten Unterschiede bilden dafür die Messgrundlage.

## Daten und Betrieb

Das lokale Archiv liegt unter `/config/.storage/pvprog/<plant_id>/archive.sqlite3`. Es arbeitet unabhängig vom Home-Assistant-Recorder. Jede erfolgreiche Prognose erhält einen eigenen Datensatz mit der vollständigen Zeitreihe des gewählten Zeitraums, dem Erstellungszeitpunkt, Wetter-/Horizontmetadaten, der Integrationsversion und der damals gültigen Anlagenkonfiguration einschließlich Zeitraum und zugeordneten Ist-Sensoren. Ein neuer Lauf ersetzt keinen früheren Lauf.

Für die **gemessene PV-Leistung** sind Sensoren mit Geräteklasse `power` und Einheit W, kW oder MW zulässig. Für **erzeugte PV-Energie** sind Geräteklasse `energy`, Wh/kWh/MWh und Zustandsklasse `total` oder `total_increasing` erforderlich. Der Energiezähler darf beispielsweise ein Lebensdauerzähler oder ein täglich zurückgesetzter Ertragszähler sein. Die Gesamtproduktion einschließlich Eigenverbrauch auswählen. Die Auswahl der passenden Messgröße liegt beim Nutzer; eine Einspeisemessung kann technisch dieselben Metadaten haben. Eigene PVPROG-Prognosesensoren werden ausgeschlossen.

Beide Sensoren sind unabhängig voneinander optional. Eine vorhandene Auswahl lässt sich im Dialog leeren. Solange die Archivierung aktiviert und die Integration geladen ist, werden die aktuell gemeldeten Zustände beim Einrichten und anschließend minütlich erfasst. Leistungswerte werden in W, Zählerstände in kWh gespeichert. Rohwert, Originaleinheit, Entitäts-ID, Zustandsklasse, Abfragezeitpunkt, letzte Aktualisierung/Meldung und gegebenenfalls `last_reset` bleiben erhalten. `unknown`, `unavailable`, fehlende Entitäten und ungültige Zahlen ergeben einen gekennzeichneten Datensatz ohne numerischen Wert. Zählerrücksetzungen bleiben als rohe Zählerstandsänderung erhalten. Ein numerisch gültiger Wert wird mit seinem ursprünglichen Meldezeitpunkt gespeichert; dies ist keine Zusicherung, dass die Quelle noch aktuell meldet.

Die Aufbewahrung bezieht sich auf den Aufzeichnungszeitpunkt. Beim Schreiben wird höchstens einmal pro UTC-Tag bereinigt; SQLite verwendet den frei gewordenen Platz für spätere Datensätze weiter. Deaktivieren beendet neue Aufzeichnungen und Bereinigung, lässt vorhandene Archivdaten aber bestehen. Während Home Assistant ausgeschaltet oder die Integration nicht geladen ist, werden keine Ist-Werte erfasst; eine rückwirkende Übernahme aus dem Recorder ist noch nicht enthalten. Die Standalone-Kommandozeile verwendet dieses HA-Archiv nicht automatisch.

Die SQLite-Tabelle `forecasts` enthält die Spalten `id`, `archived_at`, `generated_at`, `forecast_start`, `forecast_end` und `payload_gzip`. Das letzte Feld ist ein gzip-komprimiertes UTF-8-JSON-Dokument mit Archivschema-Version 1. Die Tabelle `actuals` enthält `recorded_at`, `kind`, `entity_id` und das JSON-Feld `payload` sowie eine fortlaufende `id`. Ab Version 0.6.0 ergänzt `daily_comparisons` die Spalten `day`, `period_end` und `payload` mit Vergleichsschema-Version 1. Bestehende Archive werden additiv erweitert. Version 0.7.0 ergänzt Kalibrierungsmetadaten und Rohprognosen im Prognose-JSON ohne eine neue Datenbankversion. Eine separate Archivansicht ist noch nicht enthalten.

Archivzugriffe laufen im Executor. Bei einem Archiv- oder Auswertungsfehler bleibt eine erfolgreiche Prognose verfügbar. Der **Prognosestatus** zeigt dann „Eingeschränkt“; seine Attribute `forecast_archive`, `actuals_archive_error` beziehungsweise `comparison_error` und die HA-Protokolle nennen den Fehler. `actual_sensors` zeigt die gewählte Zuordnung. Das Archiv, die Ist-Werte und Tagesvergleiche werden lokal gespeichert.

Version 0.8.0 ergänzt die Tabelle `diagnostic_runs` als Index auf die Diagnoseprognosen und `diagnostic_comparisons` mit `start`, `end`, `context` und gzip-komprimiertem JSON in `payload_gzip`. Der Kontext trennt physikalische Anlagenkonfiguration und ausgewählte Leistungsquelle. Die Ergänzung ist additiv bei Datenbankschema 1; frühere Prognosen und Tagesvergleiche bleiben erhalten. `diagnostic_error` im Prognosestatus kennzeichnet Fehler der zusätzlichen Auswertung.

Die Konfiguration liegt in Home Assistants Config Entry. Horizontcache und letzte JSON-Prognose werden pro Anlage unter `/config/.storage/pvprog/<plant_id>/` gespeichert. Die Profile werden nur bei Bedarf erneuert; identische Positionen und Höhen teilen sich einen Abruf. Bei einem Voibos-Ausfall kann ein vorhandenes passendes Profil mit Warnung weiterverwendet werden. Ohne passendes Profil wird kein flacher Horizont angenommen. Details stehen in [Voibos und Horizontcache](voibos.md).

Die regelmäßige Aktualisierung berechnet alle Sensoren gemeinsam. Netzabfragen, Dateizugriffe und wissenschaftliche Berechnung laufen im Executor außerhalb der Home-Assistant-Ereignisschleife. Die erste Berechnung kann je nach Hardware und Anzahl der Flächen merklich Zeit benötigen. Die Nutzung von Voibos und Open-Meteo überträgt Abfragepositionen und Modulhöhen beziehungsweise Wetterpositionen an diese Anbieter.

## Entwicklung und Prüfung

Der Rechenkern unter `src/pvprog` bleibt die gemeinsame Quelle. Das Buildskript kopiert die benötigten Module in die Integration; in Home Assistant muss das Projekt selbst nicht als Python-Paket installiert werden.

```powershell
.\.venv\Scripts\python.exe scripts/build-ha-translations.py
.\.venv\Scripts\python.exe scripts/build-ha-integration.py --output dist/pvprog-home-assistant.zip
.\.venv\Scripts\python.exe scripts/build-ha-integration.py --check
.\.venv\Scripts\python.exe -m pytest -q
```

Die lokalen Tests prüfen unter anderem den vollständigen Einrichtungsdialog, Optionsänderungen, Einheitenumrechnung, stabile IDs, Fehlerbehandlung, Executor-Ausführung, Sensorwerte, Verfügbarkeit, Registry-Bereinigung und die gebündelte Berechnung. Hier werden Home-Assistant-API-Doubles verwendet; das ersetzt keinen Lauf in einer echten Instanz.

Zusätzlich werden Archivierung, Erhalt älterer Berechnungen und Konfigurationen, Aufbewahrungsfristen, Zählerrücksetzungen, Messlücken, Sensorauswahl/-entfernung und die Behandlung von Archivfehlern getestet. Die Tagesvergleiche prüfen insbesondere Referenzauswahl ohne rückwirkende Prognosen, kW-Leistungsintegration, Zählerpriorität, Fehlerformeln, Nullprognosen, 23-/25-Stunden-Tage, unveränderliche abgeschlossene Ergebnisse und Vergleichssensoren bei Wetterfehlern.

Kalibrierungstests prüfen Mindestanzahl, Median und Dämpfung, Ausreißerfilter, Faktorgrenzen, Anlagen-/Quellenwechsel, Neustart des Lernens, Wiederherstellung aus dem Archiv, Ausschluss aktueller Tage und die Verwendung unkorrigierter Referenzen. Außerdem werden Wechselrichtergrenzen einschließlich 0 W, konsistente Flächenanteile, Energie-Schnittstelle, Metadaten und Rückfall auf die Rohprognose bei Archivfehlern geprüft. Die Qualitätsregeln prüfen einstellbare Lückengrenzen, mehrere Lücken pro Tag, die exakte Prozentgrenze ohne Rundungsfehler, Leistung als alternative Quelle, Regelnwechsel mit fester Prognosereferenz und Wiederherstellung früherer Ergebnisse.

Diagnosetests prüfen unveränderte physikalische Ergebnisse bei optionaler Aufzeichnung, sichtbare/verdeckte Sonne, Übergangs- und Nachtzustände, Strahlungsanteile, minütliche Geometrie, fehlende Bewölkungswerte, Wetterabfrage-Rückfall, feste Viertelstunden, Referenzauswahl ohne rückblickende Prognosen, Messlücken, Aufbewahrung, Export und native Diagnosesensoren beziehungsweise Downloads.

Eine separate Testsuite verwendet den tatsächlichen Home-Assistant-Flowmanager und die Entitätsplattform. Sie ist für Linux mit Python 3.14.2 oder neuer vorbereitet. Der festgehaltene Testadapter `pytest-homeassistant-custom-component==0.13.375` bindet Home Assistant 2026.10.4 ein:

```bash
python -m pip install -e ".[dev]" pytest-homeassistant-custom-component==0.13.375
python -m pip install pandas==2.3.3 pvlib==0.15.2
python -m pytest -c pytest-ha.ini tests/ha_runtime -q
```

Der GitHub-Actions-Workflow enthält diese Prüfung zusätzlich zur Windows-Suite. Auf dem lokalen Windows-/Python-3.10-System kann die echte HA-Laufzeitsuite nicht ausgeführt werden. Die Linux-CI führt sie aus; der jeweilige Status steht im Repository unter Actions. Ein globaler Bluetooth-Hardware-Mock des Testadapters wird für diese reine PV-Integration nicht verwendet, weil er auf eine entfernte habluetooth-Funktion verweist. HA-Flowmanager, Registries und Entitätsplattform bleiben echt. Pydantic wird von der jeweiligen HA-Version bereitgestellt und nicht auf eine dazu widersprüchliche Version überschrieben. Unterstützungszusagen für ältere HA-Versionen sind daraus nicht abgeleitet.

Zusätzlich prüft `scripts/check-ha-config-flow.py` alle Einrichtungsformulare mit den echten Selektoren und der Formularserialisierung von HA 2026.12.4. Dafür gibt es einen eigenen Linux-/Python-3.14-Job. Dieser Test benötigt keinen Broker, keine Wetterabfrage und keine laufende Home-Assistant-Instanz; lokal unter Python 3.10 kann er nicht ausgeführt werden.
