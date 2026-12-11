"""Holt die Aenderungen der Partner (Abruf-Feed) und spielt sie ein.

Abruf statt Push: eine ausgefallene Instanz verpasst nichts, sie holt beim naechsten Mal nach. Der Anstoss
(`/fed/v1/anstoss`) beschleunigt nur. Jeder Partner hat einen eigenen Cursor (fed_partner.cursor).

Kollisionsregel (docs/FEDERATION.md): gleiche session_uuid mit anderer Herkunft = Fehler, nie zusammenfuehren.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from . import konfig, signatur
from .modelle import FedPartner, gegen_setzen

log = logging.getLogger(__name__)
_sperre = threading.Lock()


def einspielen(db: Session, p: FedPartner, eintraege: list[dict]) -> None:
    """Eintraege in Feed-Reihenfolge (seq) einspielen; jede Art geht an das Modul ihrer Stufe."""
    from . import blockade, stufe1, stufe2
    from .relay2 import zuruecklegen
    zustaendig = {**{a: stufe1 for a in stufe1.ARTEN}, **{a: stufe2 for a in stufe2.ARTEN},
                  **{a: blockade for a in blockade.ARTEN}}      # AUFTRAG-5 E3
    loesch: dict[str, int] = {}
    for e in eintraege:
        if not isinstance(e, dict):
            continue
        art, k, d = e.get("art"), str(e.get("schluessel") or ""), e.get("daten")
        modul = zustaendig.get(art)
        if k and modul is None:
            # unbekannte Art (neuere Partner-Fassung): nicht abbrechen, aber zuruecklegen — nach unserem Update holt
            # direkt_nachholen sie nach (05.12.2026; vorher verloren, der Cursor lief weiter)
            zuruecklegen(db, "direkt", p.instanz, e)
            continue
        if not k:
            continue
        modul.einspielen(db, p, art, k, d)
        db.flush()
        if str(art).startswith("loeschung_"):
            loesch[art] = loesch.get(art, 0) + 1
    eingang_merken(db, p.instanz, loesch, "direkt")


def eingang_merken(db: Session, instanz: str, loesch: dict[str, int], weg: str) -> None:
    """Empfangene Loeschmarken je Art zusammengefasst festhalten (fed_loesch_eingang, 11.12.2026) — ohne Schluessel.
    Aufrufer committet."""
    from .modelle import FedLoeschEingang
    for art, n in loesch.items():
        db.add(FedLoeschEingang(instanz=instanz, art=art[:32], anzahl=n, weg=weg))


def direkt_nachholen(db: Session, p: FedPartner) -> None:
    """Zurueckgelegte Feed-Eintraege von p, deren Art diese Fassung jetzt kennt, einspielen (vor dem neuen Abholen)."""
    from . import blockade, stufe1, stufe2
    from .relay2 import zurueck_holen
    bekannt = (*stufe1.ARTEN, *stufe2.ARTEN, *blockade.ARTEN)
    while es := zurueck_holen(db, "direkt", p.instanz, bekannt):
        einspielen(db, p, es)
        db.commit()


EVENTS_ALLE_S = 120


def _gegen_holen(db: Session, p) -> None:
    """Welche Stufe nimmt der Partner von UNS an? (sein stufe_max fuer uns, signiert aus /fed/v1/netz; alle 10 min).
    Ohne das schickt eine Seite Stufe 3/4, die die andere ablehnt, und der Nutzer glaubt an ein Backup (Lauf 4)."""
    jetzt = datetime.now(timezone.utc)
    if p.stufe_gegen_at is not None and (jetzt - p.stufe_gegen_at).total_seconds() < 600:
        return
    try:
        r = signatur.anfrage(p, "GET", "/fed/v1/netz", timeout=5)
        if r.status_code != 200:
            return
        # Nur aus einer gueltig signierten Antwort (seit 06.12.2026: alle Knoten signieren; die Ausnahme fuer unsignierte
        # Antworten aelterer Fassungen ist entfallen). Review A11 d: Rolle 5 (Hot Swap = ganze Datenbank) ohnehin nur so.
        if not signatur.antwort_pruefen(p, r):
            log.info("Federation: /fed/v1/netz von %s nicht gueltig signiert — Gegenstufe unveraendert", p.instanz)
            return
        ich = konfig.instanz()
        j = r.json()
        # Netzbild: seine Partner + die ihm bekannten Kanten fuer /fed/v1/netz merken (nur aus signierter Antwort).
        p.netz_json = json.dumps({"partner": j.get("partner") or [], "kanten": j.get("kanten") or []})[:200_000]
        from . import stichtag
        for e in j.get("partner") or []:
            if str(e.get("instanz") or "").lower() == ich:
                gegen_setzen(db, p, int(e.get("stufe") or 1))
                if "interaktionen" in e:                 # sein Schalter „Interaktionen" fuer uns (03.12.2026)
                    p.interaktionen_gegen = bool(e.get("interaktionen"))
                # Stichtag: sein Tag fuer uns
                if "ab" in e and stichtag.als_tag(e.get("ab")) != stichtag.als_tag(p.ab_gegen):
                    p.ab_gegen = stichtag.als_tag(e.get("ab"))
                    stichtag.pruefen(db, p)
                # Stufe 5 Hot Swap: seine Rolle fuer uns
                from . import hotswap
                r5 = hotswap.rolle(e.get("rolle5"))
                if r5 != hotswap.rolle(p.rolle5_gegen):
                    log.info("Federation Hot Swap: %s fuehrt uns jetzt als %s", p.instanz, r5 or "-")
                    p.rolle5_gegen = r5
                return
        gegen_setzen(db, p, 1)                           # er fuehrt uns nicht (mehr) als aktiven Partner
        p.rolle5_gegen = None                            # dann auch keine Hot-Swap-Rolle mehr (A11 d)
    except Exception:  # noqa: BLE001 — Partner nicht erreichbar/Antwort kaputt: unbekannt lassen
        pass


def _events_holen(db: Session, p: FedPartner) -> None:
    """Globale Events des Partners (hoechstens alle 2 Minuten — der Gastgeber rechnet dafuer Bestenlisten)."""
    from .modelle import FedFremdEvent
    from sqlalchemy import func as _f
    zuletzt = db.query(_f.max(FedFremdEvent.at)).filter(FedFremdEvent.partner_id == p.id).scalar()
    jetzt = datetime.now(timezone.utc)
    if zuletzt and (jetzt - zuletzt).total_seconds() < EVENTS_ALLE_S:
        return
    # Datensparsam (Jan 12.11.2026: „wenn mehrere nodes die gleichen daten an einen node senden … nicht doppelt"):
    # Gastgeber, die wir direkt holen, lassen wir uns nicht weiterreichen; von einem Zwillings-Vertreter nur seine
    # eigenen (das Weitergereichte kommt schon ueber das Original).
    from urllib.parse import quote
    direkt = sorted(i for (i,) in db.query(FedPartner.instanz).filter(FedPartner.aktiv.is_(True), FedPartner.vertritt_id.is_(None),
                                                                     FedPartner.nur_relay.isnot(True)))
    pfad = "/fed/v1/events?ohne=" + quote(",".join(direkt + [konfig.instanz()]), safe=",") + ("&nur_eigene=1" if p.vertritt_id else "")
    try:
        r = signatur.anfrage(p, "GET", pfad, timeout=60)
        if r.status_code != 200:
            return
        evs = r.json().get("events") or []
    except Exception:  # noqa: BLE001
        return
    from . import events as fev
    db.query(FedFremdEvent).filter_by(partner_id=p.id).delete()
    from .details_netz import partner_s2
    s2 = partner_s2(p)
    for e in evs:
        # Federationsweite Events: Mitmachen nur ueber Stufe-2-Verbindungen (event_daten.py, 20.11.2026). Seit 27.11.2026
        # (Jan: „ja bitte") zeigen Stufe-1-Knoten sie trotzdem an — Kachel, Seite, Bestenliste —, nur ohne das
        # Teilnahme-Paket (unten), Mitmachen geht dann nicht (fedweit.stand: nur_ansehen).
        g = str(e.get("gastgeber") or p.instanz)[:120].lower()
        if not e.get("paket"):
            # 01.12.2026 (Review B1): knoten-lokale Events (ohne signiertes Paket) gehen nicht ins Netz — kein Knoten
            # schickt sie; kommt doch eines, wird es nicht angenommen (Regel, kein Uebergang).
            continue
        if g != p.instanz:
            # Weitergereicht: nur mit gueltiger Signatur des Gastgebers (gegen SEINEN Schluessel, s. events.pruefen)
            gep = fev.pruefen(db, g, e)
            if gep is None:
                log.info("Federation: weitergereichtes Event %s/%s ueber %s ohne gueltige Gastgeber-Signatur verworfen",
                         g, e.get("id"), p.instanz)
                continue
            e = {**gep, "gastgeber": g, "via": e.get("via") or []}
        elif e.get("signatur") and fev.pruefen(db, g, e) is None:
            log.warning("Federation: Event %s von %s mit falscher Signatur verworfen", e.get("id"), p.instanz)
            continue
        # Zeilen fuer Fahrer ANDERER Knoten als des Gastgebers: nur mit gueltigen Belegen ihrer Heimat (stufe1.beleg)
        from .bestenlisten import zeile_pruefen
        ich = konfig.instanz()
        for tf in e.get("tafeln") or []:
            vorher = len(tf.get("zeilen") or [])
            tf["zeilen"] = [z for z in tf.get("zeilen") or []
                            if str(z.get("heimat") or g) == g or zeile_pruefen(db, str(tf.get("kennzahl") or ""), z)]
            if len(tf["zeilen"]) < vorher:
                log.info("Federation: Event %s/%s: %d Zeilen ohne gueltigen Heimat-Beleg verworfen", g, e.get("id"),
                         vorher - len(tf["zeilen"]))
        if e.get("paket") and s2:
            from .fedweit import paket_einspielen
            paket_einspielen(db, g, e["paket"])       # gegen den Schluessel des GASTGEBERS, nur hoehere Fassung
        db.add(FedFremdEvent(partner_id=p.id, event_id=int(e.get("id") or 0), daten_json=json.dumps(e), at=jetzt,
                             gastgeber=g, via_json=json.dumps(e.get("via") or [])))
    db.commit()
    # Team-Events der Teams dort, in denen unsere Nutzer (als Gast) Mitglied sind.
    try:
        r = signatur.anfrage(p, "GET", "/fed/v1/team-events", timeout=60)
        if r.status_code == 200:
            from . import events as fev
            fev.team_events_einspielen(db, p, r.json().get("events") or [], jetzt)
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


def _protokoll_holen(p: FedPartner) -> dict | None:
    """Protokollversion des Partners aus /fed/v1/info (oeffentlich) — hoechstens alle 10 Minuten je Prozess.
    Gibt die Info zurueck, wenn sie diesmal geholt wurde (sonst None)."""
    import time as _t
    zuletzt = _PROTOKOLL_ZULETZT.get(p.id, 0)
    if p.protokoll is not None and _t.time() - zuletzt < 600:
        return None
    _PROTOKOLL_ZULETZT[p.id] = _t.time()
    try:
        import httpx
        r = httpx.get((p.abruf_url or p.basis_url).rstrip("/") + "/fed/v1/info", timeout=5)
        if r.status_code == 200:
            # R2-F25: /fed/v1/info ist unsigniert — die Version steigt nur, sie faellt nie (kein Downgrade per
            # gefaelschter Antwort, z. B. auf ein Protokoll ohne Empfaenger-Bindung oder Antwort-Signatur)
            j = r.json()
            neu = int(j.get("protokoll") or 1)
            if neu > (p.protokoll or 0):
                p.protokoll = neu
            # Gemeinsame Auswertung (netzprofil, 27.11.2026): Fingerabdruck merken, Admin/konform vergleichen ihn.
            fp = (j.get("auswertung") or {}).get("fingerabdruck") if isinstance(j.get("auswertung"), dict) else None
            p.auswertung = str(fp)[:32] if fp else None
            return j
    except Exception:  # noqa: BLE001
        pass
    return None


_PROTOKOLL_ZULETZT: dict[int, float] = {}


def partner_abgleichen(db: Session, p: FedPartner, max_seiten: int = 50) -> int:
    """Holt alles Neue von einem Partner. Gibt die Zahl der eingespielten Eintraege zurueck.

    Prozessuebergreifend nur EIN Abgleich je Partner (22.11.2026): der Timer-Prozess (fed.py abgleich) und der Web-
    Dienst (POST /fed/v1/anstoss -> Hintergrund) holten sonst gleichzeitig dieselbe Seite und legten dieselbe neue
    Session zweimal an (UniqueViolation ix_fed_fremd_session_session_uuid, node2/node3 beim Protokoll-6-Vollabgleich).
    `_sperre` (threading) galt nur innerhalb eines Prozesses. Laeuft schon einer, wird dieser Aufruf uebersprungen."""
    sperre = _partner_sperre(p.id)
    if sperre is None:
        return 0
    try:
        return _partner_abgleichen(db, p, max_seiten)
    finally:
        _sperre_frei(sperre, p.id)


def _sperr_schluessel(pid: int) -> int:
    return 0x46454441 * 1_000_000 + int(pid)        # "FEDA" + Partner-ID, passt in bigint


def _partner_sperre(pid: int):
    """Postgres-Advisory-Lock auf einer EIGENEN Verbindung (die ORM-Sitzung wechselt die Verbindung nach jedem Commit)."""
    from sqlalchemy import text
    from ..db import engine
    conn = engine.connect()
    try:
        if conn.execute(text("select pg_try_advisory_lock(:k)"), {"k": _sperr_schluessel(pid)}).scalar():
            conn.commit()
            return conn
    except Exception:  # noqa: BLE001
        pass
    conn.close()
    return None


def _sperre_frei(conn, pid: int) -> None:
    from sqlalchemy import text
    try:
        conn.execute(text("select pg_advisory_unlock(:k)"), {"k": _sperr_schluessel(pid)})
        conn.commit()
    finally:
        conn.close()


def _partner_abgleichen(db: Session, p: FedPartner, max_seiten: int = 50) -> int:
    from . import serverliste
    if serverliste.gesperrt(p.instanz, p.schluessel):
        return 0                                  # Baustein 7: gesperrte Instanz — kein Austausch mehr
    n = 0
    jetzt = datetime.now(timezone.utc)
    if p.absage and p.absage_at and (jetzt - p.absage_at).total_seconds() < 1800:
        return 0                                  # absichtlich abgelehnt: nur alle 30 min nachfragen, ob es noch gilt
    info = _protokoll_holen(p)
    if info is not None:                          # Plattform-Kennung (plattform.py): neuer Stand -> signiert holen
        try:
            from . import plattform
            plattform.holen(db, p, info.get("plattform"))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.info("Federation: Plattform von %s: %s", p.instanz, exc)
        try:                                      # Betreiber-Manifest (manifest.py, Review C1): neuer Stand -> holen + pruefen
            from . import manifest
            manifest.holen(db, p, info.get("manifest"))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.info("Federation: Manifest von %s: %s", p.instanz, exc)
    try:                                          # R2-F26: Bestandslisten (stuendlich), Fehler stoeren den Abgleich nicht
        from . import bestand
        bestand.holen(db, p)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log.info("Federation: Bestandslisten von %s: %s", p.instanz, exc)
    try:
        direkt_nachholen(db, p)                   # nach einem Update: Arten, die die alte Fassung zuruecklegte
        for _ in range(max_seiten):
            ab = f"&ab={p.ausliefern_ab.isoformat()}" if p.ausliefern_ab else ""   # Stichtag (stichtag.py)
            r = signatur.anfrage(p, "GET", f"/fed/v1/changes?since={p.cursor}&limit=500{ab}")
            grund = signatur.absage_pruefen(p, r)
            if grund and r.status_code == 200:
                # AUFTRAG-5 E3: er hat uns blockiert/entfernt, gibt uns aber noch seine Loeschmarken — einspielen, merken
                p.absage, p.absage_at = grund, jetzt
                p.letzter_fehler = f"Absichtlich (signiert): {p.instanz} {signatur.ABSAGE_TEXT.get(grund, grund)} — nur Loeschungen"
                grund = None
            if grund:
                p.absage, p.absage_at = grund, jetzt
                p.letzter_fehler = f"Absichtlich (signiert): {p.instanz} {signatur.ABSAGE_TEXT.get(grund, grund)}"
                p.letzter_abgleich_at = jetzt
                db.commit()
                log.info("Federation: %s", p.letzter_fehler)
                return 0
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            if not signatur.antwort_pruefen(p, r):
                raise RuntimeError("Antwort nicht (gueltig) signiert — verworfen")
            j = r.json()
            if (j.get("instanz") or "").lower() != p.instanz:
                raise RuntimeError(f"Antwort von {j.get('instanz')!r} statt {p.instanz!r}")
            einspielen(db, p, j.get("eintraege") or [])
            n += len(j.get("eintraege") or [])
            from . import durchsatz
            durchsatz.zaehlen(p.instanz, "rein", eintraege=len(j.get("eintraege") or []))
            p.cursor = int(j.get("bis") or p.cursor)
            if getattr(p, "_neu_ab_null", False):      # AUFTRAG-5 E3: `neu_holen` — sein Log von vorn lesen
                p.cursor, p._neu_ab_null = 0, False
            if not j.get("mehr") and j.get("stand_bis"):
                # Log bis zum Ende gelesen: alles, was der Partner bis stand_bis hatte, ist jetzt hier (21.11.2026)
                try:
                    sb = datetime.fromisoformat(str(j["stand_bis"]).replace("Z", "+00:00"))
                    p.stand_bis = sb if sb.tzinfo else sb.replace(tzinfo=timezone.utc)
                except ValueError:
                    pass
            db.commit()
            if not j.get("mehr"):
                break
        if not (p.absage and p.letzter_fehler and "nur Loeschungen" in p.letzter_fehler and p.absage_at == jetzt):
            p.letzter_fehler = None
            p.absage = p.absage_at = None             # wieder angenommen
        try:
            lr = signatur.anfrage(p, "GET", "/fed/v1/live", timeout=5)
            if lr.status_code == 200:
                lj = lr.json()
                p.live_anzahl, p.live_at = int(lj.get("anzahl") or 0), datetime.now(timezone.utc)
                if lj.get("foiler") is not None:
                    p.foiler_anzahl = int(lj["foiler"])
                if isinstance(lj.get("gruen"), list):     # gerade gruene Spots (Lage), s. bestenlisten.gruene_partner_spots
                    p.live_gruen_json = json.dumps([[float(a), float(b)] for a, b in lj["gruen"][:500]])
        except Exception:  # noqa: BLE001 — Zaehler ist ein Extra
            pass
        _gegen_holen(db, p)
        _events_holen(db, p)
        from . import zahlen                # Relay-Stufe 1: Summen aller Knoten (alle 2 min)
        zahlen.holen(db, p)
        from . import relay2                # Relay-Stufe 2: Stufe-1-Eintraege mit Zustimmung, netzweit
        relay2.holen(db, p)
    except Exception as exc:  # noqa: BLE001 — ein kaputter Partner darf die anderen nicht aufhalten
        db.rollback()
        p.letzter_fehler = str(exc)[:500]
        log.warning("Federation: Abgleich mit %s fehlgeschlagen: %s", p.instanz, exc)
    p.letzter_abgleich_at = datetime.now(timezone.utc)
    db.commit()
    return n


def alle_abgleichen(db: Session) -> dict[str, int]:
    if not konfig.aktiv():
        return {}
    with _sperre:
        try:
            from . import event_daten       # Event-Daten eigener Teilnehmer versiegelt ins Relay-Log (alle 2 min)
            event_daten.ausgeben(db)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.warning("Federation: Event-Daten ausgeben: %s", exc)
        erg = {p.instanz: partner_abgleichen(db, p) for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).all()}
        try:
            from . import bestand
            bestand.auslaufen(db)       # R2-F26: Relay-Herkuenfte ohne gueltige Liste seit 7 Tagen
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.warning("Federation: Bestandslisten auslaufen: %s", exc)
        try:
            from . import ausgabe, relay2
            relay2.teams_nachziehen(db)     # Teams im Netz von vor dem 27.11.2026 einmal ins Relay-Log
            relay2.s2_signal(db)            # Stufe-2-Signal (Beitritt zu Teams anderer Knoten nur ueber Stufe 2)
            from . import plattform
            plattform.relay_ausgeben(db)    # eigene Plattform-Kennung federationsweit (nur bei neuem Stand)
            plattform.relay_nachholen(db)   # Bilder von Relay-Herkuenften, die beim Empfang fehlten
            relay2.verdichten(db)           # Aufwand ~ neue Zeilen seit dem letzten Takt
            ausgabe.verdichten(db)          # AUFTRAG-1 S7: eigenes Aenderungs-Log ebenso
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.warning("Federation: Relay-Log verdichten: %s", exc)
        try:
            from . import grenzen
            grenzen.aufraeumen(db)          # Empfaenger haelt nie mehr, als er selbst annimmt (Lauf 5)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.warning("Federation: Grenzen aufraeumen: %s", exc)
        try:
            from . import haushalt
            haushalt.aufraeumen(db)         # AUFTRAG-3: Ausweich-Ablauf, Gast-Vermerke, Anmelde-Nonces
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.warning("Federation: Haushalt: %s", exc)
        return erg


def anstossen(db: Session) -> None:
    """Partnern sagen: bei mir gibt es Neues. Fehler sind egal — der naechste Abruf holt es sowieso."""
    if not konfig.anstoss_an():
        return
    for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).all():
        try:
            signatur.anfrage(p, "POST", "/fed/v1/anstoss", b"{}", timeout=5)
        except Exception as exc:  # noqa: BLE001
            log.info("Federation: Anstoss an %s ging nicht durch: %s", p.instanz, exc)
