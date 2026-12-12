"""Rechenweg surf_downwind (Aufbau: rechenwege/__init__.py)."""
# Was dieser Rechenweg rechnet (Kurzform, fuer Betreiber und Admin-Anzeige). Bei jeder neuen Bausteinfassung anpassen.
BESCHREIBUNG = {
    "de": "Läufe wie Pumpfoil (Handgelenk-Modell, GPS, v3), ohne Fremdkraft-Urteil, mit eigenen Tempo-Grenzen (bis "
          "60 km/h); Läufe unter 100 m zählen nur als Paddle-up-Versuch; Laufstart, Sprints.",
    "en": "Runs as for pump foiling (wrist model, GPS, v3), without external-power verdict, with own speed limits (up to "
          "60 km/h); runs under 100 m only count as a paddle-up attempt; run start, sprints.",
}
# Fassung 002 (Jans OK 12.12.2026, Rueckmeldung eines Downwind-Fahrers): rueckwirkend fuer alle Downwind-Sessions.
BAUSTEINE: dict = {
    "laufstart": [("laufstart_002", None)],   # 002 Laeufe unter 100 m = gescheiterter Paddle-up (nur Versuch)
}
