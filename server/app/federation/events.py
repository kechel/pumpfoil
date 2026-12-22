"""Events ueber die Federation.

Jan, 11.11.2026: „die nodes brauchen beide ein eigenes globales team zum erstellen von globalen events, die dann auch
automatisch federation-weit angezeigt werden, aber jeder node sollte events von anderen nodes dann wieder 'ausblenden'
koennen. bei team-internen events sollte das nicht moeglich sein, alle team-mitglieder egal auf welchem node sollten die
team-events immer sehen."

Zwei Wege, beide vom Gastgeber gerechnet (er hat alle Sessions bzw. die Heimat-Sessions der Gaeste):
  * GLOBALE Events (offizielles Team, TEAM_GLOBAL) -> /fed/v1/events an alle Partner — seit 01.12.2026 (Review B1) NUR
    federationsweite (mit signiertem Paket); knoten-lokale bleiben ganz auf dem Knoten. Dort erscheinen sie in den
    normalen Event-Listen (Community, Hinweise); der Admin dort kann einzelne ausblenden (inst_einstellung „fed_events_aus").
  * TEAM-Events -> /fed/v1/team-events nur an die Heimat von Gast-Mitgliedern, nur Events der Teams, in denen diese
    Gaeste Mitglied sind, samt der Liste, WER von ihnen sie sehen darf. Nicht ausblendbar.
Die Heimat zeigt beide als normale Kacheln (Form wie api/teams._event_kurz) mit Link auf /federation/event/<instanz>/<id>.
"""
from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy.orm import Session

from .. import models
from . import konfig
from .modelle import FedFremdEvent, FedFremdNutzer, FedFremdTeamEvent, FedPartner

AUS_SCHLUESSEL = "fed_events_aus"
TEAM_EVENTS_TAGE = 7          # wie „Events deiner Teams": laufende, kommende und die der letzten 7 Tage


# ------------------------------------------------------------------ Gastgeber: was rausgeht
def _fuer_partner(db: Session, d: dict, nur_eingewilligte: bool = True) -> dict:
    """Bestenlisten ohne lokale IDs; eigene Fahrer bekommen Heimat + Link auf ihre Session hier.

    01.12.2026 (Review B1/B12, Jan: „nur Eingewilligte nehmen teil"): Zeilen EIGENER Fahrer gehen nur mit Einwilligung
    (Stufe >= 1 = „Ja … weltweite Ranglisten", nie unter 16) hinaus und mit ihrer wirksamen Netz-Privatsphaere (Knoten UND
    Fahrer): Ort aus -> kein Spot, keine Zeitzone; Startzeit aus -> nur die volle Stunde. `nur_eingewilligte=False` nur
    fuer das endgueltige Ergebnis eines federationsweiten Events (die Bedingungen sagen „bleibt dauerhaft stehen"; wer
    darin steht, hat beim Mitmachen eingewilligt) — die Netz-Privatsphaere gilt auch dort."""
    from .jugend import hat_ja, ist_jung
    from .netzprivat import knoten, wirksam
    ich = konfig.instanz()
    kn_ = knoten(db)
    nf_je: dict[int, dict | None] = {}          # None = Zeile faellt weg (ohne Ja / unter 16 / Konto weg)
    weg = False
    for tf in d.get("tafeln", []):
        behalten = []
        vorher = len(tf.get("zeilen", []))
        for z in tf.get("zeilen", []):
            # Kopie (06.12.2026): Team-Event-Zeilen kommen aus dem 2-Minuten-Cache von teams.tafel_berechnen — Rang-Neuzaehlung
            # und das Entfernen von user_id/session_id duerfen die lokale Event-Seite nicht veraendern
            z = dict(z)
            z.setdefault("heimat", ich)
            uid = z.get("user_id")
            if z.get("heimat") == ich and uid:
                if uid not in nf_je:
                    u = db.get(models.User, uid)
                    ok = not nur_eingewilligte or (u is not None and hat_ja(u) and not ist_jung(u))
                    nf_je[uid] = wirksam(u, kn_) if ok else None
                if nf_je[uid] is None:
                    continue
                _netzprivat_zeile(z, nf_je[uid])
            behalten.append(z)
        # Security-Review 06.12.2026 (Jan 05.12.2026: „keine Kennung, keine ID, kein Merkmal, keine Statistik … ohne
        # Zustimmung"): fehlen Zeilen eigener Fahrer ohne Ja, werden die Raenge neu durchgezaehlt — sonst verriete die
        # Luecke (JA auf Rang 2 ohne Rang 1), dass vor ihm ein Nicht-Zustimmer liegt. Nur bei Team-Events moeglich:
        # federationsweite rechnen schon nur mit Eingewilligten (fedweit.teilnehmer_fuer).
        if len(behalten) != vorher:
            n = 0
            for z in behalten:
                if isinstance(z.get("rang"), int):
                    n += 1
                    z["rang"] = n
        tf["zeilen"] = behalten
        weg = weg or len(behalten) != vorher
    # Security-Review 06.12.2026: Klassen-Angebot {klasse: anzahl} (KLASSE_MIN = 1) kam aus ALLEN Zeilen und verriet so
    # die Wertungsklasse eines Nicht-Zustimmers (Merkmal) — neu aus den Zeilen, die hinausgehen.
    if weg and d.get("klassen"):
        from .. import teams as T
        d["klassen"] = T.klassen_angebot(db, d.get("tafeln", []))
        if d.get("klasse") not in d["klassen"]:
            d["klasse"] = None
    for tf in d.get("tafeln", []):
        for z in tf["zeilen"]:
            if z.get("heimat") == konfig.instanz() and z.get("session_id"):
                s = db.get(models.Session, z["session_id"])
                if s is not None:
                    from . import kennung                        # Protokoll 6: Netz-Kennung (R2-F3)
                    z["session_uuid"] = kennung.netz(s.id)       # der Partner verlinkt lokal (/federation/session/…)
            z.pop("user_id", None)
            z.pop("session_id", None)
    return d


