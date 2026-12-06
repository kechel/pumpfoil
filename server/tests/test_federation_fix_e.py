"""Review 01.12.2026, Entscheidungen B3, B7, B8, B13, B14 (+ Hinweis A13): Spots/Heatmap/gruene Spots nur mit Einwilligung
und Netz-„Ort", Namens-Hashes nur mit Ja, Live-Profilseite/Live-Spot mit Netz-Privatsphaere und „Stufe 2 netzweit",
Blockieren/Sperrliste loeschen wirklich, Hot Swap nur bei gleichem Betreiber laut Serverliste."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from fed_hilfe import PARTNER, _konto, _sichtbare_session, fed  # noqa: F401


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



_ANGELEGT: dict[str, list[int]] = {"sessions": [], "spots": []}


@pytest.fixture(autouse=True)
def _aufraeumen():
    """Die Test-DB ist gemeinsam und bleibt ueber den Lauf bestehen: eigene Sessions und Spots (samt Notizen/Likes)
    wieder entfernen — sonst zaehlen sie in Events, Spot-Karten und Summen anderer Tests mit."""
    yield
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        sids, spids = list(_ANGELEGT["sessions"]), list(_ANGELEGT["spots"])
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
        db.commit()
    finally:
        _ANGELEGT["sessions"].clear()
        _ANGELEGT["spots"].clear()
        db.close()


@pytest.fixture(autouse=True)
def _zusatztabellen():
    """nennung/ersatzbild (gps=false) braucht heatmap_netz._netz_sids — auch im Einzellauf dieser Datei. Ohne `fed`
    (das schaltete sonst ohne_ja_echt ab)."""
    from app.db import Base, engine
    from app.federation import ersatzbild, nennung  # noqa: F401  (Tabellen registrieren)
    Base.metadata.create_all(bind=engine)


@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


def _knoten(monkeypatch, **aus):
    """Knoten-Sperren (Admin › Federation › Datenschutz) nur fuer diesen Test — nie in die gemeinsame Test-DB schreiben."""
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


def _spot(db, name, lat=47.61, lon=9.42):
    from app import models
    sp = models.Spot(name=name, lat=lat, lon=lon)
    db.add(sp)
    db.commit()
    _ANGELEGT["spots"].append(sp.id)
    return sp


def _alt(db, uid, uuid, tage=20):
    """Sichtbare Session, aber 20 Tage alt: die Test-DB ist gemeinsam und wird nicht geleert — Sessions von heute
    landeten sonst in den globalen Events spaeter laufender Tests (test_globales_event_netzweit zaehlt alle)."""
    s = _sichtbare_session(db, uid, uuid)
    s.started_at = datetime.now(timezone.utc) - timedelta(days=tage)
    db.commit()
    _ANGELEGT["sessions"].append(s.id)
    return s


def _am_spot(db, uid, uuid, sp, sport="pumpfoil", tage=20):
    s = _alt(db, uid, uuid)
    s.spot_id, s.place_name, s.place_lat, s.place_lon = sp.id, sp.name, sp.lat, sp.lon
    s.sport_class = sport
    s.started_at = datetime.now(timezone.utc) - timedelta(days=tage)
    db.commit()
    return s


def _ja(db, uid, **mehr):
    return _setze(db, uid, fed_global=True, **mehr)


# ------------------------------------------------------------------ B3 Spots
def test_b3_spots_nur_mit_ja_netzort_und_sportart(ohne_ja_echt, client, fed, monkeypatch):
    """spots_stand: zaehlt nur Fahrer mit Ja, nie unter 16, nicht mit Netz-„Ort aus", nur Sportarten aus `raus`;
    Knoten mit Ort aus -> keine Spots (im Ausgabelauf als Loeschmarke)."""
    from app import models
    from app.federation import sportarten, stufe1
    db = fed["db"]
    _knoten(monkeypatch)
    sp = _spot(db, "B3 Ruhigsee")
    a, _ = _konto(client, "b3-a@example.org", "BDreiA")
    o, _ = _konto(client, "b3-ort@example.org", "BDreiOrt")
    j, _ = _konto(client, "b3-jung@example.org", "BDreiJung")
    n, _ = _konto(client, "b3-nein@example.org", "BDreiNein")
    _ja(db, a)
    _ja(db, o, netz_privat={"ort": False})
    _ja(db, j)
    db.get(models.User, j).age_bracket = "13-15"
    db.commit()
    for uid, k in ((a, "b3-a1"), (o, "b3-o1"), (j, "b3-j1"), (n, "b3-n1")):
        _am_spot(db, uid, k, sp)
    st = stufe1.spots_stand(db)
    assert st[str(sp.id)]["sessions"] == 1                    # nur a (ohne Fix: 4)
    assert st[str(sp.id)]["lat"] == round(sp.lat, 5)
    # Rueckschluss: die neue Session von o (Ort aus) laesst die Spot-Zahl nicht steigen
    _am_spot(db, o, "b3-o2", sp)
    assert stufe1.spots_stand(db)[str(sp.id)]["sessions"] == 1
    _am_spot(db, a, "b3-a2", sp)
    assert stufe1.spots_stand(db)[str(sp.id)]["sessions"] == 2
    # Sportarten-Filter des Betreibers
    monkeypatch.setattr(sportarten, "lesen", lambda db: {"raus": ["wingfoil"], "rein": None})
    assert str(sp.id) not in stufe1.spots_stand(db)
    monkeypatch.setattr(sportarten, "lesen", lambda db: {"raus": None, "rein": None})
    # Knoten mit Ort aus: gar keine Spots ins Netz
    _knoten(monkeypatch, ort=False)
    assert stufe1.spots_stand(db) == {}


def test_b3_spots_knoten_ort_aus_loeschmarke(client, fed, monkeypatch):
    """Ein schon hinausgegebener Spot geht als `loeschung_spot` zurueck, sobald der Knoten Ort sperrt."""
    import hashlib
    from app.federation import stufe1
    from app.federation.modelle import FedAenderung
    db = fed["db"]
    _knoten(monkeypatch)
    sp = _spot(db, "B3 Markensee")
    a, _ = _konto(client, "b3m-a@example.org", "BDreiMarke")
    _am_spot(db, a, "b3m-1", sp)
    hf = lambda d: hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()  # noqa: E731
    stufe1.ausgeben(db, hf)
    db.commit()
    assert db.query(FedAenderung).filter_by(art="spot", schluessel=str(sp.id)).first() is not None
    _knoten(monkeypatch, ort=False)
    stufe1.ausgeben(db, hf)
    db.commit()
    assert db.query(FedAenderung).filter_by(art="loeschung_spot", schluessel=str(sp.id)).first() is not None


def test_b3_spotnotizen_nicht_bei_netzort_aus(client, fed, monkeypatch):
    """Spot-Beschreibungen (Spot-Name + Lage) gehen nicht hinaus, wenn der Verfasser oder der Knoten Ort sperrt."""
    from app import models
    from app.federation import stufe1
    db = fed["db"]
    _knoten(monkeypatch)
    sp = _spot(db, "B3 Notizsee")
    uid, _ = _konto(client, "b3n@example.org", "BDreiNotiz")
    _ja(db, uid)
    db.add(models.SpotNote(spot_id=sp.id, user_id=uid, text="Steg rechts"))
    db.commit()
    k = f"{sp.id}:{_fk(uid)}"
    assert k in stufe1.spotnotizen_stand(db)
    _setze(db, uid, netz_privat={"ort": False})
    assert k not in stufe1.spotnotizen_stand(db)
    _setze(db, uid, netz_privat={})
    _knoten(monkeypatch, ort=False)
    assert k not in stufe1.spotnotizen_stand(db)


# ------------------------------------------------------------------ B3 Heatmap
def test_b3_heatmap_netzort_sportart_und_knoten(client, fed, monkeypatch):
    """Heatmap fuers Netz: ohne Fahrer mit Netz-„Ort aus", nur Sportarten aus `raus`; Knoten mit Ort aus -> leere,
    gueltig signierte Datei (auch am Endpunkt sofort)."""
    import numpy as np
    from app import heatmap
    from app.federation import heatmap_netz, sportarten
    db = fed["db"]
    _knoten(monkeypatch)
    a, _ = _konto(client, "b3h-a@example.org", "BDreiHa")
    o, _ = _konto(client, "b3h-o@example.org", "BDreiHo")
    _setze(db, o, netz_privat={"ort": False})
    sa, so = _alt(db, a, "b3h-a1"), _alt(db, o, "b3h-o1")
    drin, _ = heatmap_netz._netz_sids()
    assert sa.id in drin and so.id not in drin                  # ohne Fix: beide drin
    jetzt = datetime.now(timezone.utc)
    zelle = heatmap._packen(np.array([1000], dtype=np.int64), np.array([2000], dtype=np.int64))
    cache = {sa.id: ("fp", zelle, jetzt, np.zeros(0, dtype=np.int64), "pumpfoil"),
             so.id: ("fp", zelle, jetzt, np.zeros(0, dtype=np.int64), "pumpfoil")}
    heatmap_netz.eigene_speichern(cache, jetzt, heatmap._aggregieren)
    with np.load(heatmap_netz.eigen_datei()) as d:
        assert int(d["n_all"][0]) == 1                          # nur a
    monkeypatch.setattr(sportarten, "lesen", lambda db: {"raus": ["wingfoil"], "rein": None})
    heatmap_netz.eigene_speichern(cache, jetzt, heatmap._aggregieren)
    with np.load(heatmap_netz.eigen_datei()) as d:
        assert int(d["n_all"][0]) == 0                          # Sportart nicht im Netz
    monkeypatch.setattr(sportarten, "lesen", lambda db: {"raus": None, "rein": None})
    heatmap_netz.eigene_speichern(cache, jetzt, heatmap._aggregieren)
    # Knoten sperrt Ort: der Endpunkt liefert sofort eine leere Datei mit gueltigem Beleg
    _knoten(monkeypatch, ort=False)
    from fed_hilfe import _signiert
    r = client.get("/fed/v1/heatmap", headers=_signiert(fed["key"], "GET", "/fed/v1/heatmap"))
    assert r.status_code == 200
    import io
    with np.load(io.BytesIO(r.content)) as d:
        assert heatmap_netz.LEER_MARKE in d.files and int(d["n_all"][0]) == 0
        assert not any(len(d[k]) for k in d.files if k.endswith("_k"))
    from app.federation import stufe1, konfig
    inhalt = stufe1.beleg_pruefen(json.loads(r.headers["Fed-Heatmap-Beleg"]), konfig.oeffentlich_b64())
    import hashlib
    assert inhalt and inhalt["sha256"] == hashlib.sha256(r.content).hexdigest()
    # und das taegliche Rechnen schreibt bei Ort aus auch nur die leere Datei
    heatmap_netz.eigene_speichern(cache, jetzt, heatmap._aggregieren)
    with np.load(heatmap_netz.eigen_datei()) as d:
        assert heatmap_netz.LEER_MARKE in d.files


# ------------------------------------------------------------------ B3 gruene Spots + Summen
def test_heatmap_ohne_testfahrer_und_ohne_gps_false(ohne_ja_echt, client, fed, monkeypatch):
    """04.12.2026: Testfahrer (hidden) zaehlen nirgends mit, auch nicht in den Netz-Zellen; Sessions mit gps=false
    (Upload-Nennung oder Ersatzzeichnung) geben nichts von der Spur ins Netz, also auch keine Heatmap-Zelle."""
    from app import models
    from app.federation import ersatzbild, heatmap_netz, nennung
    db = fed["db"]
    _knoten(monkeypatch)
    a, _ = _konto(client, "hm-a@example.org", "HmA")
    t, _ = _konto(client, "hm-t@example.org", "HmT")
    _ja(db, a)
    _ja(db, t)
    db.get(models.User, t).hidden = True
    db.commit()
    sa, sg, se, st = (_alt(db, a, "hm-a1"), _alt(db, a, "hm-a2"), _alt(db, a, "hm-a3"), _alt(db, t, "hm-t1"))
    nennung.setzen(db, sg.id, gps=False)
    db.add(ersatzbild.FedSessionErsatzbild(session_id=se.id, datei="x.webp", gps=False))
    db.commit()
    try:
        drin, _ = heatmap_netz._netz_sids()
        assert sa.id in drin
        assert sg.id not in drin and se.id not in drin          # gps=false
        assert st.id not in drin                                # Testfahrer
    finally:
        db.query(ersatzbild.FedSessionErsatzbild).filter_by(session_id=se.id).delete()
        db.query(nennung.FedSessionNennung).filter_by(session_id=sg.id).delete()
        db.get(models.User, t).hidden = False
        db.commit()


def test_b3_gruene_spots_und_zahlen(ohne_ja_echt, client, fed, monkeypatch):
    """Gruene Spots fuers Netz (/fed/v1/live, zahlen): Schwelle und „gerade aktiv" nur aus Fahrern mit Ja und Netz-Ort,
    aktiv nur mit genauer Startzeit; Knoten mit Ort aus -> keine. zahlen „spots" ebenso aus spots_stand."""
    from app import models
    from app.api import devices
    from app.federation import bestenlisten, zahlen
    db = fed["db"]
    _knoten(monkeypatch)
    sp = _spot(db, "B3 Gruensee", 46.9, 8.1)
    leise = _spot(db, "B3 Leisesee", 46.5, 7.5)
    ids = []
    for i in range(4):
        uid, _ = _konto(client, f"b3g-{i}@example.org", f"BDreiGruen{i}")
        _ja(db, uid)
        _am_spot(db, uid, f"b3g-{i}", sp)
        ids.append(uid)
    o, _ = _konto(client, "b3g-ort@example.org", "BDreiGruenOrt")
    _ja(db, o, netz_privat={"ort": False})
    _am_spot(db, o, "b3g-o", leise)
    monkeypatch.setattr(devices, "_aktive_nutzer", lambda db: {ids[0]})
    monkeypatch.setattr(devices, "_spot_des_nutzers", lambda db, uid, spots: sp.id)

    def gruen():
        bestenlisten._GRUEN_CACHE.update(t=0.0, wert=None)
        return bestenlisten.eigene_gruene_spots(db)
    assert gruen() == [[round(sp.lat, 5), round(sp.lon, 5)]]
    # ein Fahrer nimmt den Ort aus dem Netz -> nur noch 3 von 4 zaehlen -> nicht gruen (lokal weiter gruen)
    _setze(db, ids[3], netz_privat={"ort": False})
    assert gruen() == []
    _setze(db, ids[3], netz_privat={"ort": True})
    # ohne Ja zaehlt er auch nicht
    _setze(db, ids[2], fed_global=False)
    assert gruen() == []
    _setze(db, ids[2], fed_global=True)
    # der gerade Aktive teilt die Startzeit nicht -> kein Live-Signal
    _setze(db, ids[0], netz_privat={"uhrzeit": False})
    assert gruen() == []
    _setze(db, ids[0], netz_privat={})
    assert gruen() != []
    _knoten(monkeypatch, ort=False)
    assert gruen() == []
    # zahlen: Spot-Lagen nur netztauglich (der Spot von o fehlt), Knoten-Sperre -> keine
    _knoten(monkeypatch)
    lagen = zahlen._eigene_summen(db)["spots"]
    assert [round(sp.lat, 3), round(sp.lon, 3)] in lagen and [round(leise.lat, 3), round(leise.lon, 3)] not in lagen
    _knoten(monkeypatch, ort=False)
    bestenlisten._GRUEN_CACHE.update(t=0.0, wert=None)
    s = zahlen._eigene_summen(db)
    assert s["spots"] == [] and s["gruen"] == []
    assert db.get(models.User, o) is not None


