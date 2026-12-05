"""Rechenweg snowboard_alpin (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Abfahrten = Bewegung auf der Spur ohne Liftfahrten (Fassung 002), Schwünge/Carves aus dem GPS mit Last je "
          "Schwung; Sprints.",
    "en": "Runs = movement on the track without lift rides (version 002), turns/carves from GPS with load per turn; "
          "sprints.",
}
# Fassung 002 (Jans OK 05.12.2026): rueckwirkend fuer alle Schnee-Sessions (ab None) — im Bestand nur Jans eigene.
BAUSTEINE: dict = {
    "detect_v2": [("detect_v2_002", None)],   # Despike gegen Rohwerte + Liftfahrten abtrennen
    "schwung": [("schwung_002", None)],       # Last je Schwung (mit Schwerkraft, GPS + Beschleunigung)
}