def _netzprivat_zeile(z: dict, nf: dict) -> None:
    """Bestenlisten-Zeile eines eigenen Fahrers nach seiner wirksamen Netz-Privatsphaere (wie stufe1.aktueller_stand)."""
    if not nf.get("ort", True):
        z["spot"], z["tz"] = None, None
    if not nf.get("uhrzeit", True) and z.get("started_at"):
        from datetime import datetime
        try:
            t = datetime.fromisoformat(str(z["started_at"]).replace("Z", "+00:00"))
            z["started_at"] = t.replace(minute=0, second=0, microsecond=0).isoformat()
        except ValueError:
            z["started_at"] = None


RELAY_SCHLUESSEL = "fed_relay"
MAX_HOPS = 6


def relay_an(db: Session) -> bool:
    """Reicht diese Instanz globale Events ihrer Partner an ihre anderen Partner weiter? Vorgabe AN (Jan 11.11.2026:
    „ein event von a -> b -> c -> d inkl. bestenlisten relayen … einstellbar je node, erstmal default")."""
    from .auftritt import _lesen
    return bool(_lesen(db, RELAY_SCHLUESSEL, True))


def relay_setzen(db: Session, an: bool, admin_id: int) -> bool:
    from .auftritt import InstEinstellung, _jetzt
    e = db.get(InstEinstellung, RELAY_SCHLUESSEL) or InstEinstellung(schluessel=RELAY_SCHLUESSEL, wert_json="true")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(bool(an)), admin_id, _jetzt()
    db.add(e)
    db.commit()
    return bool(an)