# ------------------------------------------------------------------ B8 Namens-Hashes
def test_b8_namens_hashes_nur_mit_ja(ohne_ja_echt, client, fed):
    """Namens-Hashes gehen nur fuer Fahrer mit Ja ins Netz (nie unter 16)."""
    from app import models
    from app.federation import namen, stufe1
    db = fed["db"]
    a, _ = _konto(client, "b8-ja@example.org", "BAchtJa")
    n, _ = _konto(client, "b8-nein@example.org", "BAchtNein")
    j, _ = _konto(client, "b8-jung@example.org", "BAchtJung")
    _ja(db, a)
    _ja(db, j)
    db.get(models.User, j).age_bracket = "under13"
    db.commit()
    st = stufe1.namen_stand(db)
    assert st[_fk(a)] == {"h": namen.name_hash("BAchtJa")}
    assert _fk(n) not in st and _fk(j) not in st


# ------------------------------------------------------------------ B7 Live-Profilseite
def test_b7_live_profilseite_stufe2_netzweit_und_netzprivat(ohne_ja_echt, client, fed, monkeypatch):
    """heimat_seite: geht mit „Stufe 2 netzweit" (nicht mehr mit Freigabe je Partner), nie ohne Ja (auch nicht fuer
    Freunde); Netz-„Ort aus" -> kein Heimspot, keine Spot-Beschreibungen; „Startzeit aus" -> Zeiten auf die volle Stunde."""
    from fastapi import HTTPException
    from app import models
    from app.federation import foiler
    from app.federation.modelle import FedFreigabe
    db, p = fed["db"], fed["partner"]
    _knoten(monkeypatch)
    p.stufe_max = 2
    db.commit()
    uid, _ = _konto(client, "b7-live@example.org", "BSiebenLive")
    sp = _spot(db, "B7 Heimsee")
    db.add(models.SpotNote(spot_id=sp.id, user_id=uid, text="Einstieg links"))
    db.commit()
    _setze(db, uid, homespot="B7 Heimsee")
    _am_spot(db, uid, "b7-1", sp)
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))         # Altbestand: zaehlt nicht mehr
    db.commit()
    with pytest.raises(HTTPException):
        foiler.heimat_seite(db, p, uid)
    _ja(db, uid, fed_details_netzweit=True)
    r = foiler.heimat_seite(db, p, uid)
    assert r["homespot"] == "B7 Heimsee" and r["spot_notizen"] == ["B7 Heimsee"]
    # Netz-Ort aus (Fahrer)
    _setze(db, uid, netz_privat={"ort": False})
    r = foiler.heimat_seite(db, p, uid)
    assert "homespot" not in r and r["spot_notizen"] == []
    # Knoten-Sperre Ort wirkt ebenso
    _setze(db, uid, netz_privat={})
    _knoten(monkeypatch, ort=False)
    r = foiler.heimat_seite(db, p, uid)
    assert "homespot" not in r and r["spot_notizen"] == []
    _knoten(monkeypatch)
    # Startzeit aus: Zeiten der Rekorde/Medien nur auf die volle Stunde
    u = _setze(db, uid, netz_privat={"uhrzeit": False})
    out = foiler._netz_privat_anwenden({"rekorde": {"d": {"value": 1, "started_at": "2026-11-30T10:37:12+00:00"}},
                                        "medien": [{"started_at": "2026-11-30T10:37:12+00:00"}], "homespot": "X"}, u)
    assert out["rekorde"]["d"]["started_at"] == "2026-11-30T10:00:00+00:00"
    assert out["medien"][0]["started_at"] == "2026-11-30T10:00:00+00:00" and out["homespot"] == "X"
    # ohne Stufe 2 netzweit kein Zugang mehr; ohne Ja auch nicht fuer einen bestaetigten Freund
    _setze(db, uid, fed_details_netzweit=False, netz_privat={})
    with pytest.raises(HTTPException):
        foiler.heimat_seite(db, p, uid)
    from app.federation import anmeldung
    s = anmeldung.schatten_konto(db, p, "77", "Fernfreund", None, None)
    db.flush()
    lo, hi = sorted((uid, s.id))
    db.add(models.Friendship(user_lo=lo, user_hi=hi, requester_id=uid, status="accepted",
                             created_at=datetime.now(timezone.utc)))
    db.commit()
    assert foiler.heimat_seite(db, p, uid, betrachter="77").get("freund") is True
    _setze(db, uid, fed_global=False)
    with pytest.raises(HTTPException):
        foiler.heimat_seite(db, p, uid, betrachter="77")


