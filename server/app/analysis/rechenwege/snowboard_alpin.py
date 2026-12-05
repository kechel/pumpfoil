"""Rechenweg snowboard_alpin (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Abfahrten = Bewegung auf der Spur ohne Liftfahrten (Fassung 002), Schwünge/Carves aus dem GPS mit Last je "
          "Schwung, Höhenmeter aus der Datei; keine Pumps/Gleitphasen; Sprints.",
    "en": "Runs = movement on the track without lift rides (version 002), turns/carves from GPS with load per turn, "
          "vertical metres from the file; no pumps/glides; sprints.",
}
# Fassung 002 (Jans OK 05.12.2026): rueckwirkend fuer alle Schnee-Sessions (ab None) — im Bestand nur Jans eigene.
BAUSTEINE: dict = {
    "detect_v2": [("detect_v2_002", None)],   # Despike gegen Rohwerte + Liftfahrten abtrennen
    "schwung": [("schwung_002", None), ("schwung_003", None)],   # 002 Last je Schwung; 003 + Hoehenmeter, Presets
    "pumpgleit": [("pumpgleit_002", None)],   # Pumps/Gleiten aus (Jan 05.12.2026), auch die alte Zaehlung im Kern
}
