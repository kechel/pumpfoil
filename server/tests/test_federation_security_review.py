"""Security-Review „ohne Zustimmung verlaesst nichts den Knoten" (06.12.2026, Pflicht vor dem Livegang).

Jan, 05.12.2026: „wenn ein User der Verteilung nicht zugestimmt hat, gar nichts, keine Kennung, keine ID, kein Merkmal,
keine Statistik oder Heatmap-Eintrag oder sowas in die Federation veroeffentlicht wird. Test-User und User, die nicht
zugestimmt haben, sollen einfach gar nicht verteilt werden … abgesehen … von den ganz abstrakten wie insgesamt Anzahl
Fahrer, insgesamt currently pumping … und natuerlich abgesehen von Level 4 und Level 5."

Je Ausgang drei Fahrer mit vergleichbaren Daten: JA (fed_global True), NEIN (ohne Ja), TEST (Ja, aber `hidden` =
Testkonto). JA muss im Ausgang stehen (sonst waere der Test leer), NEIN und TEST nirgends — gesucht wird im serialisierten
Ausgang nach Fahrer-Kennung (kennung.fahrer), Anzeigename, Namens-Hash, alter Konto-Nummer (`alt`), Netz-Kennung und
session_uuid der Sessions. Erlaubte Ausnahmen (Jan 06.12.2026):
Meldungen pseudonym, Likes ohne Ja nur als Anzahl je Session, like_count/comment_count als Summe, Stufe 4/5, REST.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from fed_hilfe import PARTNER, _konto, _sichtbare_session, _signiert, fed, kn  # noqa: F401

_ANGELEGT: dict[str, list[int]] = {"sessions": [], "spots": [], "events": [], "nachrichten": [], "nutzer": []}


@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


@pytest.fixture(autouse=True)
def _aufraeumen():
    """Gemeinsame Test-DB: eigene Sessions, Spots, Nachrichten, Likes, Meldungen, Teilnahmen wieder weg; Events als
    geloescht markieren; die drei Konten bleiben, aber ohne Ja (zaehlen dann nirgends mehr mit)."""
    yield
    from app import models
    from app.db import SessionLocal
    from app.federation.modelle import FedEventTeilnahme
    from app.federation.sozial_netz import FedLike, FedMeldung
    db = SessionLocal()
    try:
        sids, spids, uids = list(_ANGELEGT["sessions"]), list(_ANGELEGT["spots"]), list(_ANGELEGT["nutzer"])
        if _ANGELEGT["nachrichten"]:
            db.query(models.ChatMessage).filter(models.ChatMessage.id.in_(_ANGELEGT["nachrichten"])).delete(
                synchronize_session=False)
        if uids:
            for M in (FedLike, FedMeldung, FedEventTeilnahme):
                db.query(M).filter(M.user_id.in_(uids)).delete(synchronize_session=False)
            db.query(models.ChatRoomState).filter(models.ChatRoomState.user_id.in_(uids)).delete(synchronize_session=False)
            F = models.Friendship
            db.query(F).filter((F.user_lo.in_(uids)) | (F.user_hi.in_(uids))).delete(synchronize_session=False)
            for u in db.query(models.User).filter(models.User.id.in_(uids)):
                s = json.loads(u.settings_json or "{}")
                s.pop("fed_global", None)
                s.pop("fed_details_netzweit", None)
                u.settings_json = json.dumps(s)
        if sids:
            for M in (models.SessionLike, models.AnalysisResult):
                db.query(M).filter(M.session_id.in_(sids)).delete(synchronize_session=False)
            db.query(models.ChatMessage).filter(models.ChatMessage.scope.in_([f"session:{i}" for i in sids])).delete(
                synchronize_session=False)
            db.query(models.Session).filter(models.Session.id.in_(sids)).delete(synchronize_session=False)
        if spids:
            db.query(models.SpotNote).filter(models.SpotNote.spot_id.in_(spids)).delete(synchronize_session=False)
            db.query(models.Session).filter(models.Session.spot_id.in_(spids)).update({"spot_id": None},
                                                                                       synchronize_session=False)
            db.query(models.Spot).filter(models.Spot.id.in_(spids)).delete(synchronize_session=False)
        for e in db.query(models.TeamEvent).filter(models.TeamEvent.id.in_(_ANGELEGT["events"] or [-1])):
            e.geloescht_am = datetime.now(timezone.utc)
        db.commit()
    finally:
        for v in _ANGELEGT.values():
            v.clear()
        db.close()


@pytest.fixture(autouse=True)
def _zusatztabellen():
    from app.db import Base, engine
    from app.federation import ersatzbild, formbild, fremdpumps, nennung  # noqa: F401  (Tabellen registrieren)
    Base.metadata.create_all(bind=engine)


def _knoten(monkeypatch, **aus):
    """Knoten-Sperren nur fuer diesen Test (alle Netz-Felder an, ausser `aus`)."""
    from app.federation import netzprivat
    w = {f: f not in aus for f in netzprivat.FELDER}
    monkeypatch.setattr(netzprivat, "knoten", lambda db=None: dict(w))


def _setze(db, uid, **werte):
    from app import models
    u = db.get(models.User, uid)
    s = json.loads(u.settings_json or "{}")
    s.update(werte)
    u.settings_json = json.dumps(s)
    db.commit()
    return u


def _session(db, uid, uuid, *, spot=None, wert=300.0, start=None):
    """Community-sichtbare Session (Stufe 1), standardmaessig 20 Tage alt (nicht in Events anderer Tests)."""
    s = _sichtbare_session(db, uid, uuid)
    s.started_at = start or datetime.now(timezone.utc) - timedelta(days=20)
    s.ended_at = s.started_at + timedelta(minutes=30)
    if spot is not None:
        s.spot_id, s.place_name, s.place_lat, s.place_lon = spot.id, spot.name, spot.lat, spot.lon
    from app import models
    ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).one()
    ar.best_distance_m, ar.foiling_distance_m = wert, wert * 2
    db.commit()
    _ANGELEGT["sessions"].append(s.id)
    return s


def _spot(db, name, lat=47.61, lon=9.42):
    from app import models
    sp = models.Spot(name=name, lat=lat, lon=lon)
    db.add(sp)
    db.commit()
    _ANGELEGT["spots"].append(sp.id)
    return sp


@pytest.fixture
def drei(client, fed, monkeypatch):
    """JA, NEIN, TEST mit je einer sichtbaren Session am selben Spot. Namen eindeutig je Lauf (gemeinsame Test-DB)."""
    from app import models
    db = fed["db"]
    _knoten(monkeypatch)
    z = secrets.token_hex(3)
    sp = _spot(db, f"SR Spot {z}", 46.0 + secrets.randbelow(1000) / 1000, 7.0 + secrets.randbelow(1000) / 1000)
    out = {"spot": sp, "z": z}
    for rolle in ("ja", "nein", "test"):
        name = f"Sr{rolle.capitalize()}{z}"
        uid, h = _konto(client, f"sr-{rolle}-{z}@example.org", name)
        _ANGELEGT["nutzer"].append(uid)
        if rolle != "nein":
            _setze(db, uid, fed_global=True)
        if rolle == "test":
            db.get(models.User, uid).hidden = True
            db.commit()
        s = _session(db, uid, f"sr-{rolle}-{z}", spot=sp)
        out[rolle] = SimpleNamespace(id=uid, h=h, name=name, sessions=[s])
    return out


def _marken(db, f) -> list[str]:
    """Alles, woran man einen Fahrer im Netz erkennen koennte."""
    from app import models
    from app.federation import kennung
    from app.federation.namen import name_hash
    m = [kennung.fahrer(f.id), f.name, name_hash(f.name), f'"alt": "{f.id}"', f'"alt":"{f.id}"']
    for s in f.sessions:
        m += [kennung.netz(s.id), db.get(models.Session, s.id).session_uuid]
    return m


def _pruefen(db, drei, text: str, *, ja_drin: bool = True, wo: str = "") -> None:
    if ja_drin:
        assert any(x in text for x in _marken(db, drei["ja"])), f"{wo}: JA fehlt — Test waere leer"
    for rolle in ("nein", "test"):
        treffer = [x for x in _marken(db, drei[rolle]) if x in text]
        assert not treffer, f"{wo}: {rolle.upper()} im Ausgang: {treffer}"


def _dump(x) -> str:
    return json.dumps(x, default=str, ensure_ascii=False)


# ------------------------------------------------------------------ Sozialdaten fuer alle drei
def _sozial(db, drei, p):
    """Je Fahrer: Kommentar an der Session von JA, Like daran, Spot-Beschreibung, Like/Kommentar/Meldung an einer
    Partner-Session, Teilnahme an einem Event des Partners."""
    from app import models
    from app.federation.modelle import FedEventTeilnahme
    from app.federation.sozial_netz import FedLike, FedMeldung
    s_ja = drei["ja"].sessions[0]
    fremd = kn(f"sr-fremd-{drei['z']}")
    for rolle in ("ja", "nein", "test"):
        f = drei[rolle]
        m = models.ChatMessage(scope=f"session:{s_ja.id}", user_id=f.id, text=f"Kommentar {f.name}")
        mf = models.ChatMessage(scope=f"fed:{fremd}", user_id=f.id, text=f"Netzkommentar {f.name}")
        db.add_all([m, mf])
        db.flush()
        _ANGELEGT["nachrichten"] += [m.id, mf.id]
        if rolle != "ja":
            db.add(models.SessionLike(session_id=s_ja.id, user_id=f.id))
        db.add(models.SpotNote(spot_id=drei["spot"].id, user_id=f.id, text=f"Notiz {f.name}"))
        db.add(FedLike(user_id=f.id, session_uuid=fremd))
        db.add(FedMeldung(user_id=f.id, session_uuid=fremd, art="np", note=None))
        db.add(FedEventTeilnahme(user_id=f.id, gastgeber=p.instanz, event_id=4242, wert="an",
                                 zeit=datetime.now(timezone.utc)))
    db.commit()
    return fremd


# ------------------------------------------------------------------ 1 alle Stufe-1-Staende
def test_stufe1_staende_ohne_nein_und_test(ohne_ja_echt, client, fed, drei):
    """aktueller_stand (session/nutzer), namen, konten, spots, spotnotizen, teilnahme, kommentar, kommentar_in, like_in,
    meldung_in, team_mitglied: NEIN und TEST nirgends, JA ueberall, wo er Daten hat."""
    from app.federation import fedweit, stufe1, sozial_netz, teams_beitritt
    db, p = fed["db"], fed["partner"]
    fremd = _sozial(db, drei, p)
    ses, nut = stufe1.aktueller_stand(db)
    staende = {"session": ses, "nutzer": nut, "name": stufe1.namen_stand(db), "konto": stufe1.konten_stand(db),
               "spotnotiz": stufe1.spotnotizen_stand(db), "teilnahme": fedweit.teilnahme_stand(db),
               "kommentar": sozial_netz.kommentar_stand(db), "kommentar_in": sozial_netz.kommentar_in_stand(db),
               "like_in": sozial_netz.like_in_stand(db), "team_mitglied": teams_beitritt.stand(db)}
    for art, st in staende.items():
        _pruefen(db, drei, _dump(st), ja_drin=art != "team_mitglied", wo=art)
    # Spot-Karte: Name/Lage + Anzahl Sessions — nur die von JA zaehlt (Heatmap-/Statistik-Grundsatz)
    sp = stufe1.spots_stand(db)[str(drei["spot"].id)]
    assert sp["sessions"] == 1, sp
    # Likes ohne Ja: nur EIN Eintrag je Session mit der Anzahl (Ausnahme Jan 06.12.2026), Testkonto zaehlt gar nicht
    li = staende["like_in"]
    assert li[f"{fremd}:anonym"] == {"session": fremd, "anonym": 1}
    # Meldungen: pseudonym auch ohne Ja (Ausnahme), aber nie Kennung/Name; Testkonto meldet nicht ins Netz
    meld = sozial_netz.meldung_in_stand(db)
    mine = {k: d for k, d in meld.items() if k.startswith(fremd + ":")}
    assert len(mine) == 2, mine                                   # JA + NEIN, je ein Pseudonym; TEST nicht
    _pruefen(db, drei, _dump(mine), ja_drin=False, wo="meldung_in")
    assert not any(x in _dump(mine) for x in _marken(db, drei["ja"]))


# ------------------------------------------------------------------ 2 Aenderungs-Log, Relay-Log, /changes, /relay
def test_ausgabe_changes_und_relay_ohne_nein_und_test(ohne_ja_echt, client, fed, drei):
    """Der ganze Takt (ausgabe.aktualisieren: Stufe 1 + Stufe 2 + Relay-Log) und die signierten Abrufe /fed/v1/changes und
    /fed/v1/relay: kein Eintrag (auch keine Loeschmarke) traegt NEIN oder TEST. Alle drei wollen Stufe 2 netzweit."""
    from app.federation import ausgabe
    from app.federation.modelle import FedAenderung
    from app.federation.relay2 import FedRelayLog
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    for rolle in ("ja", "nein", "test"):
        _setze(db, drei[rolle].id, fed_details_netzweit=True)
    _sozial(db, drei, p)
    r0 = db.query(FedRelayLog.id).order_by(FedRelayLog.id.desc()).limit(1).scalar() or 0
    ausgabe.aktualisieren(db, voll=True, max_nutzer=10 ** 6, max_sessions=10 ** 7)
    db.commit()
    log = [(a.art, a.schluessel, a.daten_json) for a in db.query(FedAenderung)]
    relay = [(z.art, z.schluessel, z.daten_json) for z in db.query(FedRelayLog).filter(FedRelayLog.id > r0)]
    _pruefen(db, drei, _dump(log), wo="fed_aenderung")
    _pruefen(db, drei, _dump(relay), wo="fed_relay_log")
    # Bestandsliste (/fed/v1/bestand/<heimat>): nur Schluessel + Signierzeit aus dem eigenen Relay-Log
    from app.federation import bestand
    _pruefen(db, drei, _dump(bestand.bauen(db)), wo="bestand")
    assert any(a == "details" for a, _, _ in log), "Stufe 2 fehlt — Test waere leer"
    # signierte Abrufe wie ein Partner
    for pfad0 in ("/fed/v1/changes", "/fed/v1/relay"):
        since, texte = 0, []
        for _ in range(200):
            pf = f"{pfad0}?since={since}&limit=1000"
            r = client.get(pf, headers=_signiert(key, "GET", pf))
            assert r.status_code == 200, r.text
            j = r.json()
            texte.append(r.text)
            if not j.get("mehr"):
                break
            since = j["bis"]
        _pruefen(db, drei, "".join(texte), wo=pfad0)
    # Widerruf von JA: Loeschmarken kommen (Kontrolle), fuer NEIN entsteht nie eine
    _setze(db, drei["ja"].id, fed_global=False)
    ausgabe.aktualisieren(db, voll=True, max_nutzer=10 ** 6, max_sessions=10 ** 7)
    db.commit()
    marken = [(a.art, a.schluessel) for a in db.query(FedAenderung).filter(FedAenderung.art.like("loeschung_%"))]
    from app.federation import kennung
    assert ("loeschung_konto", kennung.fahrer(drei["ja"].id)) in marken
    _pruefen(db, drei, _dump(marken), ja_drin=True, wo="loeschmarken")


# ------------------------------------------------------------------ 3 Zahlen: nur Gesamtsummen der Eingewilligten
def test_zahlen_und_live_nur_summen_ohne_beitrag_von_nein_und_test(ohne_ja_echt, client, fed, drei, monkeypatch):
    """/fed/v1/live und das signierte Summen-Paket (zahlen): NEIN und TEST zaehlen weder als Foiler noch als „pumpt gerade"
    noch mit Sessions/Pumps; eine neue Session von JA aendert nur die Summe."""
    from app.api import devices
    from app.federation import zahlen
    db = fed["db"]
    ids = zahlen.netz_ids(db)
    assert drei["ja"].id in ids and drei["nein"].id not in ids and drei["test"].id not in ids
    monkeypatch.setattr(devices, "_aktive_nutzer", lambda db_: {drei[r].id for r in ("ja", "nein", "test")})
    pf = "/fed/v1/live"
    live = client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()
    assert live["anzahl"] == 1 and live["foiler"] == len(ids)
    vorher = zahlen._eigene_summen(db)
    _session(db, drei["nein"].id, f"sr-nein2-{drei['z']}")
    _session(db, drei["test"].id, f"sr-test2-{drei['z']}")
    gleich = zahlen._eigene_summen(db)
    assert (gleich["sessions"], gleich["pumps"], gleich["foiler"]) == (vorher["sessions"], vorher["pumps"], vorher["foiler"])
    _session(db, drei["ja"].id, f"sr-ja2-{drei['z']}")
    assert zahlen._eigene_summen(db)["sessions"] == vorher["sessions"] + 1
    _pruefen(db, drei, _dump(zahlen.ausgabe(db)), ja_drin=False, wo="zahlen")


# ------------------------------------------------------------------ 4 Heatmap
def test_heatmap_zellen_nur_von_ja(ohne_ja_echt, client, fed, drei):
    """Heatmap-Zellen fuers Netz (alle Zoomstufen kommen aus derselben Session-Auswahl heatmap_netz._netz_sids)."""
    from app.federation import heatmap_netz
    drin, _ = heatmap_netz._netz_sids()
    assert drei["ja"].sessions[0].id in drin
    assert drei["nein"].sessions[0].id not in drin and drei["test"].sessions[0].id not in drin


# ------------------------------------------------------------------ 5 Team im Netz
def test_team_im_netz_mitglieder_nur_ja(ohne_ja_echt, client, fed, drei):
    """Team im Netz (Fassung 2): NEIN und TEST stehen nicht in der Mitgliederliste, auch mit ausdruecklicher
    Team-Zustimmung; die Mitgliederzahl ist die Laenge der Liste (nur JA)."""
    from app import models
    from app.federation import fedweit, stufe1
    db = fed["db"]
    r = client.post("/api/teams", headers=drei["ja"].h, json={"name": f"SR Team {drei['z']}"})
    assert r.status_code == 200, r.text
    tm = db.query(models.Team).filter_by(slug=r.json()["slug"]).one()
    tm.frei_am, tm.frei_name = datetime.now(timezone.utc), tm.name
    for rolle in ("nein", "test"):
        db.add(models.TeamMitglied(team_id=tm.id, user_id=drei[rolle].id, rolle="mitglied", status="aktiv",
                                   zustimmung_am=datetime.now(timezone.utc)))
        fedweit.mitglied_netz_zustimmen(db, tm.id, drei[rolle].id)
    db.commit()
    assert client.put(f"/api/fed/team/{tm.slug}/bedingung", headers=drei["ja"].h, json={"an": True}).json()["angenommen"]
    e = stufe1.teams_stand(db)[str(tm.id)]
    _pruefen(db, drei, _dump(e), wo="team")
    assert len(e["mitglieder"]) == 1


# ------------------------------------------------------------------ 6 Events
def _offiziell(client, db, monkeypatch, leiter_h, fed_weit=True):
    from app import models
    from app.federation.modelle import FedEventEinstellung
    jetzt = datetime.now(timezone.utc)
    slug = client.post("/api/teams", headers=leiter_h, json={"name": f"SR Offiziell {secrets.token_hex(3)}"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="SR Fed-Event", start=jetzt - timedelta(days=1), ende=jetzt + timedelta(days=1),
                         zeitzone="Europe/Berlin",
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]), global_event=True)
    db.add(e)
    db.commit()
    _ANGELEGT["events"].append(e.id)
    if fed_weit:
        db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=240, name_bleibt=False, einsprueche=False,
                                   echte_spur_top=0, fassung=0))
        db.commit()
    return t, e


def _im_event(db, drei, werte: dict[str, float]):
    beginn = (datetime.now(timezone.utc) - timedelta(hours=3)).replace(second=0, microsecond=0)
    for rolle, w in werte.items():
        drei[rolle].sessions.append(_session(db, drei[rolle].id, f"sr-ev-{rolle}-{secrets.token_hex(3)}", wert=w,
                                             start=beginn))


def test_fedweites_event_bestenliste_nur_ja(ohne_ja_echt, client, fed, drei, monkeypatch):
    """/fed/v1/events (eigenes federationsweites Event): NEIN und TEST stehen nicht in der Bestenliste, obwohl beide mit
    besseren Werten „an" in der Teilnahme-Tabelle stehen; JA steht auf Rang 1 (kein Rang wird durch sie verschoben)."""
    from app import teams as T
    from app.federation.modelle import FedEventTeilnahme
    db = fed["db"]
    leiter, hl = _konto(client, f"sr-leit-{drei['z']}@example.org", f"SrLeit{drei['z']}")
    _ANGELEGT["nutzer"].append(leiter)
    _, e = _offiziell(client, db, monkeypatch, hl)
    for rolle in ("ja", "nein", "test"):
        db.add(FedEventTeilnahme(user_id=drei[rolle].id, gastgeber="hier.test", event_id=e.id, wert="an",
                                 zeit=datetime.now(timezone.utc)))
    db.commit()
    _im_event(db, drei, {"ja": 300.0, "nein": 400.0, "test": 500.0})
    T._cache.clear()
    pf = "/fed/v1/events"
    r = client.get(pf, headers=_signiert(fed["key"], "GET", pf))
    ev = next(x for x in r.json()["events"] if x["id"] == e.id)
    _pruefen(db, drei, _dump(ev), wo="events")
    zeilen = ev["tafeln"][0]["zeilen"]
    assert [z["rang"] for z in zeilen] == [1], zeilen