# ------------------------------------------------------------------ B7 Freundes-Live-Spot
def test_b7_live_spot_stufe2_netzweit_und_netzprivat(ohne_ja_echt, client, fed, monkeypatch):
    """live_senden: braucht „Stufe 2 netzweit" (Alt-Freigabe je Partner zaehlt nicht); Netz-„Ort aus" -> ohne Spot/Lage,
    „Startzeit aus" -> gar kein Live-Eintrag; Knoten-Sperren ebenso."""
    from app import freunde, models
    from app.api import devices
    from app.federation import anmeldung, freunde_netz, signatur
    from app.federation.modelle import FedFreigabe, FedFreundAus, FedFreundLive
    db, p = fed["db"], fed["partner"]
    _knoten(monkeypatch)
    p.stufe_max = 2
    db.commit()
    uid, _ = _konto(client, "b7l-hier@example.org", "BSiebenLiveSpot")
    s = anmeldung.schatten_konto(db, p, "78", "Fernfreundin", None, None)
    db.flush()
    lo, hi = sorted((uid, s.id))
    db.add(models.Friendship(user_lo=lo, user_hi=hi, requester_id=uid, status="accepted",
                             created_at=datetime.now(timezone.utc)))
    db.add(FedFreundLive(user_id=uid, freund_id=s.id))
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))
    db.commit()
    sp = _spot(db, "B7 Livesee", 47.1, 9.1)
    monkeypatch.setattr(devices, "_aktive_nutzer", lambda db: {uid})
    monkeypatch.setattr(freunde, "_spot_fuer_freunde", lambda db, u, spots: sp.id)
    gesendet = []

    class _R:
        status_code = 200
    monkeypatch.setattr(signatur, "anfrage",
                        lambda partner, m, pfad, body=None, timeout=20: (gesendet.append((pfad, json.loads(body))), _R())[1])

    def live():
        gesendet.clear()
        db.query(FedFreundAus).filter(FedFreundAus.schluessel.like("live:%")).delete(synchronize_session=False)
        db.commit()
        freunde_netz.live_senden(db, freunde_netz._schatten(db), {p.id: p})
        return [e for pf, b in gesendet if pf == "/fed/v1/freunde-live" for e in b["aktiv"]]
    assert live() == []                                       # nur Alt-Freigabe je Partner: nichts (B7)
    _ja(db, uid, fed_details_netzweit=True)
    e = live()
    assert e and e[0]["spot"]["name"] == "B7 Livesee" and e[0]["freunde"] == ["78"]
    _setze(db, uid, netz_privat={"ort": False})
    e = live()
    assert e and e[0]["spot"] is None                         # ohne Fix: Spot + Lage
    _setze(db, uid, netz_privat={"uhrzeit": False})
    assert live() == []                                       # Live verraet die genaue Zeit
    _setze(db, uid, netz_privat={})
    _knoten(monkeypatch, ort=False)
    e = live()
    assert e and e[0]["spot"] is None
    _knoten(monkeypatch, uhrzeit=False)
    assert live() == []