def globale(db: Session, mit_ausgeblendeten: bool = False) -> list[tuple[str, int, dict, FedPartner, list]]:
    """Alle globalen Events der Partner, je (Gastgeber, Event) EINMAL — direkt vor weitergereicht, sonst kuerzester
    Weg. Rueckgabe (gastgeber, event_id, daten, ueber-partner, via)."""
    aus = set() if mit_ausgeblendeten else ausgeblendet(db)
    beste: dict[tuple[str, int], tuple] = {}
    stand: dict[tuple[str, int], tuple] = {}
    for e, p in (db.query(FedFremdEvent, FedPartner).join(FedPartner, FedPartner.id == FedFremdEvent.partner_id)
                 .filter(FedPartner.aktiv.is_(True))):
        g = e.gastgeber or p.instanz
        if g == konfig.instanz() or f"{g}:{e.event_id}" in aus:
            continue
        daten = json.loads(e.daten_json)
        if not daten.get("paket"):
            # 01.12.2026 (Review B1): nur federationsweite Events (mit signiertem Paket) gelten im Netz — eine Kopie
            # ohne Paket wird weder gezeigt noch weitergereicht (Regel, kein Uebergang)
            continue
        via = json.loads(e.via_json or "[]")
        k = (g, e.event_id)
        # Die NEUESTE Kopie gilt (14.11.2026: eine direkte Kopie von einem Partner, der uns nichts mehr liefert, blieb
        # vom 12.11. stehen und schlug die frische weitergereichte — Status „kommt" bei laufendem Event); bei gleichem
        # Abruf-Zeitpunkt (auf 5 min) der kuerzere Weg.
        rang = (int(e.at.timestamp() // 300) if e.at else 0, -len(via))
        if k not in beste or rang > stand[k]:
            beste[k], stand[k] = (g, e.event_id, daten, p, via), rang
    return list(beste.values())


# ------------------------------------------------------------------ Herkunfts-Signatur (Jan 12.11.2026)
# „dass node 3 nicht behaupten kann er wuerde gefaelschte daten von node 4 nur weiterleiten obwohl die nicht von node 4
# stammen": der GASTGEBER signiert jedes Event (Inhalt als kanonisches JSON), Weiterreicher geben `signatur` unveraendert
# mit. Der Empfaenger prueft gegen den Schluessel, den er SELBST beim Gastgeber holt (https://<instanz>/fed/v1/info —
# die Domain ist die Identitaet), nie gegen einen Schluessel, den ihm der Weiterreicher nennt. Fehlt die Signatur oder
# stimmt sie nicht: verworfen. Ist der Gastgeber nicht erreichbar: verworfen (beim naechsten Abruf neuer Versuch).
_OHNE = ("gastgeber", "via", "signatur")


def _kern(ev: dict) -> str:
    from .kanon import text
    return text({k: v for k, v in ev.items() if k not in _OHNE and k != "kanon"})


def signieren(antwort: dict) -> dict:
    """Eigene Events (Gastgeber = wir) signieren — nach nur_fuer, vor relay_dazu."""
    import base64
    from .reihenfolge import jetzt
    for ev in antwort.get("events") or []:
        ev["signiert"] = jetzt()        # R2-F28 (Protokoll 8): Zeit im signierten Inhalt — kein Wiedereinspielen alter Staende
        inhalt = _kern(ev)
        ev["signatur"] = {"inhalt": inhalt, "sig": base64.b64encode(konfig.privat().sign(inhalt.encode())).decode()}
    return antwort


_SCHLUESSEL_CACHE: dict[str, tuple[str, float]] = {}
EVENT_FRISCH_TAGE = 2


def gastgeber_schluessel(db: Session, instanz: str) -> str | None:
    """Oeffentlicher Schluessel des Gastgebers: direkter Partner -> aus fed_partner; sonst SELBST bei ihm abgefragt
    (oeffentliches /fed/v1/info ueber https://<instanz>), 1 h gemerkt."""
    import time
    # Jeder bekannte Eintrag zaehlt: direkter Partner, angekuendigter Zwilling (Schluessel kam signiert vom Partner) oder
    # Relay-Herkunft (Schluessel frueher selbst per https geholt). Nur Unbekannte fragen wir direkt.
    from . import serverliste
    if serverliste.gesperrt(instanz):
        return None                               # Baustein 7: nichts von gesperrten Instanzen gilt
    gepinnt = serverliste.schluessel_von(instanz)
    if gepinnt:
        return gepinnt                            # gelistet: NUR der Schluessel aus der signierten Liste
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    # R2-F19 (Review 2): ein angekuendigter, noch NICHT bestaetigter Zwilling zaehlt nicht — seinen Schluessel hat nur der
    # ankuendigende Partner behauptet (S1 war sonst hier umgehbar: fremder Instanzname mit Angreifer-Schluessel).
    if p is not None and p.aktiv is False and getattr(p, "zwilling_wartet_seit", None) is None:
        # 01.12.2026 (Review A16): lokal blockiert („Daten von diesem Knoten blockieren") heisst wie die Sperrliste:
        # nichts von dort gilt — auch nicht ueber Dritte (Events/Pakete, Bestenlisten-Zeilen seiner Fahrer, Heatmaps,
        # Netz-Summen, Bestandslisten). Vorher kam sein Schluessel aus fed_partner, und ohne den sogar per https.
        # Loeschmarken pruefen die Wege mit p.schluessel selbst (relay2._tombstone_ok, stufe1) — die bleiben wirksam.
        return None
    if p is not None and p.schluessel and getattr(p, "zwilling_wartet_seit", None) is None:
        return p.schluessel
    alt = _SCHLUESSEL_CACHE.get(instanz)
    if alt and time.time() - alt[1] < (3600 if alt[0] else NEGATIV_S):
        return alt[0]
    # R2-F5/F27 (Review 2): der Name kommt aus Fremddaten (Relay-Herkunft, Gastgeber) — nur echte Hostnamen, nur
    # oeffentliche Ziele (keine internen Dienste per SSRF), kurze Zeitgrenze, und ein Fehlschlag wird 15 min gemerkt
    # (sonst bremst jeder unerreichbare Name jeden Abgleich-Takt um die volle Zeitgrenze).
    k = ""
    if oeffentlicher_host(instanz):
        try:
            import httpx
            j = httpx.get(f"https://{instanz}/fed/v1/info", timeout=5, follow_redirects=False).json()
            if (j.get("instanz") or "").lower() == instanz:
                k = str(j.get("schluessel") or j.get("oeffentlich") or "")[:64]
        except Exception:  # noqa: BLE001
            k = ""
    _SCHLUESSEL_CACHE[instanz] = (k or None, time.time())
    return k or None


NEGATIV_S = 900
_HOST = __import__("re").compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")


def oeffentlicher_host(instanz: str) -> bool:
    """Reiner DNS-Name (kein Port, Pfad, Nutzer, IP-Literal), der nur auf oeffentliche Adressen zeigt."""
    import ipaddress
    import socket
    if not isinstance(instanz, str) or not _HOST.match(instanz):
        return False
    try:
        adr = {a[4][0] for a in socket.getaddrinfo(instanz, 443, proto=socket.IPPROTO_TCP)}
    except (OSError, UnicodeError):
        return False
    try:
        return bool(adr) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in adr)
    except ValueError:
        return False


def pruefen(db: Session, gastgeber: str, ev: dict) -> dict | None:
    """Gepruefter Inhalt (vom Gastgeber signiert) oder None. Bilder bleiben die lokale Kopie des Weiterreichers."""
    import base64
    s = ev.get("signatur") or {}
    k = gastgeber_schluessel(db, gastgeber)
    if not s.get("inhalt") or not s.get("sig") or not k:
        return None
    try:
        konfig.lade_oeffentlich(k).verify(base64.b64decode(s["sig"]), s["inhalt"].encode())
    except Exception:  # noqa: BLE001
        return None
    from .kanon import pruef_marke
    if not pruef_marke(s["inhalt"]):
        return None
    d = json.loads(s["inhalt"])
    d.pop("kanon", None)
    # R2-F28: nur frisch signierte Staende (Gastgeber signiert bei jeder Auslieferung); ein Weiterreicher kann keinen
    # alten Stand (alte Bestenliste, alter Titel) wieder einspielen
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    from .reihenfolge import _zeit
    t = _zeit(d.get("signiert"))
    jetzt_ = _dt.now(_tz.utc)
    if t is None or t < jetzt_ - _td(days=EVENT_FRISCH_TAGE) or t > jetzt_ + _td(minutes=5):
        return None
    for f in ("banner_url", "logo_url", "bild_url"):
        if f in ev:
            d[f] = ev[f]
    if isinstance(ev.get("kurz"), dict) and isinstance(d.get("kurz"), dict):
        for f in ("banner_url", "logo_url", "bild_url"):
            if f in ev["kurz"]:
                d["kurz"][f] = ev["kurz"][f]
    return {**d, "signatur": s}


def relay_dazu(db: Session, antwort: dict, an: FedPartner, ohne: set[str] | None = None, nur_eigene: bool = False) -> dict:
    """Eigene globale Events (gastgeber = wir) + weitergereichte der anderen Partner an `an` — nie zurueck an den
    Gastgeber oder an einen Knoten, ueber den es schon kam, hoechstens MAX_HOPS. Bilder als UNSERE lokale Kopie
    (der Empfaenger kennt den Gastgeber nicht). Daten sind nicht einzeln vom Gastgeber signiert: der Empfaenger vertraut
    seinem Partner (Ausbau: Signatur je Event, wie bei der signierten Serverliste)."""
    out = dict(antwort)
    out["events"] = [{**ev, "gastgeber": konfig.instanz(), "via": []} for ev in antwort.get("events") or []]
    if not relay_an(db) or nur_eigene:
        return out
    for g, eid, d, ueber, via in globale(db):
        if ueber.id == an.id or g == an.instanz or an.instanz in via or len(via) + 1 >= MAX_HOPS:
            continue
        if ohne and g in ohne:          # der Empfaenger holt es direkt beim Gastgeber -> nicht doppelt schicken
            continue
        # bilder_lokal arbeitet rekursiv (auch `kurz`). Bis 14.11.2026 lief es fuer `kurz` ein zweites Mal: die schon lokale
        # Kopie (/media/fed-events/…) wurde dann beim Gastgeber gesucht, nicht gefunden und geloescht — weitergereichte
        # Kacheln hatten kein Bild (node4/node5).
        d = bilder_lokal(db, ueber, json.loads(json.dumps(d)))
        out["events"].append({**d, "gastgeber": g, "via": via + [konfig.instanz()]})
    return out


def nur_s2_fed_weit(antwort: dict, an: FedPartner) -> dict:
    """Bis 27.11.2026: federationsweite Events (mit Paket) nur ueber Stufe-2-Verbindungen (Jan 20.11.2026: „events halt
    nur lvl2 federationweit und auf lvl1 garnicht"). Seitdem: anzeigen auch auf Stufe 1, mitmachen nur ueber Stufe 2."""
    # 27.11.2026 (Jan: „ja bitte" — Stufe-1-Knoten sollen federationsweite Events wenigstens anzeigen): sie gehen jetzt
    # auch an Stufe-1-Partner, unveraendert (das Paket ist mitsigniert). Mitmachen bleibt Stufe 2: der Empfaenger
    # uebernimmt das Paket nur von einem Stufe-2-Partner (abgleich.py), sonst zeigt er „nur ansehen" (fedweit.stand).
    return antwort


def nur_fuer(antwort: dict, instanz: str) -> dict:
    """Bestenlisten fuer EINEN Partner: nur Zeilen dieser Instanz und seine eigenen. Daten laufen nie ueber einen
    Zwischenknoten weiter (Jan 11.11.2026: „wie propagieren die daten von node 1 -> node 2 -> node 3?") — ohne diesen
    Filter saehe node3 die node1-Fahrer in einem Event von node2, obwohl node1 nie mit node3 vereinbart hat. Die
    Rangnummern bleiben wie beim Gastgeber (Luecken moeglich). Arbeitet auf einer Kopie (die Antwort kann gecacht sein)."""
    import copy
    out = copy.deepcopy(antwort)
    from ..db import SessionLocal
    _db = SessionLocal()
    try:
        if relay_an(_db):
            return out        # Relay an (Vorgabe): Bestenlisten globaler Events gehen vollstaendig weiter
    finally:
        _db.close()
    ich = konfig.instanz()
    for ev in out.get("events") or []:
        for tf in ev.get("tafeln", []):
            tf["zeilen"] = [z for z in tf.get("zeilen", []) if z.get("heimat") in (ich, instanz, None)]
            if isinstance(tf.get("teams"), list):    # Team-Wertung: Teams dritter Instanzen ebenso nicht
                tf["teams"] = [x for x in tf["teams"] if x.get("heimat") in (ich, instanz, None)]
    return out


def _kurz(db: Session, e, t, intern: bool) -> dict:
    from .. import teams as T
    from ..api.teams import _event_kurz
    k = _event_kurz(db, e, t, intern, T._jetzt())
    k["link_extern"] = f"{konfig.basis_url()}/teams/{t.slug}/events/{e.id}"
    return k


def events_aus_rechnen(db: Session) -> dict:
    """Globale Events DIESER Instanz samt netzweit gerechneten Bestenlisten (+ Kachel-Form „kurz")."""
    from .. import teams as T
    tid = T.offizielles_team_id(db)
    # Auch angenommene Vorschlaege anderer Teams („promoted by", 16.11.2026) sind globale Events dieses Knotens
    # (27.11.2026: vorher reisten nur die des offiziellen Teams, ein promotetes Event blieb knoten-global)
    E = models.TeamEvent
    team_ids = ([tid] if tid else []) + [i for (i,) in db.query(E.team_id).filter(
        E.global_event.is_(True), E.vorschlag_status == "angenommen", E.geloescht_am.is_(None)).distinct() if i != tid]
    if not team_ids:
        return {"events": []}
    paare = []
    gesehen: set[int] = set()
    for team_id in team_ids:
        tt = db.get(models.Team, team_id)
        if tt is None or tt.geloescht_am is not None:
            continue
        for e in T.events_liste(db, team_id, beendete=5):
            if e.id in gesehen or e.team_id != team_id or not T.ist_global(e):
                continue
            if team_id != tid and not T.ist_promoted(e):
                continue
            gesehen.add(e.id)
            paare.append((e, tt))
    t = db.get(models.Team, tid) if tid else (paare[0][1] if paare else None)
    out = []
    from .fedweit import paket
    for e, et in paare:
        # AUFTRAG-2: federationsweite Events tragen ihr signiertes Paket (Regeln, Einstellungen, Teilnahmebedingungen,
        # Fassung). 01.12.2026 (Review B1, Jan: „knoten-lokale Events gehen gar nicht ins Netz; federationsweite immer"):
        # ein globales Event OHNE Paket (nicht federationsweit) zaehlt nur die eigenen Fahrer — auch ohne deren Ja und
        # unter 16 — und bleibt deshalb ganz auf diesem Knoten. Vorher ging seine volle Bestenliste an jeden Partner und
        # per Relay weiter. Empfaenger verwerfen Events ohne Paket ohnehin (abgleich._events_holen, globale).
        pk = paket(db, e, et)
        if pk is None:
            continue
        # Bestenliste: nur Fahrer mit Einwilligung (fedweit.teilnehmer_fuer filtert schon; hier noch einmal, fail-safe);
        # das endgueltige Ergebnis bleibt, wie es eingefroren wurde (Bedingung „dauerhaft"), mit Netz-Privatsphaere
        d = _fuer_partner(db, T.event_out(db, et, e, gast=False, betrachter=None, mix=True, sprint=True),
                          nur_eingewilligte=e.eingefroren_am is None)
        d["kurz"] = _kurz(db, e, et, False)
        d["paket"] = pk
        d["kurz"]["fed_weit"] = True
        out.append(d)
    db.commit()                   # neue Paket-Fassung festhalten
    return {"events": out, "gastgeber": konfig.instanz(), "team_slug": t.slug if t else None}


def _netz_teilnehmer(db: Session, t, e, gaeste: set[int]) -> list[int]:
    """Teilnehmer eines Team-Events, deren Beitrag ins Netz darf: Gast-Mitglieder (Konten anderer Knoten, eingewilligt bei
    ihrer Heimat) und eigene Fahrer mit Ja (nicht unter 16, kein Testkonto)."""
    from .. import teams as T
    from .jugend import hat_ja, ist_jung
    from .anmeldung import ist_gast
    ids = T.event_teilnehmer(db, t, e)
    if ids == T.ALLE:
        return []
    out = []
    for uid in ids:
        u = db.get(models.User, uid)
        if u is None or u.blocked:
            continue
        if uid in gaeste or ist_gast(db, u):
            out.append(uid)
        elif not u.hidden and hat_ja(u) and not ist_jung(u):
            out.append(uid)
    return out


def team_events_fuer(db: Session, p: FedPartner) -> dict:
    """Team-Events der Teams, in denen Nutzer von `p` (hier Gast-Konten) Mitglied sind. Je Event: wer davon (ihre IDs)."""
    from .. import teams as T
    gaeste = {n.user_id: n.remote_id for n in db.query(FedFremdNutzer)
              .filter(FedFremdNutzer.partner_id == p.id, FedFremdNutzer.user_id.isnot(None))}
    je_team: dict[int, list[str]] = {}
    for uid, remote in gaeste.items():
        for tid in T.mitglieder_team_ids(db, uid):
            je_team.setdefault(tid, []).append(remote)
    if not je_team:
        return {"events": []}
    jetzt = T._jetzt()
    E, Tm = models.TeamEvent, models.Team
    rows = (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
            .filter(E.team_id.in_(list(je_team)), E.geloescht_am.is_(None), Tm.geloescht_am.is_(None),
                    E.global_event.isnot(True), E.ende > jetzt - timedelta(days=TEAM_EVENTS_TAGE)).all())
    out = []
    for e, t in rows:
        # 01.12.2026 (Review B12): Zeilen lokaler Mitglieder nur mit Einwilligung (Stufe >= 1, nie unter 16) und mit ihrer
        # Netz-Privatsphaere (_fuer_partner) — vorher gingen Name, Bild, Wert, Startzeit und Spot ALLER Mitglieder an die
        # Heimat jedes Gast-Mitglieds. Die Summen des Events bleiben (nur Zahlen, keine Namen).
        d = _fuer_partner(db, T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True))
        # Security-Review O1 (Jan 06.12.2026: „dann machen wir das mit deinem Vorschlag mit den Gastmitgliedern"): die Summen
        # NUR ueber Mitglieder mit Ja und Gast-Mitglieder — sonst ergaebe in kleinen Teams Summe minus sichtbare Zeilen den
        # Wert eines Nicht-Zustimmers. Die Event-Seite hier zeigt weiter die vollen Teamsummen.
        if d.get("summen"):
            d["summen"] = T.event_summen(db, t, e, nur=_netz_teilnehmer(db, t, e, set(gaeste)))
        d["kurz"] = _kurz(db, e, t, True)
        d["mitglieder"] = sorted(set(je_team[t.id]))
        out.append(d)
    return {"events": out, "gastgeber": konfig.instanz()}


