#!/usr/bin/env python3
"""Was ist auf der HUAWEI-Strecke Uhr -> Handy -> Server bei einem Konto passiert? NUR LESEND.

    cd server && .venv/bin/python ../scripts/huawei-protokoll.py <user-id> [--tage 14] [--ab "2026-12-22 04:00"]

Oben die Kurzantwort (hat die Wear Engine je etwas empfangen, wann zuletzt, Modell, App-Version, woran haengt es), darunter
alles in zeitlicher Folge: UHR (Protokoll der Uhren-App, kommt im Hallo mit), HANDY (Protokoll der Android-App), VORAB
(Handy ohne Anmeldung, nur Store-Testkonten, Absender unbewiesen), SERVER (Anmeldeversuche der Testkonten, Kontakte der
Geraete, angekommene Aufnahmen). Uhr und Handy tragen ihre eigene Uhrzeit; geht sie falsch, verschiebt sich die Folge.
Wer sendet und wie lange es liegt: app/protokoll.py. Zeiten in Berliner Zeit.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ORT = ZoneInfo("Europe/Berlin")
MARKE = {"uhr": "UHR   ", "handy": "HANDY ", "vorab": "VORAB ", "server": "SERVER"}


def sammeln(db, uid: int, tage: int, ab: datetime | None = None) -> list[tuple[datetime, str, str, str]]:
    """[(Zeit, Quelle, App-Version, Text)], aelteste zuerst."""
    from app import models as m
    ab = ab or datetime.now(timezone.utc) - timedelta(days=tage)
    P, K, D, S = m.AppProtokoll, m.DeviceContact, m.DeviceToken, m.Session
    z = [(p.at, p.quelle, p.app_version or "", p.text)
         for p in db.query(P).filter(P.user_id == uid, P.at >= ab).order_by(P.id)]
    z += [(k.at, "server", k.app_version or "", f"Kontakt {k.kind} von {d.label or '?'} ({d.platform or '?'})")
          for k, d in db.query(K, D).join(D, D.id == K.device_id).filter(K.user_id == uid, K.at >= ab).order_by(K.id)]
    z += [(s.started_at, "server", "", f"Aufnahme #{s.id} beginnt ({s.status}), {d.label if d else 'ohne Geraet'}")
          for s, d in db.query(S, D).outerjoin(D, D.id == S.device_id).filter(S.user_id == uid, S.started_at >= ab)]
    return sorted(z, key=lambda x: x[0])


def _letzte(z, *anfang):
    return next((e for e in reversed(z) if e[1] != "server" and e[3].startswith(anfang)), None)


def _ts(t: datetime) -> str:
    return t.astimezone(ORT).strftime("%d.%m. %H:%M:%S")


def _woran(z) -> str:
    """Erste Stufe, deren LETZTER Stand nicht gut ist."""
    if not any(e[1] in ("handy", "uhr", "vorab") for e in z):
        an = [e for e in z if e[1] == "server" and e[3].startswith("Anmeldung")]
        return ("die Handy-App hat nichts geschickt (App-Fassung ohne Protokoll, nie geoeffnet, oder keine Verbindung zu uns)"
                + (f"; letzter Anmeldeversuch {_ts(an[-1][0])}: {an[-1][3]}" if an else ""))
    stufen = (("Login:", ("ok",), "Anmeldung in der Handy-App"),
              ("Health:", ("installiert",), "Huawei Health auf dem Handy"),
              ("Berechtigung:", ("erteilt",), "Berechtigung in Huawei Health (Dialog)"),
              ("Dienst:", ("verbunden",), "Wear-Engine-Dienst auf dem Handy"),
              ("Geraete:", (), "Uhr mit Huawei Health gekoppelt und verbunden"),
              ("Uhren-App:", ("installiert",), "Pumpfoil-App auf der Uhr"))
    for anfang, gut, name in stufen:
        e = _letzte(z, anfang)
        if e is None:
            if anfang in ("Login:", "Dienst:"):   # schon angemeldet bzw. Dienst meldet sich nicht von selbst
                continue
            return f"{name}: dazu steht nichts im Protokoll (so weit kam es nicht)"
        rest = e[3][len(anfang):].strip()
        schlecht = "(verbunden" not in rest if anfang == "Geraete:" else not rest.startswith(gut)
        if schlecht:
            return f"{name} — „{e[3]}“ ({_ts(e[0])})"
    if _letzte(z, "Empfang:", "Uhr meldet sich:") is None:
        p = _letzte(z, "Ping:")
        return "die Uhren-App hat sich nie gemeldet, obwohl davor alles gut aussieht" + (f" — „{p[3]}“" if p else "")
    for anfang, name in (("Konfig an Uhr:", "Rueckweg Handy -> Uhr"), ("Upload:", "Upload Handy -> Server")):
        e = _letzte(z, anfang)
        if e is not None and "Fehler" in e[3]:
            return f"{name} — „{e[3]}“ ({_ts(e[0])})"
    return "nichts erkennbar"


def kurz(z) -> list[str]:
    empf = [e for e in z if e[1] != "server" and e[3].startswith(("Empfang:", "Uhr meldet sich:"))]
    hallo = _letzte(z, "Uhr meldet sich:")
    app = next((e[2] for e in reversed(z) if e[1] in ("handy", "vorab") and e[2]), "")
    aus = []
    if empf:
        aus.append(f"Hat die Wear Engine je etwas empfangen?  JA, zuerst {_ts(empf[0][0])}, zuletzt {_ts(empf[-1][0])}")
    else:
        aus.append("Hat die Wear Engine je etwas empfangen?  NEIN (im Zeitraum nichts protokolliert)")
    aus.append(f"Uhr:         {hallo[3][len('Uhr meldet sich:'):].strip() if hallo else 'hat sich nie vorgestellt'}")
    aus.append(f"Handy-App:   {app or 'unbekannt'}")
    aus.append(f"Woran haengt es?  {_woran(z)}")
    return aus


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("user_id", type=int)
    ap.add_argument("--tage", type=int, default=14)
    ap.add_argument("--ab", help='Beginn in Berliner Zeit, z. B. "2026-12-22 04:00"')
    a = ap.parse_args()
    if not os.path.exists(".env"):
        sys.exit("Bitte aus server/ starten (server/.env wird gelesen).")
    for zeile in pathlib.Path(".env").read_text().splitlines():
        if zeile.startswith("DATABASE_URL="):
            os.environ["DATABASE_URL"] = zeile.split("=", 1)[1].strip().strip('"').strip("'")
    sys.path.insert(0, ".")
    from sqlalchemy import text
    from app.db import SessionLocal
    ab = datetime.fromisoformat(a.ab).replace(tzinfo=ORT) if a.ab else None
    db = SessionLocal()
    try:
        db.execute(text("set transaction read only"))
        z = sammeln(db, a.user_id, a.tage, ab)
    finally:
        db.rollback()
        db.close()
    print(f"Konto {a.user_id}, {'ab ' + a.ab if a.ab else f'letzte {a.tage} Tage'}, {len(z)} Eintraege\n")
    print("\n".join(kurz(z)), "\n")
    tag = None
    for t, q, v, x in z:
        lokal = t.astimezone(ORT)
        if lokal.date() != tag:
            tag = lokal.date()
            print(f"--- {lokal:%a %d.%m.%Y}")
        print(f"{lokal:%H:%M:%S}  {MARKE.get(q, q):6}  {x}{f'   ({v})' if v and q == 'server' else ''}")


if __name__ == "__main__":
    main()