# ------------------------------------------------------------------ B13 Blockieren / Sperrliste
def _fremdes_anlegen(db, client, p, tag):
    """Gast-Konto eines Fahrers von p mit DM, Kommentar, Like, Freundschaft, Live, Zwischenlager, Bildkopie."""
    from app import models
    from app.config import get_settings
    from app.federation import anmeldung
    from app.federation.modelle import FedFreundLive, FedFreundLiveEin, FedFremdNutzer, FedZwischenlager
    uid, _ = _konto(client, f"b13-{tag}@example.org", f"BDreizehn{tag}")
    s = _alt(db, uid, f"b13-{tag}-s")
    g = anmeldung.schatten_konto(db, p, f"9{tag}", f"Gast{tag}", None, None)
    db.flush()
    bild = get_settings().media_dir / "fed-avatare" / f"b13{tag}.webp"
    bild.parent.mkdir(parents=True, exist_ok=True)
    bild.write_bytes(b"x")
    db.query(FedFremdNutzer).filter_by(user_id=g.id).update({"avatar_url": f"/media/fed-avatare/b13{tag}.webp"})
    a, b = sorted((uid, g.id))
    db.add_all([
        models.ChatMessage(scope=f"dm:{a}-{b}", user_id=uid, text="hallo"),
        models.ChatMessage(scope=f"dm:{a}-{b}", user_id=g.id, text="hi"),
        models.ChatMessage(scope=f"session:{s.id}", user_id=g.id, text="schoen"),
        models.SessionLike(session_id=s.id, user_id=g.id),
        models.Friendship(user_lo=a, user_hi=b, requester_id=g.id, status="accepted", created_at=datetime.now(timezone.utc)),
        FedFreundLive(user_id=uid, freund_id=g.id),
        FedFreundLiveEin(partner_id=p.id, remote_user=f"9{tag}", freund_id=uid),
        FedZwischenlager(partner_id=p.id, session_uuid=f"zw{tag}", remote_user=f"9{tag}", remote_device="1",
                         start_json="{}"),
    ])
    db.commit()
    lager = get_settings().data_dir / "fed-zwischenlager" / str(p.id) / f"zw{tag}"
    lager.mkdir(parents=True, exist_ok=True)
    (lager / "start.json").write_text("{}")
    return uid, s, g.id, bild, lager, (a, b)