# ------------------------------------------------------------------ Heimat: einspielen
def team_events_einspielen(db: Session, p: FedPartner, evs: list[dict], jetzt) -> None:
    db.query(FedFremdTeamEvent).filter_by(partner_id=p.id).delete()
    for e in evs:
        db.add(FedFremdTeamEvent(partner_id=p.id, event_id=int(e.get("id") or 0),
                                 mitglieder_json=json.dumps([str(x) for x in e.get("mitglieder") or []]),
                                 daten_json=json.dumps(e), at=jetzt))


# ------------------------------------------------------------------ Heimat: ausblenden (nur globale)
def ausgeblendet(db: Session) -> set[str]:
    from .auftritt import _lesen
    return {str(x) for x in (_lesen(db, AUS_SCHLUESSEL, []) or [])}


def ausblenden_setzen(db: Session, instanz: str, event_id: int, aus: bool, admin_id: int) -> list[str]:
    from .auftritt import InstEinstellung, _jetzt
    s = ausgeblendet(db)
    k = f"{instanz}:{int(event_id)}"
    (s.add if aus else s.discard)(k)
    e = db.get(InstEinstellung, AUS_SCHLUESSEL) or InstEinstellung(schluessel=AUS_SCHLUESSEL, wert_json="[]")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(sorted(s)), admin_id, _jetzt()
    db.add(e)
    db.commit()
    return sorted(s)


