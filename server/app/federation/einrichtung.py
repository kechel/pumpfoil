"""Einrichtungs-Stand eines Knotens fuer Admin › Federation › Einrichtung (11.11.2026).

Jan: „eine liste was genau die nodes alles selber einrichten muessen … in eine federation-admin-seite … inkl.
erklaerungstexten mit allem knowhow". Seit 20.11.2026 auch SCHREIBEND (Jan: „bau mal was geht"):
  * Werte gehen in eine eigene Datei `<DATA_DIR>/einrichtung.env` (nur fuer den Dienst lesbar, 0600), die systemd
    NACH der `.env` laedt (Drop-in, node-deploy.sh) — Werte dort gewinnen. Nie in die Datenbank.
  * Geheimnisse (SECRET, PASS, PRIVATE_KEY, Master-Token …) nur setzen, nie wieder anzeigen.
  * Wirksam erst nach Neustart (Knopf: der Prozess beendet sich, systemd startet ihn neu).
  * Testknoepfe: Mail an den Admin, Weiterleitungs-Adressen (Redirect-URIs) je Login-/Kontoanbieter zum Eintragen.
  * Bereich „Datenschutz": gibt es eine Datenschutz-Seite, und deckt sie die Federation-Abschnitte ab
    (Vorlage datenschutz_vorlage.md, Abschnitte je nach Einstellung dieses Knotens).
Einrichtung eines Knotens: deploy/federation/KNOTEN-EINRICHTEN.md.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from ..config import get_settings

# (Bereich, Env-Variablen (alle noetig), optionale, Hinweis/Fallen)
BEREICHE: list[tuple[str, tuple[str, ...], tuple[str, ...], str]] = [
    ("Adresse", ("BASE_URL",), ("REDIRECT_HOSTS",),
     "Oeffentliche Adresse (https://…), Grundlage fuer Mail-Links und alle OAuth-Weiterleitungen. TLS macht der "
     "Reverse-Proxy vor dem Knoten."),
    ("Geheimnisse", ("JWT_SECRET",), ("FOIL_TOKEN_KEY",),
     "Erzeugt node-setup.sh zufaellig. Nie teilen, nie ins Repo — ein gemeinsamer Wert zweier Knoten wuerde Anmeldungen "
     "uebertragbar machen."),
    ("Mail", ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"), ("SMTP_PORT", "SMTP_FROM", "SMTP_STARTTLS", "KONTAKT_EMAIL"),
     "Ohne Mail steht der Passwort-Link nur im Log. Absender-Domain mit SPF/DKIM einrichten, sonst landet alles im Spam."),
    ("Web-Push", ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY_FILE"), ("VAPID_SUBJECT",),
     "Schluesselpaar je Knoten neu erzeugen (pywebpush erwartet den PRIVATEN Schluessel als Dateipfad)."),
    ("Login Google", ("OAUTH_GOOGLE_CLIENT_ID", "OAUTH_GOOGLE_CLIENT_SECRET"), ("OAUTH_GOOGLE_NATIVE_AUD",),
     "Weiterleitung {BASE_URL}/api/auth/oauth/google/callback eintragen. Die Apps brauchen eigene Client-IDs "
     "(Android: SHA-1 des Signaturschluessels)."),
    ("Login Apple", ("OAUTH_APPLE_CLIENT_ID", "OAUTH_APPLE_TEAM_ID", "OAUTH_APPLE_KEY_ID"),
     ("OAUTH_APPLE_PRIVATE_KEY", "OAUTH_APPLE_KEY_FILE", "OAUTH_APPLE_NATIVE_AUD"),
     "Braucht ein Apple-Entwicklerkonto des Betreibers. Viele Nutzer kommen mit einer Relay-Adresse "
     "(privaterelay.appleid.com) — Mails dorthin gehen nur mit registrierter Absender-Domain."),
    ("Login Facebook", ("OAUTH_FACEBOOK_CLIENT_ID", "OAUTH_FACEBOOK_CLIENT_SECRET"), (),
     "Vorbereitet, bei pumpfoil.org nicht aktiv."),
    ("Polar", ("OAUTH_POLAR_CLIENT_ID", "OAUTH_POLAR_CLIENT_SECRET"), ("OAUTH_POLAR_WEBHOOK_SECRET",),
     "Eigene App bei Polar AccessLink; Webhook-Adresse registrieren. Polar hat angekuendigte Wartungsfenster, in denen "
     "Importe scheitern — dann nicht hektisch suchen."),
    ("Suunto", ("OAUTH_SUUNTO_CLIENT_ID", "OAUTH_SUUNTO_CLIENT_SECRET", "OAUTH_SUUNTO_SUBSCRIPTION_KEY"),
     ("OAUTH_SUUNTO_NOTIFICATION_SECRET", "SUUNTO_API_V3"),
     "Im Suunto-Portal das Secret bei JEDEM Speichern neu eintragen — sonst wird es still ungueltig (invalid_client)."),
    # COROS hat zwei Wege (09.12.2026: die Seite meldete COROS als „nicht eingerichtet", obwohl der MCP-Weg seit 04.09. laeuft —
    # geprueft wurden nur die Werte des Partner-Wegs). Der MCP-Weg ist der aktive (app/api/coros_mcp.py).
    ("COROS", ("OAUTH_COROS_MCP_CLIENT_ID",), ("COROS_MCP_BASE",),
     "Ueber den MCP-Server von COROS, ohne Antrag: oeffentlicher Client (PKCE, kein Secret), einmal registriert. "
     "Tokens gelten 30 Tage und werden vorher erneuert."),
    ("COROS Partner-API", ("OAUTH_COROS_CLIENT_ID", "OAUTH_COROS_CLIENT_SECRET"),
     ("OAUTH_COROS_PUSH_CLIENT", "OAUTH_COROS_PUSH_SECRET", "COROS_API_BASE"),
     "Nur noetig fuer Webhooks/Zwei-Wege-Sync — braucht einen Partnervertrag mit COROS. Der Import laeuft auch ohne, ueber den MCP-Weg darueber."),
    ("Garmin Connect", ("GARMIN_CLIENT_ID", "GARMIN_CLIENT_SECRET"), ("GARMIN_OEFFENTLICH", "GARMIN_TESTER"),
     "Garmin-Developer-Programm je Betreiber, Push-Endpunkte bei Garmin eintragen; erst Testnutzer, dann oeffentlich."),
    ("Strava", ("OAUTH_STRAVA_CLIENT_ID", "OAUTH_STRAVA_CLIENT_SECRET"), (),
     "Bei pumpfoil.org zurueckgestellt (Strava-Bedingungen)."),
]

BEREICHE.append(("Knoten-Betrieb", (), ("FED_HEADLESS", "FED_REST_MASTER", "FED_REST_ARBEITER", "KONTAKT_EMAIL"),
                  "Kopflos (FED_HEADLESS=1): keine Webseite und keine Registrierung, nur Federation, REST und Uhren; Admins "
                  "behalten den Zugang. FED_REST_MASTER = Master-Token fuer den Betreiber selbst (lang und zufaellig). "
                  "FED_REST_ARBEITER = gleichzeitige Auswertungen von REST-Uploads (Vorgabe 2)."))

log = logging.getLogger(__name__)
NICHT_EDITIERBAR = {"JWT_SECRET", "FOIL_TOKEN_KEY"}      # erzeugt node-setup.sh; Aendern meldet alle ab
_GEHEIM = re.compile(r"SECRET|PASS|PRIVATE_KEY|MASTER|SUBSCRIPTION_KEY")
REDIRECTS = {
    "Login Google": "/api/auth/oauth/google/callback",
    "Login Apple": "/api/auth/oauth/apple/callback",
    "Login Facebook": "/api/auth/oauth/facebook/callback",
    "Polar": "/api/integrations/polar/callback",
    "Suunto": "/api/integrations/suunto/callback",
    "COROS": "/api/integrations/coros/mcp/callback",
    "COROS Partner-API": "/api/integrations/coros/callback",
    "Garmin Connect": "/api/integrations/garmin/callback",
    "Strava": "/api/integrations/strava/callback",
}


def editierbar() -> set[str]:
    return {v for _n, noetig, optional, _h in BEREICHE for v in (*noetig, *optional)} - NICHT_EDITIERBAR


def geheim(name: str) -> bool:
    return bool(_GEHEIM.search(name))


def datei() -> Path:
    """Im Datenordner (gehoert dem Dienst, nie vom Deploy ueberschrieben); systemd liest sie per Drop-in nach der .env."""
    return Path(os.environ.get("FED_EINRICHTUNG_DATEI") or (get_settings().data_dir / "einrichtung.env"))


def datei_lesen() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for z in datei().read_text().splitlines():
            if z.strip() and not z.lstrip().startswith("#") and "=" in z:
                k, v = z.split("=", 1)
                out[k.strip()] = v
    except OSError:
        pass
    return out


def setzen(werte: dict, admin: str = "") -> dict:
    """{NAME: wert | "" | null} — leer/null entfernt den Eintrag aus einrichtung.env. Nur bekannte Namen."""
    erlaubt = editierbar()
    neu = datei_lesen()
    for k, v in (werte or {}).items():
        if k not in erlaubt:
            raise ValueError(f"{k} ist hier nicht einstellbar")
        if v is None or str(v).strip() == "":
            neu.pop(k, None)
            continue
        v = str(v).strip()
        if "\n" in v or "\r" in v or len(v) > 8000:
            raise ValueError(f"{k}: ein einzeiliger Wert, hoechstens 8000 Zeichen")
        neu[k] = v
    ziel = datei()
    tmp = ziel.with_suffix(".tmp")
    tmp.write_text("# Einstellungen aus Admin › Federation › Einrichtung — nicht von Hand mischen; gilt nach Neustart\n"
                   + "".join(f"{k}={v}\n" for k, v in sorted(neu.items())))
    os.chmod(tmp, 0o600)
    os.replace(tmp, ziel)
    log.info("Einrichtung: %s geaendert von %s (Werte nicht protokolliert)", sorted((werte or {}).keys()), admin)
    return {"gespeichert": sorted((werte or {}).keys()), "neustart_noetig": True}


def neustart() -> dict:
    """Prozess beendet sich nach 1 s mit Code 3; systemd (Restart=on-failure) startet ihn neu und liest die Dateien."""
    def _weg():
        import time
        time.sleep(1.0)
        os._exit(3)
    threading.Thread(target=_weg, daemon=True).start()
    return {"neustart": True}


def testmail(an: str) -> dict:
    from ..mailer import send_email
    ok = send_email(an, "Pumpfoil-Knoten: Testmail", "Diese Mail kommt aus Admin › Federation › Einrichtung. "
                    "Wenn sie ankommt (und nicht im Spam liegt), ist der Mailversand dieses Knotens eingerichtet.")
    return {"ok": bool(ok), "an": an}


def _datenschutz(db) -> dict:
    """Gibt es eine Datenschutz-Seite, und nennt sie die Abschnitte, die zu den Einstellungen dieses Knotens gehoeren?"""
    from .auftritt import InstSeite
    from . import weiterleitung
    seiten = db.query(InstSeite).filter_by(art="datenschutz").all()
    text = "\n".join((x.md or "") for x in seiten).lower()
    noetig = [("Federation (Grundaustausch)", "federation"), ("Weitergabe an andere Knoten", "knoten")]
    if weiterleitung.verteiler_an(db):
        noetig.append(("Weiterleitung von Aufnahmen an die Heimat (Verteiler)", "weiterleit"))
    if weiterleitung.annehmen_an(db):
        noetig.append(("Annahme weitergeleiteter Aufnahmen", "weiterleit"))
    fehlt = [n for n, wort in noetig if wort not in text]
    return {"bereich": "Datenschutz", "status": "fehlt" if not seiten else ("teil" if fehlt else "ok"),
            "fehlt": [] if not seiten else fehlt, "optional": [], "felder": [], "redirect": None,
            "hinweis": "Pflicht: eigene Datenschutzerklaerung des Betreibers (Admin › Federation › Auftritt › Seiten, Art "
                       "„datenschutz“). Abschnitte je nach Einstellung — Vorlage zum Herunterladen unten. Text rechtlich "
                       "pruefen lassen."}


DIENSTE = ("foil-server", "foil-node", "foil-fed-abgleich.timer", "foil-heatmap.timer", "foil-records.timer",
           "foil-live-analyse.timer", "foil-events-einfrieren.timer", "foil-haenger.timer", "foil-speicher.timer",
           "foil-health.timer", "foil-db-backup.timer", "foil-account-sync.timer", "foil-social-poll.timer")


def _gesetzt(name: str) -> bool:
    return bool((os.environ.get(name) or "").strip())


def _dienst(name: str) -> str | None:
    if not shutil.which("systemctl"):
        return None
    try:
        r = subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def stand(db=None) -> dict:
    s = get_settings()
    bereiche = []
    d = datei_lesen()
    basis = (getattr(s, "base_url", None) or "").rstrip("/")
    for name, noetig, optional, hinweis in BEREICHE:
        fehlt = [v for v in noetig if not _gesetzt(v)]
        felder = []
        for v in (*noetig, *optional):
            wert = d.get(v, os.environ.get(v) or "")
            felder.append({"name": v, "noetig": v in noetig, "gesetzt": bool(wert.strip()), "geheim": geheim(v),
                           "editierbar": v not in NICHT_EDITIERBAR,
                           "wert": None if geheim(v) else wert,
                           "wartet": (v in d and d[v] != os.environ.get(v)) or (v not in d and False)})
        bereiche.append({"bereich": name, "status": "ok" if not fehlt else ("teil" if len(fehlt) < len(noetig) else "fehlt"),
                         "fehlt": fehlt, "optional": [v for v in optional if not _gesetzt(v)], "hinweis": hinweis,
                         "felder": felder, "redirect": (basis + REDIRECTS[name]) if name in REDIRECTS and basis else None})
    if db is not None:
        bereiche.append(_datenschutz(db))
    dienste = [{"name": d, "status": _dienst(d)} for d in DIENSTE]
    return {"bereiche": bereiche, "dienste": [d for d in dienste if d["status"] not in (None, "unknown")] or dienste,
            "base_url": getattr(s, "base_url", None), "datei": str(datei()),
            "neustart_noetig": any(f["wartet"] for b in bereiche for f in b.get("felder", []))}
