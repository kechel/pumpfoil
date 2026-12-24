"""Rechenweg ski_alpin (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Abfahrten = Bewegung auf der Spur ohne Liftfahrten (Geometrie, Höhe, Halt im Lift) und Fußwege, Schwünge/Carves aus "
          "dem GPS mit Last je Schwung (0,5-s-Mittel der Beschleunigung), Höhenmeter aus der Datei, sonst aus dem Geländemodell (Copernicus DEM GLO-30); keine "
          "Pumps/Gleitphasen; Sprints.",
    "en": "Runs = movement on the track without lift rides (geometry, altitude, stops) and walks, turns/carves from GPS with "
          "load per turn (0.5 s mean of the acceleration), vertical metres from the file, otherwise from a terrain model (Copernicus DEM GLO-30); no "
          "pumps/glides; sprints.",
}
# Fassung 002 (Jans OK 05.12.2026): rueckwirkend fuer alle Schnee-Sessions (ab None) — im Bestand nur Jans eigene.
# Fassung 004 (Jans OK 07.12.2026): Hoehe aus dem Gelaendemodell fuer Aufnahmen ohne eigene Hoehe, ebenfalls rueckwirkend
# (Bestand 07.12.2026: Jans Snowboard-Aufnahmen und eine Ski-Aufnahme eines weiteren Kontos).
BAUSTEINE: dict = {
    "detect_v2": [("detect_v2_002", None), ("detect_v2_003", None),
                  ("detect_v2_004", None),
                  ("detect_v2_005", None)],   # 002 Despike + Lifte; 003 Lift per Hoehe + Halt; 004 Hoehe auch aus Gelaende;
                                              # 005 Fusswege (< 8 km/h) zaehlen nicht (Jans OK 24.12.2026), rueckwirkend
    "schwung": [("schwung_002", None), ("schwung_003", None),
                ("schwung_004", None),
                ("schwung_005", None),
                ("schwung_006", None)],   # 002 Last je Schwung; 003 + Hoehenmeter, Presets; 004 Hoehe auch aus Gelaende;
                                          # 005 ohne Schwuenge am Laufrand/vor Halt, Sensor-Anschlag -> GPS-Last;
                                          # 006 Last = 0,5-s-Vektormittel statt 1-s-Betragsmittel (Jans OK 12.12.2026)
    "pumpgleit": [("pumpgleit_002", None)],   # Pumps/Gleiten aus (Jan 05.12.2026), auch die alte Zaehlung im Kern
}