# ------------------------------------------------------------------ Heimat: Kacheln fuer die normalen Listen
def bilder_lokal(db: Session, p: FedPartner, obj):
    """Alle Bilder des Gastgebers (Felder *_url mit /media/-Pfad) als LOKALE Kopie (avatare.lokal) — der Browser sieht
    nie die Partner-Instanz, und es geht auch, wenn die nicht direkt erreichbar ist (Jan 11.11.2026: „event-bilder
    werden noch nicht uebertragen"). Banner gross (fed-events, 1600 px), Logos/Profilbilder klein. Rekursiv."""
    from .avatare import lokal
    basis = (p.basis_url or "").rstrip("/")
    if isinstance(obj, list):
        for x in obj:
            bilder_lokal(db, p, x)
    elif isinstance(obj, dict):
        for key, v in list(obj.items()):
            if isinstance(v, (dict, list)):
                bilder_lokal(db, p, v)
            elif key.endswith("_url") and isinstance(v, str) and (v.startswith("/media/") or v.startswith(basis + "/media/")):
                url = v if v.startswith("http") else basis + v
                # R2-F10: in Anfragen nie auf den Partner warten — fehlt die Kopie, kommt sie im Hintergrund (Platzhalter)
                obj[key] = (lokal(db, url, ordner="fed-events", kante=1600, max_bytes=15 * 1024 * 1024, warten=False)
                            if key.startswith("banner") else lokal(db, url, warten=False))
    return obj


