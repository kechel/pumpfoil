"""Sensoren je Sportart auf der Uhr (Jan, 27.12.2026: „tanzen auch direkt in meiner garmin-app mit gyro als erstes … vielleicht
erstmal im profil nur fuer admins auswaehlbar").

Die Uhr weiss nichts ueber einzelne Sportarten: sie bekommt je Eintrag in `sports` (GET /api/devices/config) mit, was abweicht.
  gps  = 0   kein GPS einschalten, nicht darauf warten; Puls kommt als eigener Kanal `hr`
  gyro = 1   Kreisel im Takt der Beschleunigung (Kanal `gyro`)
Fehlt eine Angabe, nimmt die Uhr auf wie immer. Nur Uhren, die mit `sp=2` fragen, verstehen das (Garmin ab 1.0.107,
watch/source/Sensoren.mc); aeltere bekommen weder die Angaben noch die Zusatz-Sportarten — sie wuerden eine Tanzstunde mit GPS
als Pumpfoil-Fahrt aufzeichnen.

Eigenes Modul statt Feldern in data/sportarten.json: deren Eintraege haengen am Fingerabdruck der freigegebenen Auswertung.
"""
from __future__ import annotations

# Zusatz-Sportarten der Uhr, die (noch) nicht zur oeffentlichen Liste gehoeren. Auswahl im Profil: Einstellung `uhr_sport_extra`.
EXTRA: dict[str, dict] = {
    # Aufnahme wie die Tanz-App (watch-dance/): der Server macht daraus sport = "dance" (api/ingest.py), sport_class = "other".
    "dance": {"uhr": "Dance", "namen": {"de": "Tanzen", "en": "Dance"}, "nur_admin": True, "gps": 0, "gyro": 1},
}
_ANGABEN = ("gps", "gyro")
UHR_MAX = 6   # mehr nimmt keine Uhr an (Sport.mc)


def waehlbar(user) -> list[str]:
    return [k for k, e in EXTRA.items() if not e["nur_admin"] or bool(getattr(user, "is_admin", False))]


def bereinigt(user, werte) -> list[str]:
    """Aus einem Einstellungs-Patch: nur Bekanntes, das dieser Nutzer waehlen darf."""
    ok = waehlbar(user)
    return [k for k in ok if isinstance(werte, list) and k in werte]


def ergaenzen(liste: list[dict], user, settings: dict) -> list[dict]:
    """Uhr-Liste [{id, name}] um die gewaehlten Zusatz-Sportarten samt Sensor-Angaben ergaenzen (hoechstens UHR_MAX, die
    Zusatz-Sportarten verdraengen notfalls die letzten; der Standard steht vorn und bleibt)."""
    extra = [{"id": k, "name": EXTRA[k]["uhr"], **{a: EXTRA[k][a] for a in _ANGABEN if a in EXTRA[k]}}
             for k in bereinigt(user, settings.get("uhr_sport_extra"))]
    return liste[:max(1, UHR_MAX - len(extra))] + extra
