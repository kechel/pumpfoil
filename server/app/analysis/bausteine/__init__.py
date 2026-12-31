"""Neuere Fassungen einzelner Analyse-Module (`<name>_<NNN>.py`), eingetragen in `analysis/rechenwege/<sportart>.py`.

Fassung 001 jedes Moduls ist das Modul unter `analysis/` selbst (Kurzbeschreibung unten in MODULE_001). Dateien hier
werden nach der Freigabe (../scripts/analyse-freigeben.py) nie mehr geaendert.

PFLICHT in jeder Bausteindatei (tests/test_rechenwege.py prueft es), waehrend der Entwicklung frei zu schreiben:
    BESCHREIBUNG = {"de": "was drin ist, Kurzform", "en": "..."}
    AENDERUNGEN  = {"de": "Changelog gegenueber der vorigen Fassung", "en": "..."}
`AENDERUNGEN` wird mit der Fassung angekuendigt (Erklaerung der Fassung, Admin › Auswertung).
"""

# Kurzbeschreibung der Module in Fassung 001 (die ueber rechenwege.modul() je Sportart ersetzbar sind).
MODULE_001: dict[str, dict[str, str]] = {
    "gpsverlust": {"de": "Rechnet das Gerät im Wasser ohne GPS weiter, zählen diese Punkte nicht: kein Höchsttempo daraus, der Lauf endet am letzten belegten Punkt",
                   "en": "When the device keeps extrapolating without GPS in the water, those points do not count: no top speed from them, the run ends at the last proven point"},
    "autofahrt": {"de": "Autofahrten aus den rohen Punkten erkennen (Schwelle je Sportart)",
                  "en": "Detect car rides from the raw points (threshold per sport)"},
    "timebase": {"de": "Zeitachse der Beschleunigung (Blockzeiten, gemessene Rate, Garmin-Versatz)",
                 "en": "Acceleration time axis (chunk times, measured rate, Garmin offset)"},
    "foil_model": {"de": "Handgelenk-Modell: Foiling-Maske und Aufsprung-Impulse",
                   "en": "Wrist model: foiling mask and jump impulses"},
    "gps": {"de": "GPS-Auswertung, Empfindlichkeits-Voreinstellungen, Grenzen je Sportart",
            "en": "GPS analysis, sensitivity presets, limits per sport"},
    "detect_v2": {"de": "Lauferkennung v2 (Fenster, Zeitachse, Zuschnitt, Fremdkraft)",
                  "en": "Run detection v2 (windows, time axis, trimming, external power)"},
    "windlauf": {"de": "Wind-Sportarten: Schwellen aus der Tempo-Lücke", "en": "Wind sports: thresholds from the speed gap"},
    "paddellauf": {"de": "Paddeln/Schnee: feste langsame Schwellen", "en": "Paddling/snow: fixed slow thresholds"},
    "v3.nachbearbeitung": {"de": "Erkennung v3: Nachbearbeitung der Läufe mit dem Erkennungsmodell",
                           "en": "Detection v3: run post-processing with the detection model"},
    "empfindlichkeit": {"de": "Empfindlichkeit fügt nur zusätzliche Läufe hinzu", "en": "Sensitivity only adds extra runs"},
    "laufstart": {"de": "Laufstart bis zum Losfahren zurückziehen", "en": "Move run start back to the push-off"},
    "startversuche": {"de": "Startversuche zählen", "en": "Count start attempts"},
    "preview": {"de": "Spur-Vorschau", "en": "Track preview"},
    "sportregel": {"de": "Merkmale der Sportart-Regel", "en": "Sport rule features"},
    "sportauto": {"de": "Sportart-Automatik („ist das Pumpfoil?“)", "en": "Automatic sport check (\"is this pump foiling?\")"},
    "lage_cache": {"de": "Brett-Lage je Lauf (Handy am Brett)", "en": "Board attitude per run (phone on the board)"},
    "sprint": {"de": "Fliegende Sprints 100/200/300 m und 1 min", "en": "Flying sprints 100/200/300 m and 1 min"},
    "schwung": {"de": "Schwünge/Carves aus dem GPS (Ski, Snowboard)", "en": "Turns/carves from GPS (ski, snowboard)"},
    "pumpgleit": {"de": "Pump-/Gleit-Erkennung pg-1", "en": "Pump/glide detection pg-1"},
}