def _kachel(db: Session, p: FedPartner, d: dict, gastgeber: str | None = None) -> dict | None:
    k = dict(d.get("kurz") or {})
    if not k:
        return None
    g = gastgeber or p.instanz
    team = dict(k.get("team") or {})
    k["team"] = team
    bilder_lokal(db, p, k)
    k["spots"] = []                                   # Spot-IDs des Partners passen hier nicht
    k["heimat"] = g
    k["link"] = f"/federation/event/{g}/{int(k.get('id') or 0)}"
    return k


def kacheln_global(db: Session, mit_ausgeblendeten: bool = False) -> list[dict]:
    if not konfig.events_netz_an():
        return []
    out = []
    for g, eid, d, p, via in globale(db, mit_ausgeblendeten):
        k = _kachel(db, p, d, g)
        if k:
            if via:
                k["weitergereicht"] = True
            out.append(k)
    return out


def _ist_mitglied(uid: int, mitglieder_json: str | None) -> bool:
    """Steht unser Fahrer in der Mitgliederliste eines Team-Events? Protokoll 9: als Kennung (alte Gastgeber: Nummer)."""
    from . import kennung
    liste = json.loads(mitglieder_json or "[]")
    return str(uid) in liste or kennung.fahrer(uid) in liste


def kacheln_team(db: Session, uid: int) -> list[dict]:
    if not konfig.events_netz_an():
        return []
    out = []
    for e, p in (db.query(FedFremdTeamEvent, FedPartner).join(FedPartner, FedPartner.id == FedFremdTeamEvent.partner_id)
                 .filter(FedPartner.aktiv.is_(True))):
        if not _ist_mitglied(uid, e.mitglieder_json):
            continue
        k = _kachel(db, p, json.loads(e.daten_json))
        if k:
            out.append(k)
    return out