def test_team_events_an_gast_heimat_ohne_nein_test_und_ohne_rangluecke(ohne_ja_echt, client, fed, drei):
    """/fed/v1/team-events: Zeilen von NEIN/TEST fehlen UND verschieben den Rang von JA nicht (Fix 06.12.2026,
    events._fuer_partner: vorher behielt JA den Gastgeber-Rang 2 — die Luecke verriet einen Nicht-Zustimmer davor)."""
    from app import models, teams as T
    from app.federation import anmeldung
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    gast = anmeldung.schatten_konto(db, p, f"sr-g-{drei['z']}", "SrGast", None, None)
    leiter, hl = _konto(client, f"sr-tl-{drei['z']}@example.org", f"SrTl{drei['z']}")
    _ANGELEGT["nutzer"].append(leiter)
    slug = client.post("/api/teams", headers=hl, json={"name": f"SR Teamev {drei['z']}"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    for uid in (gast.id, drei["ja"].id, drei["nein"].id, drei["test"].id):
        db.add(models.TeamMitglied(team_id=t.id, user_id=uid, rolle="mitglied", status="aktiv"))
    ev = models.TeamEvent(team_id=t.id, titel=f"SR intern {drei['z']}", start=jetzt - timedelta(hours=6),
                          ende=jetzt + timedelta(days=1), tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil"}]),
                          summen_json=json.dumps(["sessions", "distance_m", "aktive"]))
    db.add(ev)
    db.commit()
    _ANGELEGT["events"].append(ev.id)
    _setze(db, drei["ja"].id, wertungsklasse="m")
    _setze(db, drei["nein"].id, wertungsklasse="w")
    T._KLASSEN["zeit"] = 0
    _im_event(db, drei, {"ja": 300.0, "nein": 400.0, "test": 500.0})
    T._cache.clear()
    lokal = T.event_berechnen(db, t, ev)[0]["zeilen"]
    assert [z["user_id"] for z in lokal][:2] == [drei["nein"].id, drei["ja"].id]      # beim Gastgeber: NEIN vor JA
    assert T.klassen_angebot(db, T.event_berechnen(db, t, ev)) == {"m": 1, "w": 1}     # lokal: beide Klassen
    pf = "/fed/v1/team-events"
    out = next(x for x in client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()["events"] if x["id"] == ev.id)
    _pruefen(db, drei, _dump(out), wo="team-events")
    assert [z["rang"] for z in out["tafeln"][0]["zeilen"]] == [1]                     # ohne Fix: [2]
    # Klassen-Angebot nur aus den Zeilen, die hinausgehen (ohne Fix: Wertungsklasse von NEIN mitgezaehlt)
    assert sum((out.get("klassen") or {}).values()) <= 1, out.get("klassen")
    # die lokale Seite bleibt unveraendert (Zeilen aus dem Cache wurden nicht veraendert)
    lokal2 = T.event_berechnen(db, t, ev)[0]["zeilen"]
    assert [(z["user_id"], z["rang"]) for z in lokal2][:2] == [(drei["nein"].id, 1), (drei["ja"].id, 2)]


def test_team_events_summen_ohne_beitrag_von_nein(ohne_ja_echt, client, fed, drei):
    """O1 (behoben 06.12.2026): Summen an die Gast-Heimat nur ueber Mitglieder mit Ja + Gaeste; lokal weiter alle."""
    from app import models, teams as T
    from app.federation import anmeldung
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    gast = anmeldung.schatten_konto(db, p, f"sr-gs-{drei['z']}", "SrGastS", None, None)
    leiter, hl = _konto(client, f"sr-ts-{drei['z']}@example.org", f"SrTs{drei['z']}")
    _ANGELEGT["nutzer"].append(leiter)
    slug = client.post("/api/teams", headers=hl, json={"name": f"SR Summen {drei['z']}"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    for uid in (gast.id, drei["ja"].id, drei["nein"].id):
        db.add(models.TeamMitglied(team_id=t.id, user_id=uid, rolle="mitglied", status="aktiv"))
    ev = models.TeamEvent(team_id=t.id, titel=f"SR Summen {drei['z']}", start=jetzt - timedelta(hours=6),
                          ende=jetzt + timedelta(days=1), tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil"}]),
                          summen_json=json.dumps(["sessions", "distance_m", "aktive"]))
    db.add(ev)
    db.commit()
    _ANGELEGT["events"].append(ev.id)
    _im_event(db, drei, {"ja": 300.0, "nein": 400.0})
    T._cache.clear()
    pf = "/fed/v1/team-events"
    out = next(x for x in client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()["events"] if x["id"] == ev.id)
    assert out["summen"].get("sessions") == 1, out["summen"]       # vor O1-Fix 2: die Session von NEIN zaehlte mit
    lokal = T.event_summen(db, t, db.get(models.TeamEvent, ev.id))
    assert lokal.get("sessions") == 2, lokal                          # die Event-Seite hier zaehlt alle Mitglieder


# ------------------------------------------------------------------ 7 Live-Profilseite
def test_foiler_seite_nicht_fuer_nein_und_test(ohne_ja_echt, client, fed, drei):
    """/fed/v1/foiler/<kennung>: NEIN und TEST -> 404 (wie ein unbekanntes Konto), JA mit Stufe 2 netzweit -> Seite."""
    from app.federation import kennung
    db, p = fed["db"], fed["partner"]
    p.stufe_max, p.stufe_gegen = 2, 2
    db.commit()
    for rolle in ("ja", "nein", "test"):
        _setze(db, drei[rolle].id, fed_details_netzweit=True)
    for rolle, erwartet in (("ja", 200), ("nein", 404), ("test", 404)):
        pf = f"/fed/v1/foiler/{kennung.fahrer(drei[rolle].id)}"
        r = client.get(pf, headers=_signiert(fed["key"], "GET", pf))
        assert r.status_code == erwartet, (rolle, r.status_code, r.text[:200])
        if rolle != "ja":
            _pruefen(db, drei, r.text, ja_drin=False, wo=f"foiler/{rolle}")
    unbekannt = f"/fed/v1/foiler/{kennung.fahrer(10 ** 9)}"
    assert client.get(unbekannt, headers=_signiert(fed["key"], "GET", unbekannt)).status_code == 404


# ------------------------------------------------------------------ 8 DMs und Freundschaften an die Partner
def test_dm_und_freundschaft_ausgang_ohne_nein_und_test(ohne_ja_echt, client, fed, drei, monkeypatch):
    """chat.weiterleiten (POST /fed/v1/dm) und freunde_netz.weiterleiten (POST /fed/v1/freund): Nachrichten und
    Freundschaften von NEIN/TEST mit einem Fahrer des Partners verlassen den Knoten nicht."""
    from app import models
    from app.federation import anmeldung, chat, freunde_netz, signatur
    db, p = fed["db"], fed["partner"]
    gast = anmeldung.schatten_konto(db, p, f"sr-dm-{drei['z']}", "SrDmGast", "DE", None)
    db.commit()
    for rolle in ("ja", "nein", "test"):
        uid = drei[rolle].id
        sc = f"dm:{min(uid, gast.id)}-{max(uid, gast.id)}"
        db.add(models.ChatRoomState(user_id=gast.id, scope=sc))
        m = models.ChatMessage(scope=sc, user_id=uid, text=f"Hallo von {drei[rolle].name}")
        db.add(m)
        db.flush()
        _ANGELEGT["nachrichten"].append(m.id)
        db.add(models.Friendship(user_lo=min(uid, gast.id), user_hi=max(uid, gast.id), requester_id=uid, status="accepted"))
    db.commit()
    gesendet: list[str] = []

    def anfrage(p_, methode, pfad, body=None, timeout=None):
        gesendet.append(f"{methode} {pfad} {(body or b'').decode()}")
        return SimpleNamespace(status_code=200, text="{}", json=lambda: {})
    monkeypatch.setattr(signatur, "anfrage", anfrage)
    chat.weiterleiten(db)
    freunde_netz.weiterleiten(db)
    alles = "\n".join(gesendet)
    assert "/fed/v1/dm" in alles and "/fed/v1/freund" in alles
    _pruefen(db, drei, alles, wo="dm/freund")
    # Ausnahme der eigenen Sammlung, nicht der Regel: die Gast-Zeile wieder weg
    db.query(models.ChatRoomState).filter_by(user_id=gast.id).delete()
    F = models.Friendship
    db.query(F).filter((F.user_lo == gast.id) | (F.user_hi == gast.id)).delete(synchronize_session=False)
    db.commit()


# ------------------------------------------------------------------ 9 eingehende Anfragen verraten nichts
def test_freund_und_dm_eingang_antworten_fuer_nein_und_test_wie_unbekannt(ohne_ja_echt, client, fed, drei):
    """POST /fed/v1/freund und /fed/v1/dm an NEIN/TEST: dieselbe Antwort wie an ein unbekanntes Konto (kein Orakel
    „gibt es / hat zugestimmt"). Testkonten fallen schon ueber freunde.darf_freunde_haben bzw. chat.empfangen (hidden)."""
    from app.federation import kennung

    def freund(fk):
        b = json.dumps({"von": {"instanz": PARTNER, "id": f"sr-f-{drei['z']}"}, "an": {"id": fk}, "stand": "pending|x",
                        "eigener": {"name": "SrFern"}}).encode()
        return client.post("/fed/v1/freund", content=b, headers=_signiert(fed["key"], "POST", "/fed/v1/freund", b)).status_code

    def dm(fk, n):
        b = json.dumps({"fed_id": f"{PARTNER}:sr-{drei['z']}-{n}", "von": {"instanz": PARTNER, "id": f"sr-f-{drei['z']}"},
                        "an": {"instanz": "hier.test", "id": fk}, "text": "hallo", "eigener": {"name": "SrFern"}}).encode()
        return client.post("/fed/v1/dm", content=b, headers=_signiert(fed["key"], "POST", "/fed/v1/dm", b)).status_code

    unbekannt = kennung.fahrer(10 ** 9)
    assert freund(kennung.fahrer(drei["nein"].id)) == freund(kennung.fahrer(drei["test"].id)) == freund(unbekannt) == 404
    assert dm(kennung.fahrer(drei["nein"].id), 1) == dm(kennung.fahrer(drei["test"].id), 2) == dm(unbekannt, 3) == 403
    assert dm(kennung.fahrer(drei["ja"].id), 4) == 200                 # Kontrolle: mit Ja kommt die Nachricht an


# ------------------------------------------------------------------ 10 Aufrufe, die ein Fahrer selbst ausloest
def _mitschnitt(monkeypatch, status=404, antwort=None):
    from app.federation import signatur
    gesendet: list[str] = []

    def anfrage(p_, methode, pfad, body=None, timeout=None):
        gesendet.append(f"{methode} {pfad} {(body or b'').decode()}")
        return SimpleNamespace(status_code=status, text=json.dumps(antwort or {}), json=lambda: antwort or {})
    monkeypatch.setattr(signatur, "anfrage", anfrage)
    return gesendet


def test_fremde_profilseite_schickt_kennung_nur_mit_ja(ohne_ja_echt, client, fed, drei, monkeypatch):
    """Profilseite eines Partner-Fahrers (foiler.partner_seite -> GET /fed/v1/foiler/<id>?betrachter=…): die eigene
    Kennung geht nur von JA mit (Fix 06.12.2026; vorher bei jedem Aufruf, auch von NEIN und TEST)."""
    from app import models
    from app.federation import foiler
    from app.federation.modelle import FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    n = FedFremdNutzer(partner_id=p.id, remote_id=f"sr-pf-{drei['z']}", display_name="SrFernFahrer")
    db.add(n)
    db.commit()
    try:
        gesendet = _mitschnitt(monkeypatch)
        for rolle in ("ja", "nein", "test"):
            foiler.partner_seite(db, db.get(models.User, drei[rolle].id), n.id)
        assert len(gesendet) == 3
        _pruefen(db, drei, "\n".join(gesendet), wo="foiler-betrachter")
    finally:
        db.delete(n)
        db.commit()


def test_testkonto_keine_gast_anmeldung_und_kein_spotnotiz_like(ohne_ja_echt, client, fed, drei, monkeypatch):
    """Testkonto mit Ja: keine Gast-Anmeldung beim Partner (Name/Bild/Kennung im Claim) und kein Like/Meldung an einer
    Partner-Spot-Beschreibung (Kennung/Name im Body) — Fix 06.12.2026 jugend.interaktion_erlaubt/-sperre (hidden)."""
    from fastapi import HTTPException
    from app import models
    from app.federation import jugend, sozial
    from app.federation.modelle import FedFremdSpotNotiz
    db, p = fed["db"], fed["partner"]
    body = {"ziel": PARTNER, "state": "s" * 20}
    assert client.post("/api/fed/anmelden/bestaetigen", headers=drei["test"].h, json=body).status_code == 403
    assert client.post("/api/fed/anmelden/bestaetigen", headers=drei["nein"].h, json=body).status_code == 403
    assert client.post("/api/fed/anmelden/bestaetigen", headers=drei["ja"].h, json=body).status_code == 200
    n = FedFremdSpotNotiz(partner_id=p.id, schluessel=f"1:sr-{drei['z']}", remote_user=f"sr-sn-{drei['z']}", name="SrFern",
                          text="Schoener See", lat=47.0, lon=9.0)
    db.add(n)
    db.commit()
    try:
        gesendet = _mitschnitt(monkeypatch, status=200, antwort={"liked": True, "like_count": 1})
        for rolle in ("nein", "test"):
            with pytest.raises(HTTPException) as e:
                sozial.notiz_weiterleiten(db, db.get(models.User, drei[rolle].id), n.id, "like")
            assert e.value.status_code == 403
            assert e.value.detail == (jugend.TEST_HINWEIS if rolle == "test" else jugend.INTERAKTION_HINWEIS)
        sozial.notiz_weiterleiten(db, db.get(models.User, drei["ja"].id), n.id, "like")
        assert len(gesendet) == 1
        _pruefen(db, drei, "\n".join(gesendet), wo="spotnotiz")
    finally:
        from app.federation.modelle import FedNotizMein
        db.query(FedNotizMein).filter_by(notiz_id=n.id).delete()
        db.delete(n)
        db.commit()
