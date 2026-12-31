# PVPROG – PV Forecast Austria

Native Home-Assistant-Integration: [Releases](https://github.com/markusforsterhtlwy/pvprog/releases) · [Installation](docs/home-assistant.md) · [Pakete und Lizenzen](THIRD_PARTY_NOTICES.md) · [MIT-Lizenz](LICENSE)

PVPROG berechnet eine lokale PV-Energieprognose für Home Assistant für die nächsten **sieben Tage**. Der Zeitraum ist von **1 bis 7 Tagen** einstellbar. Die Ausgabe erfolgt in **15-Minuten-Intervallen**, getrennt nach Modulflächen und Wechselrichtern sowie für die Gesamtanlage.

**Aktuelle Horizontgrundlage ist Voibos.** Gelände- und Oberflächenprofile werden je Modulposition und -höhe abgerufen, geprüft und dauerhaft lokal gespeichert. Die PV-Berechnung erfolgt mit pvlib auf dem eigenen Rechner. Der direkte Import von OÖ-DGM und BEV-DOM ist vorerst verworfen und nicht Bestandteil der aktiven Implementierung.

Das ursprüngliche [Konzeptgespräch](https://chatgpt.com/c/6b336bb6-feb0-83ed-aa5f-b45d7bf33c8e) bildet die fachliche Grundlage. Die Entscheidung für Voibos ersetzt dessen ursprünglichen Plan zur eigenen Rasterverarbeitung.

## Stand der Umsetzung: Version 0.9.0

Neu: Unter **Konfigurieren → Archiv und Ist-Sensoren** sind die maximale Zählerlücke (5–180 Minuten, Standard 30) und eine optionale Mindestabdeckung ohne zusätzliche Zählerüberbrückungen (0–100 %, Standard 0 = aus) einstellbar. Beispielsweise verlangt 97 % mindestens 97 % Abdeckung vor Überbrückung; die verbleibende Zeit muss dennoch vollständig über zulässige Zählerdifferenzen abgedeckt sein. Ungeklärte Energie wird nicht hochgerechnet. Ergebnisse verschiedener Qualitätsregeln bleiben im Archiv erhalten; beim Wechsel werden vorhandene Eingabedaten neu ausgewertet oder frühere Ergebnisse derselben Regel wiederhergestellt.

Neu: Tagesvergleiche können kurze Lücken eines kumulativen Erzeugungszählers überbrücken. Bei monotonen Werten, gleicher Zählerart und ohne Rücksetzungshinweis werden bis zu 30 Minuten zwischen gültigen Zählerständen innerhalb des Tages über die Zählerdifferenz berücksichtigt. Diagnoseattribute kennzeichnen die überbrückten Zeiträume. Für Leistungsmesswerte bleiben die bisherigen strengen Regeln erhalten. Ältere unvollständige Tagesvergleiche werden beim Update erneut geprüft; erfolgreiche abgeschlossene Ergebnisse bleiben bestehen. Details stehen in der [HA-Anleitung](docs/home-assistant.md#täglicher-prognosevergleich).

Neu: optionaler Diagnosemodus unter **Konfigurieren → Strahlungsdiagnose**. Er archiviert direkte, diffuse und reflektierte Strahlungsanteile, Bewölkung und die berechnete Sonnensichtbarkeit je Modulfläche. Sonnen-/Horizontwinkel und Sichtbarkeitsentscheidungen bleiben für jede Modellminute erhalten. Feste Viertelstunden vergleichen Rohprognose, korrigierte Prognose und gemessene PV-Leistung; die Auswertung trennt sichtbare, verdeckte, wechselnde und zwischen Flächen unterschiedliche Sonne sowie Nacht. Der Modus ist standardmäßig aus und verändert das Verschattungsmodell nicht. [Aktivierung, Sensoren und Datenexport](docs/home-assistant.md#optionale-strahlungsdiagnose).

Neu: automatische Kalibrierung anhand vollständiger archivierter Tagesvergleiche. Standardmäßig lernt ein anlagenweiter AC-Korrekturfaktor aus mindestens sieben geeigneten Tagen der letzten 30 Tage. Der robuste, gedämpfte Faktor ist auf 0,70–1,30 begrenzt; bis genügend Daten vorliegen, bleibt er bei 1. Unter **Konfigurieren → Automatische Kalibrierung** lassen sich Lernen und Zeitraum einstellen oder neu beginnen. Faktor, Lerntage und Lernstatus stehen als Sensoren bereit. Rohprognose und angewendete Korrektur werden gemeinsam archiviert; gelernt wird ausschließlich aus der Rohprognose. Details stehen in der [HA-Anleitung](docs/home-assistant.md#automatische-kalibrierung).

Neu: täglicher Vergleich archivierter Prognosen mit der tatsächlichen PV-Erzeugung. Sensoren zeigen Prognose und Ist-Ertrag für gestern, die Abweichung in kWh und Prozent sowie Messabdeckung und Vergleichsstatus. Referenz ist der letzte vollständige, bereits vor Tagesbeginn archivierte Prognoselauf. Positive Abweichungen bedeuten mehr tatsächlichen Ertrag als prognostiziert. Unvollständige Messungen ergeben keinen vollständigen Tagesfehler. Bereits aufgezeichnete Tage werden automatisch ausgewertet; die [HA-Anleitung](docs/home-assistant.md#täglicher-prognosevergleich) erläutert Voraussetzungen und Berechnung.

Neu: GeoSphere Seamless mit C-LAEF im Nahbereich und anschließenden ECMWF-Daten. Der Zeitraum ist unter **Konfigurieren → Prognoseeinstellungen → Prognosezeitraum** wählbar; sieben Tage entsprechen 168 Stunden ab Berechnungsbeginn. Ohne bisherige Zeitraumangabe gilt nach dem Update der Standard von sieben Tagen. Zusätzliche Tagessensoren und die Energie-Schnittstelle verwenden den gewählten Zeitraum.

Version 0.4.1 behebt den Fehler `cannot pickle 'mappingproxy' object` beim Start und beim Öffnen des Konfigurationsdialogs. Home Assistants schreibgeschützte Config-Entry-Daten werden vor dem Kopieren in ein normales Dictionary umgewandelt; gespeicherte Anlagendaten bleiben erhalten.

Neu: lokales Prognosearchiv mit damaliger Anlagenkonfiguration und optionaler minütlicher Aufzeichnung gemessener PV-Leistung und Erzeugungszähler. Auswahl der Ist-Sensoren und Aufbewahrungsdauer unter **Konfigurieren → Archiv und Ist-Sensoren**. Die Archivierung ist standardmäßig für 90 Tage aktiviert; bestehende Anlagen bleiben kompatibel.

PVPROG wird außerdem als Prognoseanbieter für das **Energie-Dashboard** bereitgestellt. Der neue Sensor **Ertrag heute** zeigt die Modellprognose des vollständigen lokalen Kalendertags einschließlich bereits vergangener Stunden. Details zur Auswahl im Dashboard stehen in der [HA-Anleitung](docs/home-assistant.md).

Version 0.3.1 korrigiert den Start des Konfigurationsdialogs auf Home Assistant Core 2026.12.4: Koordinatenfelder verwenden `step: any`, da der Number-Selector numerische Schrittweiten unter 0,001 ablehnt. Vorhandene Anlagenkonfigurationen bleiben gültig.

- Validierte JSON-Konfiguration für mehrere Modulflächen, Referenzpositionen und Wechselrichter.
- Voibos-Adapter mit Gelände-/Oberflächenhorizont, Höhenangaben und Quellenmetadaten.
- Lokaler Cache je Koordinate und Modulhöhe, zusammengefasste identische Abfragen und begrenzte Wiederholungen nach Abruffehlern.
- GeoSphere-Seamless-Wetterprognose über Open-Meteo, einschließlich C-LAEF und ECMWF.
- Minütliche Berechnung mit NREL SPA, Perez, Faiman und PVWatts; Integration zu 96–672 Ausgabeintervallen.
- Gemeinsame Wechselrichterbegrenzung nach Addition der zugeordneten DC-Modulflächen.
- Kommandozeile, JSON-Ausgabe, REST-Dienst und Home-Assistant-YAML.
- Native Home-Assistant-Integration mit Einrichtungs- und Optionsdialog für Standort, Wechselrichter, Modulflächen und Abrufintervalle.
- Prognosesensoren für Gesamtanlage, Wechselrichter und Modulflächen; lokale Berechnung direkt in Home Assistant, Statusdiagnose und Schaltfläche zur Voibos-Erneuerung.
- SQLite-Archiv mit komprimierten Prognosen, Quellenmetadaten und Konfiguration je Berechnung; optionale Ist-Sensoren und einstellbare Aufbewahrung von 1–365 Tagen.
- Tagesvergleich mit Erzeugungszähler oder integrierter PV-Leistung, Qualitätsstatus und dauerhaft gespeicherten Tagesergebnissen.
- Native Energie-Schnittstelle mit stündlicher Wh-Zeitreihe über den gewählten Zeitraum, vollständiger Tagesprognose heute und zusätzlichen Tageserträgen.
- Offline-Demo mit synthetischem Klarhimmelwetter und automatisierte Tests.

**[Native Home-Assistant-Integration installieren](docs/home-assistant.md)** · **[Standalone starten](docs/getting-started.md)** · **[Voibos und Horizontcache](docs/voibos.md)** · **[HTTP-Schnittstelle](docs/api.md)** · **[Beispielkonfiguration](examples/config.example.json)**

Für die verwaltete Installation das Repository `https://github.com/markusforsterhtlwy/pvprog` im Home-Assistant-Marketplace als benutzerdefiniertes Integrationsrepository hinzufügen. Auf älteren HA-Versionen erfolgt dies über HACS; die aktuelle Veröffentlichung setzt HA 2026.12.4 voraus. Versionierte GitHub Releases liefern das direkt installierbare `pvprog.zip`. Neue Versionen werden über die Updateverwaltung angeboten. Die [Anleitung](docs/home-assistant.md) beschreibt auch den Wechsel von einer vorhandenen manuellen Installation.

Alternativ den Ordner `custom_components/pvprog` aus `pvprog-home-assistant.zip` in das Konfigurationsverzeichnis kopieren und Home Assistant neu starten. Anschließend unter **Einstellungen → Geräte & Dienste → Integration hinzufügen → PVPROG** die Anlage einrichten. Ein separater PVPROG-Server ist nicht erforderlich. Entwicklerhinweise zum Paketbau und zur Veröffentlichung stehen unter [GitHub-Releases](docs/publishing.md).

## Datenfluss

```mermaid
flowchart TD
    A[Anlagenkonfiguration] --> B[Modulflächen und Wechselrichter]
    A --> C[Voibos: Position und Modulhöhe]
    C --> D[Geprüfte Horizontprofile im lokalen Cache]
    D --> E[Sonnenstand und Verschattung]
    F[GeoSphere Seamless über Open-Meteo] --> G[Zeitliche Wetterdatenaufbereitung]
    B --> H[Physikalische PV-Berechnung je Fläche]
    E --> H
    G --> H
    H --> I[Verluste, Wechselrichter und AC-Begrenzung]
    I --> J[Bis zu sieben Tage Prognose und Kennzahlen]
    J --> K[Native HA-Sensoren oder REST-Dienst]
```

Voibos wird zur Einrichtung und bei späterer Erneuerung des Horizonts benötigt. Die regelmäßige Wetteraktualisierung nutzt die gespeicherten Profile. Produktionsmesswerte müssen hierfür nicht an externe Dienste übertragen werden.

## Standort und Anlage

Zielgebiet ist Oberösterreich. Die erste Fassung prüft die Verwaltungsgrenze nicht selbst. Nicht unterstützte Abfragepositionen müssen vom Horizontanbieter erkennbar abgewiesen werden.

| Bereich | Konfiguration |
|---|---|
| Standort | Breiten-/Längengrad, Geländehöhe als Rückfall-/Demowert, Europe/Vienna, Albedo |
| Modulfläche | kWp, Neigung, Kompassazimut, Höhe über Gelände, optionale eigene Position, Temperaturkoeffizient, Montageparameter und Verluste |
| Wechselrichter | Zugeordnete Modulflächen, AC-Nennleistung, Wirkungsgrad, Einschaltgrenze und optionale AC-Abregelung |
| Verschattung | Voibos-Profil und ergänzende manuelle Horizontpunkte je Fläche |

Azimut wird im Uhrzeigersinn ab Nord angegeben: Nord 0°, Ost 90°, Süd 180°, West 270°. Die Voibos-Höhenangabe `H` ist die Höhe über dem lokalen Gelände. Die Antwort muss zur angefragten Position und Höhe passen.

## Berechnung und Ausgabe

Standardmäßig wird das Maximum aus Gelände- und Oberflächenhorizont verwendet. Manuelle Hindernisse ergänzen dieses Profil. Die tatsächliche Winkelauflösung des Anbieters bleibt erhalten; ein 1°-Profil wird nicht als höher aufgelöst ausgegeben. Zwischen Punkten wird periodisch interpoliert. Direkte und diffuse Einstrahlung werden getrennt behandelt.

Die Rechenkette lautet Sonnenstand → Einstrahlung auf die geneigte Fläche → Verschattung und Reflexion → Temperatur → DC-Leistung und Verluste → gemeinsame Wechselrichterbegrenzung → AC-Leistung und Energie.

Intern wird UTC verwendet. Kalenderkennzahlen beziehen sich auf Europe/Vienna und berücksichtigen Sommerzeitwechsel. Stündliche Strahlungswerte werden der tatsächlich vorangegangenen Wetterstunde zugeordnet. Die Ausgabe alle 15 Minuten erzeugt keine zusätzliche meteorologische Information.

Die Ausgabe umfasst Leistung und Energie je Intervall, Ertrag heute, Restproduktion heute, Tagesertrag morgen, Erträge in zwei bis sechs Tagen und den Ertrag des gesamten gewählten Zeitraums. Rollierende 24-/48-h-Erträge bleiben verfügbar, soweit der gewählte Zeitraum sie vollständig abdeckt. Hinzu kommen Leistungsspitze, Zeitfenster direkter Besonnung und Quellen-/Cachemetadaten. Ein angeschnittener letzter Kalendertag erhält keinen vollständigen Tagesertrag; seine Intervalle bleiben Teil der Zeitreihe.

GeoSphere Seamless wird vom Anbieter aus C-LAEF und ECMWF zusammengesetzt. Modelllaufzeit und genauer Übergangszeitpunkt werden über die verwendete Antwort nicht verlässlich zugeordnet und daher nicht erfunden. Eine 15-Minuten-Ausgabe erhöht die meteorologische Auflösung nicht; mit größerem Vorhersageabstand nimmt die Unsicherheit zu.

Voibos-Profile gelten standardmäßig 365 Tage und können manuell erneuert werden. Bei einem Abruffehler bleibt ein gültiges älteres Profil mit Kennzeichnung nutzbar. Ohne ein zur aktuellen Position und Modulhöhe passendes Profil bricht die Berechnung ab. Ein flacher Horizont wird nur auf ausdrückliche Konfiguration verwendet.

## Weitere Entwicklung

Noch nicht implementiert sind Modellvergleich und adaptive Gewichtung, kurzfristige Messwertkorrektur, Schnee-/Nebelmodelle und kalibrierte Unsicherheitsperzentile. Die automatische Kalibrierung korrigiert einen anlagenweiten Ertragsbias; Qualitätsgewinne müssen anhand nachfolgender archivierter Prognosen und tatsächlicher Produktion bewertet werden.

Elektrische Teilverschattung, Bypassdioden und eine automatische Erkennung des eigenen Dachumrisses fehlen ebenfalls. Modulposition und Höhe über Gelände müssen zur realen Anlage passen.

## Quellen

- [Voibos-Handbuch](https://cdn.basemap.at/voibos_handbuch_user.pdf) und [Webservice](https://voibos.rechenraum.com/voibos/voibos)
- [Open-Meteo GeoSphere Seamless](https://open-meteo.com/en/docs/geosphere-austria-api) und [Wetterparameter](https://open-meteo.com/en/docs)
- [pvlib Python](https://pvlib-python.readthedocs.io/)
- [Home Assistant RESTful](https://www.home-assistant.io/integrations/rest/)
