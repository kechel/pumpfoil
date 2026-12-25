"""Rechenweg ski_touring (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Abfahrten = Bewegung auf der Spur mit mindestens 6 Höhenmetern Verlust, ohne Fußwege, flaches Schieben und "
          "Lifte; Aufstieg mit Höhenmetern und Zeit in Bewegung; Schwünge/Carves wie bei Ski (alpin); Höhe aus der Datei, "
          "sonst aus dem Geländemodell (Copernicus DEM GLO-30); keine Pumps/Gleitphasen; Sprints.",
    "en": "Descents = movement on the track that loses at least 6 vertical metres, without walks, flat pushing and lifts; "
          "climb with vertical metres and moving time; turns/carves as for ski (alpine); altitude from the file, otherwise "
          "from a terrain model (Copernicus DEM GLO-30); no pumps/glides; sprints.",
}
# Neue Sportart (Jans OK 25.12.2026, Wunsch eines Nutzers), darum gleich mit den neuesten Schnee-Bausteinen ab None.
BAUSTEINE: dict = {
    "detect_v2": [("detect_v2_006", None)],     # 005 + Mindest-Hoehenverlust, Aufstieg ist kein Lift
    "schwung": [("schwung_007", None),          # 006 + Aufstieg (Hoehenmeter, Gehzeit)
                ("schwung_008", None)],         # 007 + Liste der einzelnen Aufstiege
    "pumpgleit": [("pumpgleit_002", None)],     # Pumps/Gleiten aus
}