def _ts(v) -> float:
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(v)).timestamp()
    except ValueError:
        return 0.0


def kacheln_global_aktuell(db: Session, jetzt, vorschau, nachlauf) -> list[dict]:
    """Wie die Community-Liste: bis `nachlauf` nach dem Ende, kommende ab `vorschau` vorher."""
    return [k for k in kacheln_global(db) if _ts(k.get("ende")) > (jetzt - nachlauf).timestamp()
            and _ts(k.get("start")) <= (jetzt + vorschau).timestamp()]


RANG_COMMUNITY = {"laeuft": 0, "auswertung": 1, "beendet": 2, "kommend": 3}
RANG_MEINE = {"laeuft": 0, "kommend": 1, "auswertung": 2, "beendet": 2}


def einordnen(liste: list[dict], dazu: list[dict], rang: dict | None = None) -> list[dict]:
    """Partner-Kacheln in eine Liste einsortieren — Gruppen wie die lokale Liste (`rang`), laufende/kommende nach Start,
    vergangene zuletzt beendet zuerst."""
    if not dazu:
        return liste
    rang = rang or RANG_COMMUNITY

    def sk(k):
        st = k.get("status")
        return (rang.get(st, 3), _ts(k.get("start")) if st in ("laeuft", "kommend") else -_ts(k.get("ende")))
    return sorted(liste + dazu, key=sk)


