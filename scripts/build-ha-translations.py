"""Generate matching English/German HA translation resources from one field catalogue."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "pvprog"

FIELDS = {
    "radiation_enabled": ("Enable site parameters", "Standortparameter aktivieren"),
    "radiation_model": ("Weather model", "Wettermodell"),
    "beam_gain": ("Direct radiation factor", "Direktfaktor"),
    "diffuse_gain_diffuse_rich": (
        "Diffuse factor",
        "Diffusfaktor",
    ),
    "release_minutes": (
        "Release delay (minutes)",
        "Freigabeverzögerung (Minuten)",
    ),
    "weather_mode": ("Weather forecast", "Wetterprognose"),
    "compare_weather_models": (
        "Calculate GeoSphere reference forecast in parallel",
        "GeoSphere-Referenzprognose parallel berechnen",
    ),
    "counter_gap_max_minutes": (
        "Maximum counter gap (minutes between valid readings)",
        "Maximale Zählerlücke (Minuten zwischen gültigen Ständen)",
    ),
    "min_counter_observed_coverage_percent": (
        "Minimum counter coverage without bridging (%, 0 = off)",
        "Mindestabdeckung ohne Zählerüberbrückung (%, 0 = aus)",
    ),
    "diagnostics_enabled": (
        "Archive radiation and visibility diagnostics",
        "Strahlungs- und Sichtbarkeitsdiagnose archivieren",
    ),
    "enabled": ("Enable automatic AC correction", "Automatische AC-Korrektur aktivieren"),
    "window_days": ("Training window (days)", "Lernzeitraum (Tage)"),
    "min_days": ("Minimum complete days", "Mindestanzahl vollständiger Tage"),
    "restart_learning": ("Restart learning on save", "Lernen beim Speichern neu beginnen"),
    "forecast_days": (
        "Forecast horizon (days, 24 hours each)",
        "Prognosezeitraum (Tage zu je 24 Stunden)",
    ),
    "archive_enabled": (
        "Archive forecasts and actual readings",
        "Prognosen und Ist-Werte archivieren",
    ),
    "retention_days": ("Retention (days)", "Aufbewahrung (Tage)"),
    "power_sensor": ("Measured PV power (optional)", "Gemessene PV-Leistung (optional)"),
    "energy_sensor": (
        "PV generation counter (optional)",
        "Zähler für erzeugte PV-Energie (optional)",
    ),
    "name": ("Name", "Name"),
    "latitude": ("Latitude", "Breitengrad"),
    "longitude": ("Longitude", "Längengrad"),
    "elevation_m": ("Ground elevation (m)", "Geländehöhe (m)"),
    "albedo": ("Ground albedo", "Bodenreflexionsgrad"),
    "action": ("Action", "Aktion"),
    "selected": ("Select item", "Eintrag auswählen"),
    "ac_power_w": ("Rated AC power (W)", "AC-Nennleistung (W)"),
    "efficiency_percent": ("Inverter efficiency (%)", "Wechselrichterwirkungsgrad (%)"),
    "startup_dc_w": ("DC startup threshold (W)", "DC-Einschaltgrenze (W)"),
    "ac_limit_w": ("Optional AC limit (W)", "Optionale AC-Begrenzung (W)"),
    "inverter_id": ("Inverter", "Wechselrichter"),
    "peak_power_kwp": ("Installed DC power (kWp)", "Installierte DC-Leistung (kWp)"),
    "tilt_deg": ("Module tilt (°)", "Modulneigung (°)"),
    "azimuth_deg": ("Azimuth (° clockwise from north)", "Azimut (° im Uhrzeigersinn ab Nord)"),
    "height_above_ground_m": ("Module height above ground (m)", "Modulhöhe über Gelände (m)"),
    "loss_percent": ("Other DC losses (%)", "Sonstige DC-Verluste (%)"),
    "temperature_coefficient_percent_per_k": (
        "Temperature coefficient (%/K)",
        "Temperaturkoeffizient (%/K)",
    ),
    "temperature_u0": ("Faiman U0", "Faiman U0"),
    "temperature_u1": ("Faiman U1", "Faiman U1"),
    "own_location": ("Use separate module coordinates", "Eigene Modulkoordinaten verwenden"),
    "refresh_minutes": ("Weather update interval (minutes)", "Wetter-Aktualisierung (Minuten)"),
    "cache_days": ("Horizon cache lifetime (days)", "Gültigkeit des Horizontcaches (Tage)"),
    "retry_hours": (
        "Retry interval after a horizon error (hours)",
        "Wartezeit nach Horizontfehler (Stunden)",
    ),
    "profile": ("Voibos horizon profile", "Voibos-Horizontprofil"),
}
STEPS = {
    "radiation_calibration": (
        "Calibration parameters per weather model",
        "Kalibrierparameter je Wettermodell",
        ["radiation_enabled", "radiation_model"],
    ),
    "radiation_parameters": (
        "Direct and diffuse factors",
        "Direktfaktor und Diffusfaktor",
        ["beam_gain", "diffuse_gain_diffuse_rich"],
    ),
    "radiation_arrays": (
        "Release delays per string",
        "Freigabeverzögerungen je Strang",
        ["action", "selected"],
    ),
    "radiation_delay": ("Release delay", "Freigabeverzögerung", ["release_minutes"]),
    "diagnostics": ("Radiation diagnostics", "Strahlungsdiagnose", ["diagnostics_enabled"]),
    "calibration": (
        "Automatic AC correction",
        "Automatische AC-Korrektur",
        ["enabled", "window_days", "min_days", "restart_learning"],
    ),
    "recording": (
        "Archive and actual sensors",
        "Archiv und Ist-Sensoren",
        [
            "archive_enabled",
            "retention_days",
            "power_sensor",
            "energy_sensor",
            "counter_gap_max_minutes",
            "min_counter_observed_coverage_percent",
        ],
    ),
    "site": (
        "Plant location",
        "Anlagenstandort",
        ["name", "latitude", "longitude", "elevation_m", "albedo"],
    ),
    "menu": ("Plant configuration", "Anlage konfigurieren", ["action"]),
    "inverters": ("Manage inverters", "Wechselrichter verwalten", ["action", "selected"]),
    "arrays": ("Manage module areas", "Modulflächen verwalten", ["action", "selected"]),
    "inverter": (
        "Inverter",
        "Wechselrichter",
        ["name", "ac_power_w", "efficiency_percent", "startup_dc_w", "ac_limit_w"],
    ),
    "array": (
        "Module area",
        "Modulfläche",
        [
            "name",
            "inverter_id",
            "peak_power_kwp",
            "tilt_deg",
            "azimuth_deg",
            "height_above_ground_m",
            "loss_percent",
            "temperature_coefficient_percent_per_k",
            "temperature_u0",
            "temperature_u1",
            "own_location",
            "latitude",
            "longitude",
        ],
    ),
    "settings": (
        "Forecast settings",
        "Prognoseeinstellungen",
        [
            "forecast_days",
            "weather_mode",
            "compare_weather_models",
            "refresh_minutes",
            "cache_days",
            "retry_hours",
            "profile",
        ],
    ),
}
ERRORS = {
    "invalid_calibration": (
        "Select 7–90 whole window days and 3–30 minimum days, not more than the window.",
        "Lernzeitraum: 7–90 ganze Tage. Mindestanzahl: 3–30, "
        "höchstens so groß wie der Lernzeitraum.",
    ),
    "invalid_recording": (
        "Choose measured power (W/kW/MW) and accumulated generation (Wh/kWh/MWh, "
        "state class total or total_increasing). PVPROG forecasts cannot be used. "
        "Retention: 1–365 whole days. Counter gap: 5–180 whole minutes. Coverage: 0–100%.",
        "Gemessene Leistung (W/kW/MW) und einen Erzeugungszähler "
        "(Wh/kWh/MWh, Zustandsklasse total oder total_increasing) auswählen. "
        "PVPROG-Prognosen sind keine Ist-Sensoren. Aufbewahrung: 1–365 ganze Tage. "
        "Zählerlücke: 5–180 ganze Minuten. Mindestabdeckung: 0–100 %.",
    ),
    "invalid_site": (
        "Check the name, coordinates, elevation and albedo.",
        "Bitte Name, Koordinaten, Höhe und Reflexionsgrad prüfen.",
    ),
    "invalid_inverter": (
        "Check the inverter name and electrical parameters.",
        "Bitte Wechselrichtername und elektrische Parameter prüfen.",
    ),
    "invalid_array": (
        "Check the module parameters and inverter assignment.",
        "Bitte Modulparameter und Wechselrichterzuordnung prüfen.",
    ),
    "invalid_settings": (
        "Check the forecast range (1–7 whole days), update interval and horizon settings.",
        "Bitte Prognosezeitraum (1–7 ganze Tage), Aktualisierung und Horizonteinstellungen prüfen.",
    ),
    "choose_item": (
        "Choose an item to edit or remove.",
        "Bitte einen Eintrag zum Bearbeiten oder Entfernen auswählen.",
    ),
    "inverter_in_use": (
        "Reassign or remove this inverter's module areas first.",
        "Bitte zuerst zugehörige Modulflächen umhängen oder entfernen.",
    ),
    "add_inverter_first": (
        "Add an inverter before creating a module area.",
        "Bitte zuerst einen Wechselrichter anlegen.",
    ),
    "incomplete_plant": (
        "Add at least one inverter and assign at least one module area to every inverter.",
        "Bitte mindestens einen Wechselrichter anlegen und jedem Wechselrichter "
        "mindestens eine Modulfläche zuordnen.",
    ),
    "cannot_fetch_horizon": (
        "The Voibos horizon could not be loaded. Check connectivity, position and height. "
        "Choose Save again to retry.",
        "Der Voibos-Horizont konnte nicht geladen werden. Verbindung, Position und Höhe prüfen. "
        "Zum erneuten Versuch nochmals Speichern wählen.",
    ),
}
SENSORS = {
    "weather_ghi": ("Forecast GHI", "Prognose GHI"),
    "weather_dni": ("Forecast DNI", "Prognose DNI"),
    "weather_dhi": ("Forecast DHI", "Prognose DHI"),
    "weather_cloud_cover": ("Forecast cloud cover", "Prognose Bewölkungsgrad"),
    "weather_condition": (
        "Forecast cloud and weather condition",
        "Prognose Bewölkungs-/Wetterstatus",
    ),
    "model_comparison_status": ("Weather model comparison status", "Status Wettermodellvergleich"),
    "model_hybrid_today_kwh": ("Hybrid raw yield today", "Hybrid-Rohprognose heute"),
    "model_geosphere_today_kwh": ("GeoSphere raw yield today", "GeoSphere-Rohprognose heute"),
    "model_difference_today_kwh": ("Raw forecast difference today", "Rohprognosedifferenz heute"),
    "model_comparison_series": ("Weather model comparison series", "Wettermodellvergleich Verlauf"),
    "model_hybrid_error_yesterday_kwh": (
        "Hybrid raw error yesterday",
        "Hybrid-Rohabweichung gestern",
    ),
    "model_geosphere_error_yesterday_kwh": (
        "GeoSphere raw error yesterday",
        "GeoSphere-Rohabweichung gestern",
    ),
    "model_improvement_yesterday_kwh": (
        "Absolute error reduction yesterday",
        "Verringerung absoluter Fehler gestern",
    ),
    "diagnostic_status": ("Radiation diagnostic status", "Status Strahlungsdiagnose"),
    "diagnostic_visible_error_w": (
        "Diagnostic error visible sun",
        "Diagnose Abweichung Sonne sichtbar",
    ),
    "diagnostic_hidden_error_w": (
        "Diagnostic error hidden sun",
        "Diagnose Abweichung Sonne verdeckt",
    ),
    "diagnostic_transition_error_w": (
        "Diagnostic error sun transition",
        "Diagnose Abweichung Sonnenübergang",
    ),
    "diagnostic_mixed_error_w": (
        "Diagnostic error mixed visibility",
        "Diagnose Abweichung Flächen unterschiedlich",
    ),
    "calibration_factor": ("Calibration factor", "Kalibrierungsfaktor"),
    "calibration_training_days": ("Calibration training days", "Kalibrierung Lerntage"),
    "calibration_status": ("Calibration status", "Kalibrierungsstatus"),
    "comparison_forecast_yesterday_kwh": (
        "Forecast yesterday at day start",
        "Prognose gestern zum Tagesbeginn",
    ),
    "comparison_actual_yesterday_kwh": ("Actual yield yesterday", "Ist-Ertrag gestern"),
    "comparison_error_yesterday_kwh": ("Yield deviation yesterday", "Ertragsabweichung gestern"),
    "comparison_error_yesterday_percent": (
        "Yield deviation yesterday in percent",
        "Ertragsabweichung gestern in Prozent",
    ),
    "comparison_coverage_yesterday_percent": (
        "Observation coverage yesterday",
        "Messabdeckung gestern",
    ),
    "comparison_status": ("Daily comparison status", "Status Tagesvergleich"),
    "comparison_history": ("Daily comparison history", "Tagesvergleich Verlauf"),
    "energy_forecast_kwh": ("Energy over forecast horizon", "Ertrag im Prognosezeitraum"),
    **{
        f"energy_day_{offset}_kwh": (
            f"Estimated yield in {offset} days",
            f"Ertrag in {offset} Tagen",
        )
        for offset in range(2, 7)
    },
    "energy_today_kwh": ("Estimated yield today", "Ertrag heute"),
    "forecast_power_w": ("Forecast power", "Prognoseleistung"),
    "energy_next_hour_kwh": ("Energy next hour", "Energie nächste Stunde"),
    "energy_remaining_today_kwh": ("Remaining energy today", "Restproduktion heute"),
    "energy_tomorrow_kwh": ("Energy tomorrow", "Ertrag morgen"),
    "energy_next_24h_kwh": ("Energy next 24 hours", "Energie nächste 24 Stunden"),
    "energy_next_48h_kwh": ("Energy next 48 hours", "Energie nächste 48 Stunden"),
    "peak_power_w": ("Forecast peak power", "Prognostizierte Leistungsspitze"),
    "peak_interval_start": ("Forecast peak time", "Zeitpunkt der Leistungsspitze"),
    "forecast_series": ("Forecast series", "Prognoseverlauf"),
    "generated_at": ("Forecast calculated at", "Prognose berechnet am"),
    "status": ("Forecast status", "Prognosestatus"),
}


def build():
    for language, index in (("en", 0), ("de", 1)):
        steps = {
            key: {
                "title": values[index],
                "data": {field: FIELDS[field][index] for field in values[2]},
            }
            for key, values in STEPS.items()
        }
        steps["menu"]["description"] = (
            "{name}: {inverters} inverter(s), {arrays} module area(s). "
            "Configure the plant, then choose Save."
            if index == 0
            else "{name}: {inverters} Wechselrichter, {arrays} Modulflächen. "
            "Anlage bearbeiten und anschließend Speichern wählen."
        )
        steps["array"]["description"] = (
            "Voibos uses the module height above the ground. "
            "Separate coordinates are used only when enabled."
            if index == 0
            else "Voibos verwendet die Modulhöhe über dem Gelände. "
            "Eigene Koordinaten werden nur bei aktivierter Option verwendet."
        )
        steps["site"]["description"] = (
            "For installations in Austria. Calendar outputs use Europe/Vienna. "
            "Voibos supplies the ground elevation when available."
            if index == 0
            else "Für Anlagen in Österreich. Kalenderwerte verwenden Europe/Vienna. "
            "Voibos liefert die Geländehöhe, sofern verfügbar."
        )
        steps["recording"]["description"] = (
            "Optional sensors for the whole plant, not grid export. Readings are saved every "
            "minute while archiving is enabled. Counter resets and unavailable states are "
            "preserved. Closed days are compared with the last forecast before day start. "
            "Clear a field to stop recording it."
            " Counter gaps require monotonic values without reset indications. The optional "
            "coverage minimum applies before bridging; all energy must still be accounted for."
            if index == 0
            else "Optionale Ist-Sensoren der Gesamtanlage, keine Netzeinspeisung. Bei aktiviertem "
            "Archiv werden Werte minütlich gespeichert. Zählerrücksetzungen und Ausfälle bleiben "
            "erhalten. Abgeschlossene Tage werden mit der letzten Prognose vor Tagesbeginn "
            "verglichen. Zum Entfernen die Auswahl leeren."
            " Zählerlücken nur bei monotonen Werten ohne Rücksetzungshinweis. Die optionale "
            "Mindestabdeckung gilt ohne Überbrückungen; ungeklärte Energie bleibt ausgeschlossen."
        )
        steps["calibration"]["description"] = (
            "Learn an additional plant-wide AC correction after the inverter from complete "
            "archived days. Default: 7 days within "
            "30 days, bounded to 0.70–1.30. Until enough data exists the factor is 1. "
            "Restarting excludes earlier days without deleting the archive. Save in the overview."
            if index == 0
            else "Zusätzliche anlagenweite AC-Korrektur nach dem Wechselrichter aus vollständigen "
            "archivierten Tagen. Standard: 7 Tage "
            "innerhalb von 30 Tagen, Faktor begrenzt auf 0,70–1,30. Bis genügend Daten vorliegen, "
            "gilt Faktor 1. Neustart schließt frühere Tage aus und erhält das Archiv. "
            "Anschließend in der Übersicht speichern."
        )
        steps["radiation_calibration"]["description"] = (
            "Parameters belong to this plant and radiation model. ICON gaps and the fallback "
            "automatically use GeoSphere's parameters. Analysed reference values are offered "
            "only for the matching location and plant. Save in the overview."
            if index == 0
            else "Werte gelten für diese Anlage und das gewählte Strahlungsmodell. ICON-Lücken und "
            "Fallback verwenden automatisch die GeoSphere-Werte. Analysewerte sind nur am "
            "passenden Standort mit passender Anlage vorbelegt. In der Übersicht speichern."
        )
        steps["radiation_parameters"]["description"] = (
            "{model}: direct factor and diffuse factor before the inverter. The diffuse factor "
            "is blended in with increasing DHI/GHI. Next, configure the release delay per string."
            if index == 0
            else "{model}: Direkt- und Diffusfaktor vor dem Wechselrichter. Der Diffusfaktor wird "
            "mit zunehmendem DHI/GHI eingeblendet. Danach die Freigabeverzögerung "
            "je Strang bearbeiten."
        )
        steps["radiation_arrays"]["description"] = (
            "{model}: select each string to edit its release delay, then save in the overview."
            if index == 0
            else "{model}: Jeden Strang auswählen und seine Freigabeverzögerung bearbeiten. "
            "Anschließend in der Übersicht speichern."
        )
        steps["radiation_arrays"]["data"]["selected"] = (
            "Select string / module area" if index == 0 else "Strang / Modulfläche auswählen"
        )
        steps["radiation_delay"]["description"] = (
            "{model} · {array}: continuous sunlight required after the geometric shadow ends. "
            "A radiation model switch does not restart this delay."
            if index == 0
            else "{model} · {array}: erforderliche durchgehende Sonnensichtbarkeit nach dem "
            "geometrischen Schattenende. Ein Wettermodellwechsel startet die Verzögerung nicht neu."
        )
        steps["diagnostics"]["description"] = (
            "Optional, off by default. Archives irradiance components, cloud cover and calculated "
            "sun visibility per module area. Requires an enabled archive; select measured PV power "
            "for quarter-hour comparisons. Uses additional storage. Save in the overview."
            if index == 0
            else "Optional, standardmäßig aus. Archiviert Strahlungsanteile, Bewölkung und "
            "berechnete "
            "Sonnensichtbarkeit je Modulfläche. Archiv aktivieren und für Viertelstundenvergleiche "
            "die gemessene PV-Leistung auswählen. Benötigt zusätzlichen Speicher. "
            "Anschließend in der Übersicht speichern."
        )
        steps["settings"]["description"] = (
            "Optional ICON-D2: 15-minute radiation where available, then GeoSphere. "
            "Temperature and wind stay from GeoSphere; cloud sources are recorded per interval. "
            "Parallel comparison "
            "uses forecasts before automatic AC correction, with site parameters per model, "
            "and additional calculation/storage. "
            "Save in the overview. "
            if index == 0
            else "Optional ICON-D2: Viertelstundenstrahlung, soweit verfügbar, danach GeoSphere. "
            "Temperatur und Wind bleiben aus GeoSphere; Bewölkungsquellen stehen je Intervall "
            "im Archiv. Parallelvergleich mit "
            "Prognosen vor automatischer AC-Korrektur, mit Standortparametern je Modell, "
            "benötigt zusätzliche Rechenzeit/Speicher. "
            "In der Übersicht speichern. "
        ) + (
            "GeoSphere Seamless: C-LAEF followed by ECMWF. Select 1–7 days, default 7. "
            "The provider determines the model transition. "
            "Incomplete calendar days have no full-day yield."
            if index == 0
            else "GeoSphere Seamless: C-LAEF, anschließend ECMWF. 1–7 Tage, standardmäßig 7. "
            "Der Anbieter bestimmt den Modellübergang. "
            "Unvollständige Kalendertage erhalten keinen Tagesertrag."
        )
        config = {"step": steps, "error": {key: value[index] for key, value in ERRORS.items()}}
        sensors = {key: {"name": value[index]} for key, value in SENSORS.items()}
        sensors["status"]["state"] = {
            "ok": "Ready" if index == 0 else "Bereit",
            "degraded": "Degraded" if index == 0 else "Eingeschränkt",
        }
        sensors["model_comparison_status"]["state"] = {
            "active": "Active" if index == 0 else "Aktiv",
            "disabled": "Disabled" if index == 0 else "Deaktiviert",
            "waiting": "Waiting" if index == 0 else "Warte auf Berechnung",
            "fallback": "GeoSphere fallback" if index == 0 else "Rückfall auf GeoSphere",
        }
        sensors["comparison_status"]["state"] = {
            key: value[index]
            for key, value in {
                "ok": ("Complete", "Vollständig"),
                "no_forecast": ("No forecast before day start", "Keine Prognose vor Tagesbeginn"),
                "no_actuals": ("No observations", "Keine Ist-Werte"),
                "incomplete_actuals": ("Incomplete observations", "Ist-Werte unvollständig"),
                "insufficient_counter_coverage": (
                    "Counter coverage below minimum",
                    "Zählerabdeckung unter Mindestwert",
                ),
                "ambiguous_actuals": (
                    "Ambiguous observation sources",
                    "Ist-Quellen nicht eindeutig",
                ),
                "invalid_forecast": ("Invalid archived forecast", "Archivierte Prognose ungültig"),
                "archive_disabled": ("Archive disabled", "Archiv deaktiviert"),
                "archive_error": ("Archive error", "Archivfehler"),
                "pending": ("Waiting for day boundary readings", "Warte auf Tagesabschluss"),
            }.items()
        }
        sensors["calibration_status"]["state"] = {
            key: value[index]
            for key, value in {
                "active": ("Active", "Aktiv"),
                "learning": ("Learning", "Lernphase"),
                "disabled": ("Disabled", "Deaktiviert"),
                "archive_disabled": ("Archive disabled", "Archiv deaktiviert"),
                "archive_error": ("Archive error", "Archivfehler"),
            }.items()
        }
        sensors["diagnostic_status"]["state"] = {
            key: value[index]
            for key, value in {
                "disabled": ("Disabled", "Deaktiviert"),
                "archive_disabled": ("Archive disabled", "Archiv deaktiviert"),
                "no_power_sensor": ("No measured power selected", "Keine Ist-Leistung ausgewählt"),
                "waiting": (
                    "Waiting for comparable quarters",
                    "Warte auf vergleichbare Viertelstunden",
                ),
                "partial": ("Partially comparable", "Teilweise vergleichbar"),
                "ready": ("Comparable", "Vergleichbar"),
                "archive_error": ("Archive error", "Archivfehler"),
            }.items()
        }
        result = {
            "title": "PVPROG",
            "config": config,
            "options": config,
            "selector": {
                "radiation_model": {
                    "options": {
                        "geosphere_seamless": "GeoSphere Seamless / Fallback",
                        "dwd_icon_d2": "ICON-D2 (15 min)",
                    }
                },
                "weather_mode": {
                    "options": {
                        "geosphere": "GeoSphere Seamless (hourly)"
                        if index == 0
                        else "GeoSphere Seamless (stündlich)",
                        "icon_d2_hybrid": "ICON-D2 (15 min) + GeoSphere Seamless"
                        if index == 0
                        else "ICON-D2 (15 min) + GeoSphere Seamless",
                    }
                },
                "menu_action": {
                    "options": {
                        key: value[index]
                        for key, value in {
                            "site": ("Location", "Standort"),
                            "inverters": ("Inverters", "Wechselrichter"),
                            "arrays": ("Module areas", "Modulflächen"),
                            "settings": ("Forecast settings", "Prognoseeinstellungen"),
                            "recording": ("Archive and actual sensors", "Archiv und Ist-Sensoren"),
                            "calibration": ("Automatic AC correction", "Automatische AC-Korrektur"),
                            "radiation_calibration": (
                                "Calibration parameters per weather model",
                                "Kalibrierparameter je Wettermodell",
                            ),
                            "diagnostics": ("Radiation diagnostics", "Strahlungsdiagnose"),
                            "finish": ("Save", "Speichern"),
                        }.items()
                    }
                },
                "manage_action": {
                    "options": {
                        key: value[index]
                        for key, value in {
                            "add": ("Add", "Hinzufügen"),
                            "edit": ("Edit", "Bearbeiten"),
                            "remove": ("Remove", "Entfernen"),
                            "back": ("Back to overview", "Zur Übersicht"),
                        }.items()
                    }
                },
                "horizon_profile": {
                    "options": {
                        key: value[index]
                        for key, value in {
                            "combined": ("Terrain and surface", "Gelände und Oberfläche"),
                            "terrain": ("Terrain only", "Nur Gelände"),
                            "surface": ("Surface only", "Nur Oberfläche"),
                        }.items()
                    }
                },
            },
            "entity": {
                "sensor": sensors,
                "button": {
                    "refresh_horizon": {
                        "name": "Refresh Voibos horizon"
                        if index == 0
                        else "Voibos-Horizont aktualisieren"
                    }
                },
            },
        }
        text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        (ROOT / "translations").mkdir(exist_ok=True)
        (ROOT / "translations" / f"{language}.json").write_text(text, encoding="utf-8")
        if language == "en":
            (ROOT / "strings.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    build()