def _nichts_mehr_da(db, p, uid, s, gid, bild, lager, dm):
    from app import models
    from app.federation.modelle import FedFreundLive, FedFreundLiveEin, FedFremdNutzer, FedZwischenlager
    db.expire_all()
    assert db.get(models.User, gid) is None                                        # Gast-Konto weg
    assert db.get(models.User, uid) is not None                                    # unser Fahrer bleibt
    assert db.query(FedFremdNutzer).filter_by(partner_id=p.id).count() == 0
    assert db.query(models.ChatMessage).filter_by(scope=f"dm:{dm[0]}-{dm[1]}").count() == 0      # ganzer DM-Raum
    assert db.query(models.ChatMessage).filter_by(scope=f"session:{s.id}", user_id=gid).count() == 0
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 0
    assert db.query(models.Friendship).filter(models.Friendship.user_lo.in_(dm), models.Friendship.user_hi.in_(dm)).count() == 0
    assert db.query(FedFreundLive).filter_by(freund_id=gid).count() == 0
    assert db.query(FedFreundLiveEin).filter_by(partner_id=p.id).count() == 0
    assert db.query(FedZwischenlager).filter_by(partner_id=p.id).count() == 0
    assert not lager.exists() and not bild.exists()


def test_b13_blockieren_loescht_gaeste_dms_freunde_lager_bilder(client, fed):
    """Blockieren (Admin › Partner) loescht Gast-/Schattenkonten samt DMs, Kommentaren/Likes, Freundschaften, Live,
    Zwischenlager und Bildkopien. Ein Konto mit echter E-Mail (uebernommen) bleibt; der Zwilling-Eintrag behaelt seine."""
    from app import models
    from app.federation import anmeldung
    from app.federation.modelle import FedFremdNutzer, FedPartner
    db, p = fed["db"], fed["partner"]
    admin, ha = _konto(client, "b13-admin@example.org", "BDreizehnAdmin")
    db.get(models.User, admin).is_admin = True
    db.commit()
    uid, s, gid, bild, lager, dm = _fremdes_anlegen(db, client, p, "1")
    # Konto mit echter E-Mail, das (Altbestand) noch an p haengt -> bleibt, nur die Verbindung geht
    echt, _ = _konto(client, "b13-echt@example.org", "BDreizehnEcht")
    db.add(FedFremdNutzer(partner_id=p.id, remote_id="echt", user_id=echt))
    # Zwilling/Vertreter von p mit eigenem Gast -> bleibt
    z = FedPartner(instanz="zwilling.test", basis_url="https://zwilling.test", schluessel=p.schluessel, vertritt_id=p.id,
                   aktiv=True)
    db.add(z)
    db.commit()
    zg = anmeldung.schatten_konto(db, z, "5", "Zwillingsgast", None, None)
    db.commit()
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=ha, json={"aktiv": False})
    assert r.status_code == 200
    _nichts_mehr_da(db, p, uid, s, gid, bild, lager, dm)
    assert db.get(models.User, echt) is not None
    assert db.get(models.User, zg.id) is not None and db.query(FedFremdNutzer).filter_by(partner_id=z.id).count() == 1


