# PVPROG – Solar forecast Austria

**Die PV-Ertragsprognose für deine Anlage in Home Assistant.**

Wie viel Solarstrom ist heute noch zu erwarten? Welchen Ertrag bringt der morgige Tag? PVPROG berechnet für PV-Anlagen in Österreich eine Prognose für bis zu **sieben Tage**. Dabei berücksichtigt die Integration Wetter, Ausrichtung und Neigung deiner Module sowie die Verschattung durch den örtlichen Horizont.

Warum eine weitere Applikation, obwohl es bereits sehr viele Apps für die PV-Prognose gibt?
Bei Standorten mit exponiertem Standort (z.B. starke Verschattung durch Horizont) liefern die meisten Modell sehr ungenaue Daten, da der Horizont oft nicht oder nicht ausreichend berücksichtigt wird. Daher dieser Versuch, mittels öffentlich verfügbarer Geländemodelle bessere Prognosen zu erzielen.

Du richtest deine Anlage direkt in Home Assistant ein. Die Berechnung läuft in deiner Home-Assistant-Installation; die Ergebnisse stehen als Sensoren und als Solarprognose im **Energie-Dashboard** bereit.

[Installation und Einrichtung](docs/home-assistant.md) · [Downloads](https://github.com/markusforsterhtlwy/pvprog/releases/latest) · [Pakete und Lizenzen](THIRD_PARTY_NOTICES.md)

## Was PVPROG dir bietet

- **Bis zu sieben Tage Vorschau:** Wähle einen Prognosezeitraum von 1–7 Tagen. Leistung und Energie werden in 15-Minuten-Intervallen ausgegeben.
- **Optional feinere Wetterdaten:** Nutze GHI, DNI und DHI von ICON-D2 als Viertelstundenmittel für den kurzfristigen Bereich und GeoSphere Seamless für die weiteren Tage. Ein Parallelvergleich zeigt, wie beide Rohprognosen gegenüber deiner tatsächlichen Erzeugung abschneiden.
- **Deine Anlage im Detail:** Hinterlege mehrere Modulflächen mit unterschiedlichen Ausrichtungen, Neigungen und Standorten und ordne sie deinen Wechselrichtern zu. Du erhältst Prognosen für die Gesamtanlage, die Wechselrichter und die einzelnen Flächen.
- **Lokale Verschattung:** Gelände- und Oberflächenhorizonte von Voibos berücksichtigen, wann die Sonne am Anlagenstandort sichtbar oder verdeckt ist. Modulposition und Montagehöhe fließen in die Horizontabfrage ein.
- **Einbindung in Home Assistant:** Nutze Prognosesensoren für eigene Anzeigen und Automationen und wähle PVPROG als Solarprognoseanbieter im Energie-Dashboard aus.
- **Wetterdaten nachvollziehen:** Archiviere GHI, DNI und DHI sowie Bewölkungsgrad und Open-Meteo-Wetterstatus im Viertelstundenraster. Datenquelle, Zeitbezug und Originalwerte bleiben für spätere Auswertungen erhalten; Diagnose-Download und CSV-Export sind verfügbar.
- **Vergleich mit der tatsächlichen Erzeugung:** Ordne deine vorhandenen PV-Leistungs- und Ertragssensoren zu. PVPROG archiviert Prognosen und Messwerte und zeigt tägliche Abweichungen in kWh und Prozent.
- **Automatische Kalibrierung:** Ein anlagenweiter Korrekturfaktor lernt aus geeigneten archivierten Tagesvergleichen. Sensoren zeigen den Faktor und den Lernstatus.
- **Standortkalibrierung je Wettermodell:** Hinterlege Direkt- und Diffusfaktor sowie die Schattenfreigabeverzögerung je Modulfläche. ICON-D2 und GeoSphere erhalten getrennte Werte; bei Datenlücken und Fallback wählt die App automatisch das passende Profil.
- **Optionale Strahlungsdiagnose:** Untersuche Bewölkung, direkte, diffuse und reflektierte Strahlung sowie die berechnete Sonnensichtbarkeit. Vergleiche Prognose und gemessene Leistung bei sichtbarer und verdeckter Sonne.

## Die wichtigsten Werte auf einen Blick

| Wert | Was du daraus erfährst |
|---|---|
| Prognoseleistung | Erwartete Leistung im ersten 15-Minuten-Intervall |
| Ertrag heute | Modellierter Ertrag des gesamten heutigen Kalendertags |
| Restenergie heute | Erwartete Erzeugung bis Mitternacht |
| Energie morgen und weitere Tageserträge | Erwarteter Ertrag der vollständig abgedeckten kommenden Tage |
| Energie nächste Stunde / 24 / 48 Stunden | Erwartete Erzeugung im jeweiligen Zeitfenster, soweit vom Prognosezeitraum abgedeckt |
| Ertrag im Prognosezeitraum | Erwartete Energie über den gewählten Zeitraum |
| Spitzenleistung und Zeitpunkt | Wann die höchste prognostizierte Leistung zu erwarten ist |
| Ertragsabweichung gestern | Unterschied zwischen archivierter Prognose und tatsächlicher Erzeugung |

**Ertrag heute** ist eine Modellprognose einschließlich der bereits vergangenen Tagesstunden. Als gemessene Solarproduktion verwendest du im Energie-Dashboard weiterhin deinen tatsächlichen Erzeugungszähler; PVPROG ergänzt die Prognosekurve.

## Was du benötigst

- **Home Assistant Core ab 2026.12.4** für die veröffentlichte Integration.
- **Internetverbindung** für Wetterdaten und Horizontabfragen.
- **Anlagendaten:** Standort, Modulleistung, Neigung, Ausrichtung, Montagehöhe und Wechselrichterdaten.
- **Verfügbare Voibos-Horizontdaten** für die jeweiligen Modulpositionen und Höhen. Die Verfügbarkeit wird bei der Einrichtung geprüft.
- **Optional vorhandene Ist-Sensoren** für PV-Leistung und erzeugte Energie, wenn du Tagesvergleiche, Kalibrierung oder Leistungsvergleiche verwenden möchtest. Für die reine Prognose sind sie nicht erforderlich.

## So startest du

1. Öffne [PVPROG im Home-Assistant-Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=markusforsterhtlwy&repository=pvprog&category=integration), verbinde bei Bedarf GitHub und füge das Repository hinzu.
2. Installiere die veröffentlichte Version und starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → PVPROG** und richte Standort, Wechselrichter und Modulflächen ein.
4. Wähle im Energie-Dashboard deinen PVPROG-Anlageneintrag als Solarprognoseanbieter aus.

Die [Schritt-für-Schritt-Anleitung](docs/home-assistant.md) erklärt alle Einstellungen, die manuelle Installation und die Übernahme einer bestehenden Installation. Bei der Übernahme bleibt dein vorhandener PVPROG-Konfigurationseintrag bestehen; Anlagenkonfiguration und Archive werden weiterverwendet.

## Wetter, Horizont und lokale Daten

PVPROG nutzt **GeoSphere Seamless über Open-Meteo** mit C-LAEF- und ECMWF-Wetterdaten sowie **Voibos** für den Gelände- und Oberflächenhorizont. Optional ergänzen **DWD ICON-D2**-Strahlungswerte im 15-Minuten-Raster die kurzfristige Prognose. Die lokale Berechnung berücksichtigt Sonnenstand, Einstrahlung, Bodenreflexion, Modultemperatur, Verluste und Wechselrichtergrenzen.

Wetter- und Horizontabfragen übermitteln die dafür benötigten Standortangaben an die jeweiligen Anbieter; bei Voibos gehört dazu die Modulhöhe. Prognosearchive, aufgezeichnete Produktionsmesswerte und die Kalibrierung bleiben lokal in Home Assistant. Die Archivierung ist einstellbar, mit einer Aufbewahrung von 1–365 Tagen.

Eine Prognose bleibt wetter- und modellabhängig. Mit zunehmendem Vorhersageabstand wächst die Unsicherheit; die 15-Minuten-Ausgabe erhöht die Auflösung der zugrunde liegenden Wetterdaten nicht. Elektrische Teilverschattung einzelner Module und Bypassdioden werden nicht detailliert simuliert.

## Hilfe und weiterführende Informationen

- [Einrichtung, Sensoren und Energie-Dashboard](docs/home-assistant.md)
- [Strahlungsdiagnose und Datenexport](docs/home-assistant.md#optionale-strahlungsdiagnose)
- [Voibos und Horizontprofile](docs/voibos.md)
- [Probleme melden](https://github.com/markusforsterhtlwy/pvprog/issues)
- [Standalone-Betrieb](docs/getting-started.md) und [HTTP-Schnittstelle](docs/api.md)

PVPROG steht unter der **[MIT-Lizenz](LICENSE)**. Verwendete Pakete, Datenquellen und deren jeweilige Lizenz- und Nutzungsbedingungen sind im [Paket- und Lizenzverzeichnis](THIRD_PARTY_NOTICES.md) aufgeführt.