def detail(db: Session, uid: int, instanz: str, event_id: int) -> dict | None:
    """Volles Event (mit Bestenlisten) fuer die Detailseite: globales (nicht ausgeblendet) oder Team-Event (nur Mitglieder)."""
    treffer = next((x for x in globale(db) if x[0] == instanz.lower() and x[1] == event_id), None)
    p = treffer[3] if treffer else db.query(FedPartner).filter_by(instanz=instanz.lower(), aktiv=True).first()
    if p is None:
        return None
    if treffer is not None:
        d = json.loads(json.dumps(treffer[2]))
    else:
        te = db.query(FedFremdTeamEvent).filter_by(partner_id=p.id, event_id=event_id).first()
        if te is None or not _ist_mitglied(uid, te.mitglieder_json):
            return None
        d = json.loads(te.daten_json)
        d.pop("mitglieder", None)
    bilder_lokal(db, p, d)
    d["gastgeber"] = instanz.lower()
    d["gastgeber_url"] = p.basis_url if p.instanz == instanz.lower() else None
    return links_lokal(d, db)


def links_lokal(d: dict, db: Session | None = None) -> dict:
    """Zeilen des Gastgebers verlinken hier lokal: /federation/session/<uuid> (fuer eigene Sessions leitet die Seite auf
    /sessions/<id> um). Nie ein Link auf die Instanz des Fahrers (Jan 11.11.2026: das sehen nur Admins). Mit `db` nur,
    wenn es die Session hier gibt (weitergereichte Events: Fahrer ferner Instanzen kennt dieser Knoten nicht)."""
    bekannt = None
    if db is not None:
        uuids = [z["session_uuid"] for tf in d.get("tafeln", []) for z in tf.get("zeilen", []) if z.get("session_uuid")]
        from .. import models as _m
        from .modelle import FedFremdSession as _FS
        bekannt = ({u for (u,) in db.query(_FS.session_uuid).filter(_FS.session_uuid.in_(uuids or ["-"]))}
                   | {u for (u,) in db.query(_m.Session.session_uuid).filter(_m.Session.session_uuid.in_(uuids or ["-"]))})
    for tf in d.get("tafeln", []):
        for z in tf.get("zeilen", []):
            if z.get("session_uuid") and (bekannt is None or z["session_uuid"] in bekannt):
                z["extern_url"] = f"/federation/session/{z['session_uuid']}"
    return d
