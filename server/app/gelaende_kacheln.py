"""Freigegebene Kacheln des Gelaendemodells (app/gelaende.py) mit SHA-256 der Datei — 07.12.2026.

Nur Kacheln aus dieser Liste werden benutzt, und nur, wenn die Datei genau diese Pruefsumme hat. So rechnet jeder
Knoten im Netz mit denselben Bytes, egal wann er die Kachel geholt hat (Copernicus veroeffentlicht neue Ausgaben). Die
Liste ist Code: sie zaehlt zur Import-Huelle der Schnee-Bausteine und damit zum Fingerabdruck der Rechenwege
ski_alpin/snowboard_alpin (federation/netzprofil.py) — eine neue Kachel rechnet netzweit nur Schnee-Sessions nach.

Pflege: `scripts/gelaende-kacheln.py freigeben N47E013` (laedt, prueft das Format, traegt ein), nie von Hand raten.
Kachel = 1°x1°, benannt nach der Suedwest-Ecke (N47E013 = 47-48° N, 13-14° O).
"""

KACHELN: dict[str, str] = {
    "N46E005": "8fac93eb4ebc73a060e0fc93ff83d1344d5a795c87da74b5beddce7df2fd4816",
    "N46E006": "43372378d9fdbcba2d8acd6a2b58c8a0d19ba7d2d49e16297bc48d9365f26493",
    "N47E013": "0c5ae70d6d58212f8ecd001c0e1a88e374ea42457a16d8ca0ac971fc2c29c680",
    "N61E024": "8edde8d512484b6db63dca335efac43e42ac0fb988f359a5411cd1bd1e4c7d50",
    "N61E025": "d30c76834081ababaa38794ab2a2171444deafd9808b0ca7be697cb9d33eec50",
}