def test_b13_sperrliste_loescht_wie_blockieren(client, fed, monkeypatch):
    """Steht p auf der Sperrliste der signierten Serverliste, wird er nicht nur deaktiviert: seine Daten hier gehen wie
    beim Blockieren. Altbestand (frueher nur deaktiviert) wird einmal abgeraeumt."""
    from app.federation import serverliste
    db, p = fed["db"], fed["partner"]
    uid, s, gid, bild, lager, dm = _fremdes_anlegen(db, client, p, "2")
    liste = {"v": 9, "server": [], "gesperrt": [{"id": PARTNER, "grund": "Test"}]}
    monkeypatch.setattr(serverliste, "aktuell", lambda: liste)
    serverliste.anwenden(db)
    db.refresh(p)
    assert p.aktiv is False and p.gesperrt_liste_at is not None
    _nichts_mehr_da(db, p, uid, s, gid, bild, lager, dm)
    # Altbestand: schon gesperrt, aber noch Daten da -> beim naechsten Takt weg
    uid, s, gid, bild, lager, dm = _fremdes_anlegen(db, client, p, "3")
    serverliste.anwenden(db)
    _nichts_mehr_da(db, p, uid, s, gid, bild, lager, dm)


# ------------------------------------------------------------------ B14 Hot Swap gleicher Betreiber
def test_b14_hotswap_nur_bei_gleichem_betreiber_laut_serverliste(client, fed, monkeypatch):
    """Stehen beide Knoten in der signierten Serverliste, muss der Betreiber gleich sein: sonst kein „eigener
    Betreiber" (409), keine wirksame Stufe 5, und ein schon gesetzter Haken faellt beim naechsten Takt weg."""
    from app import models
    from app.federation import hotswap, serverliste
    db, p = fed["db"], fed["partner"]
    admin, ha = _konto(client, "b14-admin@example.org", "BVierzehnAdmin")
    db.get(models.User, admin).is_admin = True
    db.commit()
    liste = {"v": 3, "gesperrt": [], "server": [{"id": "hier.test", "key": "x", "betreiber": "Betreiber A"},
                                                 {"id": PARTNER, "key": p.schluessel, "betreiber": "Betreiber B"}]}
    monkeypatch.setattr(serverliste, "aktuell", lambda: liste)
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=ha, json={"eigener_betreiber": True})
    assert r.status_code == 409
    # ein schon gesetzter Haken (Selbstauskunft von frueher) wirkt nicht und faellt im Takt weg
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = True, "original", "ersatz"
    db.commit()
    assert hotswap.wirksam(p) is None
    serverliste.anwenden(db)
    db.commit()
    db.refresh(p)
    assert p.eigener_betreiber is False
    # gleicher Betreiber (Gross/Klein, Leerraum egal) -> erlaubt und wirksam
    liste["server"][1]["betreiber"] = "  betreiber   a "
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=ha, json={"eigener_betreiber": True})
    assert r.status_code == 200
    db.refresh(p)
    assert p.eigener_betreiber is True and hotswap.wirksam(p) == "original"
    # nur einer gelistet -> Selbstauskunft gilt weiter (abwaertskompatibel)
    liste["server"] = liste["server"][:1]
    assert serverliste.gleicher_betreiber_moeglich("hier.test", PARTNER) and hotswap.wirksam(p) == "original"
