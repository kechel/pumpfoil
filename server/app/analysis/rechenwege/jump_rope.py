"""Rechenweg jump_rope (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Serien, Sprünge und Takt allein aus der Beschleunigung am Handgelenk, auch ohne GPS; unter 3 Sprüngen ein Versuch; An- und "
          "Ausschwingen zählt nicht mit. "
          "Keine Strecke, kein Tempo, keine Pumps; zählt nicht als Foilen.",
    "en": "Streaks, jumps and rhythm from the acceleration at the wrist alone, also without GPS; fewer than 3 jumps is an "
          "attempt; swinging in and out does not count. No distance, speed or pumps; does not count as foiling.",
}
# Neue Sportart (Jans OK 26.12.2026, Wunsch eines Nutzers): die letzte Stufe ersetzt die Laeufe des Kerns.
# 004 (Jans OK 28.12.2026, rueckwirkend): schwache Randgipfel sind kein Sprung, geeicht an einer mitgezaehlten Aufnahme.
BAUSTEINE: dict = {"pumpgleit": [("pumpgleit_003", None), ("pumpgleit_004", None)]}
