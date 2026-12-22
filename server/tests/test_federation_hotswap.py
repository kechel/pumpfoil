"""Stufe 5 Hot Swap (01.12.2026, hotswap.py): Rollen, Zugriff nur fuer den wirksamen Ersatz, Pfade, Dateiliste."""
import json

from fed_hilfe import PARTNER, _signiert, fed  # noqa: F401


class _P:
    def __init__(self, eigen=None, gegen=None, eb=True, aktiv=True):
        self.rolle5, self.rolle5_gegen, self.eigener_betreiber, self.aktiv = eigen, gegen, eb, aktiv


def test_rollen_nur_wirksam_wenn_beide_passend():
    from app.federation import hotswap as h
    assert h.wirksam(_P("original", "ersatz")) == "original"
    assert h.wirksam(_P("ersatz", "original")) == "ersatz"
    assert h.wirksam(_P("original", "original")) is None and h.zustand(_P("original", "original")) == "passt_nicht"
    assert h.wirksam(_P("original", None)) is None and h.zustand(_P("original", None)) == "wartet"
    assert h.wirksam(_P("original", "ersatz", eb=False)) is None          # nur gleicher Betreiber
    assert h.wirksam(_P("original", "ersatz", aktiv=False)) is None
    assert h.rolle("Ersatz") == "ersatz" and h.rolle("gegenseitig") is None


def _get(client, fed, pfad):
    return client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))


def test_endpunkte_nur_fuer_den_wirksamen_ersatz(client, fed, tmp_path, monkeypatch):
    from app.federation import hotswap as h
    db, p = fed["db"], fed["partner"]
    monkeypatch.setattr(h, "SPOOL", tmp_path)
    (tmp_path / "wal").mkdir()
    (tmp_path / "wal" / "000000010000000000000003").write_bytes(b"w" * 10)
    (tmp_path / "wal" / "boese.sh").write_bytes(b"x")
    assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 403          # nichts eingetragen
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = True, "original", "original"
    db.commit()
    assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 403          # passt nicht
    p.rolle5_gegen = "ersatz"
    db.commit()
    r = _get(client, fed, "/fed/v1/hotswap/stand")
    assert r.status_code == 200 and r.json()["wal"] == ["000000010000000000000003"] and r.json()["basis"] is None
    assert _get(client, fed, "/fed/v1/hotswap/wal/000000010000000000000003").content == b"w" * 10
    assert _get(client, fed, "/fed/v1/hotswap/wal/boese.sh").status_code == 404
    assert _get(client, fed, "/fed/v1/hotswap/datei?pfad=data/../server/.env").status_code == 404
    assert _get(client, fed, "/fed/v1/hotswap/datei?pfad=/etc/passwd").status_code == 404
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = False, None, None
    db.commit()


def test_dateiliste_und_sichere_pfade(fed, tmp_path, monkeypatch):
    from app.federation import hotswap as h
    d, m = tmp_path / "data", tmp_path / "media"
    (d / "sessions" / "a").mkdir(parents=True)
    m.mkdir()
    (d / "sessions" / "a" / "x.fit").write_bytes(b"1")
    (d / "z.tmp").write_bytes(b"t")
    (m / "bild.webp").write_bytes(b"22")
    monkeypatch.setattr(h, "_wurzeln", lambda: {"data": d, "media": m})
    alle = h.dateien(-1, "")
    assert [x[0] for x in alle["dateien"]] == ["data/sessions/a/x.fit", "media/bild.webp"] and alle["weiter"] is None
    seite = h.dateien(-1, "", n=1)
    assert [x[0] for x in seite["dateien"]] == ["data/sessions/a/x.fit"] and seite["weiter"] == "data/sessions/a/x.fit"
    assert [x[0] for x in h.dateien(-1, seite["weiter"])["dateien"]] == ["media/bild.webp"]
    assert h._sicher("data/sessions/a/x.fit")[1] == (d / "sessions" / "a" / "x.fit").resolve()
    for boese in ("data/../x", "../data/x", "/data/x", "server/.env", "data/", "data\\x"):
        assert h._sicher(boese) is None, boese
    assert h._lokal(tmp_path, "media/../../x") is None and h._lokal(tmp_path, "data/a/b") == tmp_path / "data" / "a" / "b"


def test_rolle_aus_netz_gelernt_und_nur_dem_frager_genannt(client, fed):
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    p.eigener_betreiber, p.rolle5 = True, "original"
    db.add(FedPartner(instanz="dritte5.test", basis_url="https://dritte5.test", schluessel=p.schluessel, aktiv=True,
                      eigener_betreiber=True, rolle5="ersatz"))
    db.commit()
    r = _get(client, fed, "/fed/v1/netz").json()
    e = {x["instanz"]: x for x in r["partner"]}
    assert e[PARTNER]["rolle5"] == "original" and "rolle5" not in e["dritte5.test"]
    db.query(FedPartner).filter_by(instanz="dritte5.test").delete()
    p.eigener_betreiber, p.rolle5 = False, None
    db.commit()


def test_admin_setzt_rolle(client, fed):
    from app import models
    from app.api import deps as A
    db = fed["db"]
    admin = db.query(models.User).filter_by(is_admin=True).first()
    if admin is None:
        admin = models.User(email="hs-admin@test.local", display_name="hsadm", is_admin=True, password_hash="x")
        db.add(admin)
        db.commit()
    client.app.dependency_overrides[A.current_admin] = lambda: admin
    try:
        assert client.patch(f"/api/fed/partner/{PARTNER}", json={"rolle5": "gegenseitig"}).status_code == 400
        assert client.patch(f"/api/fed/partner/{PARTNER}", json={"rolle5": "ersatz"}).status_code == 200
        z = next(x for x in client.get("/api/fed/status").json()["partner"] if x["instanz"] == PARTNER)
        assert z["rolle5"] == "ersatz"
        assert client.post("/api/fed/hotswap/uebernehmen", json={"instanz": PARTNER, "bestaetigung": "falsch"}).status_code == 400
        assert client.post("/api/fed/hotswap/uebernehmen", json={"instanz": PARTNER, "bestaetigung": PARTNER}).status_code == 409
        assert client.patch(f"/api/fed/partner/{PARTNER}", json={"rolle5": None}).status_code == 200
    finally:
        client.app.dependency_overrides.pop(A.current_admin, None)
    assert json.dumps({}) == "{}"


def test_uhr_bekommt_ersatz_server_nur_mit_fb_und_passender_stufe(client, fed):
    """01.12.2026: /api/devices/config liefert `fb` (Ersatz-Server fuer Uploads) nur, wenn die Uhr mit fb=1 fragt —
    Stufe 5 immer, Stufe 4 nur nach Freigabe des Fahrers, sonst nichts."""
    import secrets
    from app import models
    from app.security import token_hash
    from app.federation.modelle import FedFreigabe
    from fed_hilfe import _konto
    db, p = fed["db"], fed["partner"]
    uid, _h = _konto(client, "fb-uhr@example.org", "FbUhr")
    roh = secrets.token_urlsafe(24)
    db.add(models.DeviceToken(token=token_hash(roh), user_id=uid, label="Testuhr", platform="garmin"))
    p.basis_url = "https://partner.test"
    db.commit()
    kopf = {"X-Device-Token": roh}
    cfg = lambda q="": client.get("/api/devices/config" + q, headers=kopf).json()  # noqa: E731
    assert "fb" not in cfg("?fb=1")                                   # Partner mit Stufe < 4, keine Freigabe
    p.stufe_max = 4
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=4))
    db.commit()
    c = cfg("?fb=1")
    assert c["fb"]["u"] == ["https://partner.test/api/fed/ausweich"] and c["fb"]["c"] == ["https://partner.test/api/health"]
    assert c["fb"]["k"] == "X-Fed-Ausweis" and c["fb"]["v"].count(".") == 2
    assert "fb" not in cfg() and "fb" not in cfg("?fb=1&min=1")       # alte Apps / Garmin-Minimal: nichts Neues
    db.query(FedFreigabe).filter_by(user_id=uid).delete()
    p.eigener_betreiber = True                                        # Stufe 5: immer, ohne Freigabe
    db.commit()
    assert cfg("?fb=1")["fb"]["u"] == ["https://partner.test/api/fed/ausweich"]
    p.eigener_betreiber, p.stufe_max = False, 2
    db.commit()


def test_ersatz_nimmt_fortsetzung_ohne_start_an(client, fed, monkeypatch):
    """01.12.2026: faellt die Heimat mitten im Upload aus, schickt die App den naechsten Chunk direkt an den Ersatz —
    ohne Start. Der Ersatz legt eine Fortsetzung an (statt 404)."""
    from app.federation import ausweich
    from app.federation.modelle import FedZwischenlager
    db, p = fed["db"], fed["partner"]
    c = {"uid": "77", "sub": "5", "_tok": "tok"}
    z = ausweich._lager(db, p, c, "fortsetzung-1")
    st = json.loads(z.start_json)
    assert st[ausweich.FORTSETZUNG] is True and st["session_uuid"] == "fortsetzung-1" and st[ausweich.AUSWEIS_FELD] == "tok"
    assert ausweich._lager(db, p, c, "fortsetzung-1").id == z.id                    # zweiter Chunk: dieselbe
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        ausweich._lager(db, p, {**c, "uid": "78"}, "fortsetzung-1")                 # gehoert jemand anderem
    db.query(FedZwischenlager).filter_by(session_uuid="fortsetzung-1").delete()
    db.commit()


def test_ersatz_status_fuer_neuanfang(fed):
    """Garmin fragt vor jedem Versuch den Stand ab: beim Ersatz unbekannt -> none (Neuanfang mit Start), nach dem
    Abschluss -> complete (Uhr darf aufraeumen)."""
    from app.federation import ausweich
    from app.federation.modelle import FedZwischenlager
    db, p = fed["db"], fed["partner"]
    c = {"uid": "77", "sub": "5", "_tok": "tok"}
    assert ausweich.status(db, p, c, "neu-1")["status"] == "none"
    ausweich.start(db, p, c, {"session_uuid": "neu-1", "started_at": "2026-12-01T10:00:00Z"})
    assert ausweich.status(db, p, c, "neu-1")["status"] == "recording"
    assert ausweich.status(db, p, {**c, "uid": "78"}, "neu-1")["status"] == "none"
    ausweich.abschluss(db, p, c, "neu-1", {"ended_at": "2026-12-01T11:00:00Z", "total_chunks": 1})
    assert ausweich.status(db, p, c, "neu-1")["status"] == "complete"
    db.query(FedZwischenlager).filter_by(session_uuid="neu-1").delete()
    db.commit()


def test_lesende_kopie_adressen_und_durchreichen(client, fed, monkeypatch):
    """Lesende Kopie (01.12.2026): Original nennt nur https-Adressen wirksamer Ersatz-Server; der Ersatz reicht nur
    /ersatz-lesen/api|media/… an 127.0.0.1:8091 durch — und nur, solange er wirksamer Ersatz ist."""
    import httpx
    from app import nurlesen
    from app.federation import hotswap as h, lesende_kopie as lk
    db, p = fed["db"], fed["partner"]
    alt = p.basis_url
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen, p.basis_url = True, "original", "ersatz", "https://ersatz.example"
    db.commit()
    assert h.lesende_kopien(db) == ["https://ersatz.example/ersatz-lesen"]
    monkeypatch.setattr(nurlesen, "_LISTE", {"t": 0.0, "wert": []})
    assert nurlesen.QUELLE is lk._quelle
    r = client.get("/api/ersatz-lesen")
    assert r.json()["lesen"] == ["https://ersatz.example/ersatz-lesen"]
    assert "https://ersatz.example" in r.headers["Content-Security-Policy"]
    # wir sind Original, nicht Ersatz -> kein Durchreichen
    monkeypatch.setattr(lk, "_ERSATZ", {"t": 0.0, "ja": False})
    assert client.get("/ersatz-lesen/api/health").status_code == 404
    p.rolle5, p.rolle5_gegen = "ersatz", "original"
    db.commit()
    monkeypatch.setattr(lk, "_ERSATZ", {"t": 0.0, "ja": False})
    gesehen = {}

    def antwort(req: httpx.Request):
        gesehen.update(pfad=req.url.raw_path.decode(), auth=req.headers.get("authorization"),
                       xff=req.headers.get("x-forwarded-for"), cookie=req.headers.get("cookie"))
        return httpx.Response(200, stream=httpx.ByteStream(b'{"ok": true}'),
                              headers={"X-Nur-Lesen": "2026-12-01T10:00:00+00:00", "Content-Type": "application/json"})
    monkeypatch.setattr(lk, "_client", httpx.AsyncClient(base_url=h.NURLESEN_URL, transport=httpx.MockTransport(antwort)))
    r = client.get("/ersatz-lesen/api/sessions/5?x=1", headers={"Authorization": "Bearer t", "Cookie": "a=b"})
    assert r.status_code == 200 and r.json() == {"ok": True} and r.headers["X-Nur-Lesen"].startswith("2026-12-01")
    assert gesehen["pfad"] == "/api/sessions/5?x=1" and gesehen["auth"] == "Bearer t" and gesehen["cookie"] is None
    assert gesehen["xff"]
    assert client.get("/ersatz-lesen/fed/v1/info").status_code == 404                 # nur api/ und media/
    assert client.get("/ersatz-lesen/media/../server/.env").status_code == 404
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen, p.basis_url = False, None, None, alt
    db.commit()
    monkeypatch.setattr(lk, "_client", None)


# ------------------------------------------------------------------ Review A11 (01.12.2026)
W1, W2, W3 = "000000010000000000000001", "000000010000000000000002", "000000010000000000000003"


class _Helfer:
    """Ersatz fuer hotswap.helfer: protokolliert und spielt die Wirkung auf den Spool (tmp) nach."""
    def __init__(self, spool):
        self.spool, self.aufrufe = spool, []

    def __call__(self, *args, timeout=900):
        self.aufrufe.append(args)
        if args[:2] == ("original-aktiv", "an"):
            (self.spool / "voll").unlink(missing_ok=True)
            (self.spool / "aktiv").write_text("")
        elif args[:2] == ("original-aktiv", "aus"):
            for f in ("aktiv", "voll"):
                (self.spool / f).unlink(missing_ok=True)
            for f in list((self.spool / "wal").iterdir()) + list((self.spool / "basis").iterdir()):
                f.unlink()
        elif args[0] == "wal-weg":
            for f in (self.spool / "wal").iterdir():
                if f.name <= args[1]:
                    f.unlink()
        elif args[0] == "basis-weg":
            for f in (self.spool / "basis").iterdir():
                f.unlink()
        return "{}"

    def hat(self, *args) -> bool:
        return any(a[:len(args)] == args for a in self.aufrufe)


def _original_aufbauen(fed, tmp_path, monkeypatch, zweiter=True):
    from app.federation import hotswap as h
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    spool, daten = tmp_path / "spool", tmp_path / "daten"
    for d in (spool / "wal", spool / "basis", daten):
        d.mkdir(parents=True)
    monkeypatch.setattr(h, "SPOOL", spool)
    monkeypatch.setattr(h, "_original_stand_datei", lambda: daten / ".hotswap-original.json")
    monkeypatch.setattr(h, "_nebendatei", lambda name: daten / f".hotswap-{name}")
    hf = _Helfer(spool)
    monkeypatch.setattr(h, "helfer", hf)
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = True, "original", "ersatz"
    if zweiter:
        db.add(FedPartner(instanz="zweit5.test", basis_url="https://zweit5.test", schluessel=p.schluessel, aktiv=True,
                          eigener_betreiber=True, rolle5="original", rolle5_gegen="ersatz"))
    db.commit()
    return h, hf, spool


def _aufraeumen(fed):
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    db.query(FedPartner).filter_by(instanz="zweit5.test").delete()
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = False, None, None
    db.commit()


def test_a11a_quittung_je_ersatz_wal_und_basis_erst_wenn_alle(client, fed, tmp_path, monkeypatch):
    db = fed["db"]
    h, hf, spool = _original_aufbauen(fed, tmp_path, monkeypatch)
    try:
        h.original_lauf(db)
        k1, k2 = h.stand_original(PARTNER)["kennung"], h.stand_original("zweit5.test")["kennung"]
        assert k1 and k2 and k1 != k2
        for w in (W1, W2, W3):
            (spool / "wal" / w).write_bytes(b"w")
        # signierte Antwort mit Kennung (A11 e: der Ersatz merkt sich daran, dass das Original lief)
        r = _get(client, fed, "/fed/v1/hotswap/stand")
        assert r.status_code == 200 and r.json()["kennung"] == k1 and r.headers.get("Fed-Antwort-Signatur")
        body = json.dumps({"wal_bis": W3, "kennung": k1}).encode()
        pq = "/fed/v1/hotswap/quittung"
        assert client.post(pq, content=body, headers=_signiert(fed["key"], "POST", pq, body)).json()["wal_bis"] == W3
        h.original_lauf(db)
        assert not hf.hat("wal-weg") and len(list((spool / "wal").iterdir())) == 3      # zweiter Ersatz fehlt noch
        assert h.quittung({"wal_bis": W3, "kennung": "veraltet"}, "zweit5.test")["veraltet"]
        h.quittung({"wal_bis": W2}, "zweit5.test")                                       # aeltere Fassung ohne Kennung
        h.original_lauf(db)
        assert hf.hat("wal-weg", W2) and [f.name for f in (spool / "wal").iterdir()] == [W3]
        # Grundkopie: erst weg, wenn beide genau diese quittiert haben
        (spool / "basis" / "base.tar.gz").write_bytes(b"b")
        (spool / "basis" / "base.tar.gz.sha256").write_text("a" * 64)
        h.quittung({"basis_fertig": True, "basis_sha": "a" * 64, "kennung": k1}, PARTNER)
        h.quittung({"basis_fertig": True, "basis_sha": "b" * 64}, "zweit5.test")          # andere Grundkopie
        h.original_lauf(db)
        assert not hf.hat("basis-weg") and (spool / "basis" / "base.tar.gz").exists()
        h.quittung({"basis_fertig": True}, "zweit5.test")                               # ohne sha = die bereitliegende
        h.original_lauf(db)
        assert hf.hat("basis-weg") and not (spool / "basis" / "base.tar.gz").exists()
    finally:
        _aufraeumen(fed)


def test_a11b_rolle_unterbrochen_neue_kennung_und_ersatz_holt_neue_grundkopie(client, fed, tmp_path, monkeypatch):
    import time as _t
    db, p = fed["db"], fed["partner"]
    h, hf, spool = _original_aufbauen(fed, tmp_path, monkeypatch, zweiter=False)
    try:
        h.original_lauf(db)
        k1 = h.stand_original(PARTNER)["kennung"]
        p.rolle5_gegen = None                                  # Rolle weg ...
        db.commit()
        h.original_lauf(db)
        assert hf.hat("original-aktiv", "aus") and h.stand_original(PARTNER)["kennung"] is None
        p.rolle5_gegen = "ersatz"                              # ... und wieder da
        db.commit()
        h.original_lauf(db)
        k2 = h.stand_original(PARTNER)["kennung"]
        assert k2 and k2 != k1
        # Ersatz-Seite: andere Kennung -> eingespielte Kopie verwerfen, neue Grundkopie anfordern
        p.rolle5, p.rolle5_gegen = "ersatz", "original"
        db.commit()
        E = tmp_path / "ersatz"
        (E / "basis").mkdir(parents=True)
        monkeypatch.setattr(h, "ersatz_dir", lambda: E)
        (E / "stand.json").write_text(json.dumps({"eingerichtet": True, "original": PARTNER, "identitaet_at": _t.time(),
                                                  "basis_eingespielt": 1.0, "basis_sha": "x", "wal_bis": W2,
                                                  "original_kennung": k1}))
        monkeypatch.setattr(h, "_stand_holen", lambda q, st: {"kennung": k2, "wal": [], "basis": None, "pausiert": None})
        gesendet = []
        monkeypatch.setattr(h, "_anfrage_json", lambda q, m, pfad, body=None, timeout=60: gesendet.append(pfad) or {})
        h.ersatz_lauf(db)
        st = json.loads((E / "stand.json").read_text())
        assert not st.get("basis_eingespielt") and not st.get("wal_bis") and st["original_kennung"] == k2
        assert "/fed/v1/hotswap/basis-anfordern" in gesendet and st["neu_grund"].startswith("Spool des Originals")
        assert h.status_ersatz()["neu_grund"] == st["neu_grund"]
        # Rolle beim Ersatz selbst weg: eingespielte Kopie gilt nicht mehr
        st.update({"basis_eingespielt": 2.0, "wal_bis": W3})
        (E / "stand.json").write_text(json.dumps(st))
        p.rolle5_gegen = None
        db.commit()
        assert h.ersatz_lauf(db) == {}
        st = json.loads((E / "stand.json").read_text())
        assert not st.get("basis_eingespielt") and st["neu_grund"] == "Rolle nicht mehr wirksam"
    finally:
        _aufraeumen(fed)


def test_a11c_spool_obergrenze_pausiert_statt_pg_wal_voll(client, fed, tmp_path, monkeypatch):
    import pathlib
    db = fed["db"]
    h, hf, spool = _original_aufbauen(fed, tmp_path, monkeypatch, zweiter=False)
    try:
        monkeypatch.setenv("FED_HOTSWAP_SPOOL_MAX_MB", "1")
        assert h.spool_grenze() == 1024 * 1024
        monkeypatch.delenv("FED_HOTSWAP_SPOOL_MAX_MB")
        assert 0 < h.spool_grenze() <= 20 * 1024 ** 3                     # min(20 GB, 20 % der Platte)
        monkeypatch.setenv("FED_HOTSWAP_SPOOL_MAX_MB", "1")
        h.original_lauf(db)
        assert hf.hat("original-vorbereiten") and (spool / "aktiv").exists()
        k1 = h.stand_original(PARTNER)["kennung"]
        (spool / "wal" / W1).write_bytes(b"w" * (2 * 1024 * 1024))
        erg = h.original_lauf(db)
        assert erg["pausiert"] and hf.hat("original-aktiv", "aus") and not (spool / "aktiv").exists()
        s = h.stand_original(PARTNER)
        assert s["pausiert"]["grund"].startswith("WAL-Spool") and s["kennung"] is None
        n = len(hf.aufrufe)
        h.original_lauf(db)                                               # bleibt pausiert, kein „an"
        assert not any(a[:2] == ("original-aktiv", "an") for a in hf.aufrufe[n:])
        h.fortsetzen()
        h.original_lauf(db)
        s = h.stand_original(PARTNER)
        assert (spool / "aktiv").exists() and not s["pausiert"] and s["kennung"] and s["kennung"] != k1
        (spool / "voll").write_text("")                                   # archive_command meldet voll (Takt lief nicht)
        assert h.original_lauf(db)["pausiert"]["grund"].startswith("archive_command")
        # Schutz im archive_command selbst + nur neu laden statt Neustart, wenn archive_mode schon an war
        sh = (pathlib.Path(__file__).resolve().parents[2] / "deploy/federation/hotswap-helfer.sh").read_text()
        assert "test -f $SPOOL/voll ||" in sh and "touch $SPOOL/voll" in sh and "FED_HOTSWAP_SPOOL_MAX_MB" in sh
        assert "systemctl reload postgresql@$PGV-$OCL" in sh
    finally:
        _aufraeumen(fed)


def test_a11d_rolle5_nur_aus_signierter_netz_antwort(client, fed, monkeypatch):
    from app.federation import abgleich, signatur
    db, p = fed["db"], fed["partner"]
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen, p.stufe_gegen_at, p.protokoll = True, "ersatz", None, None, 2

    class _R:
        status_code, text = 200, ""

        def __init__(self, sig):
            self.headers = {"Fed-Antwort-Signatur": "x"} if sig else {}

        def json(self):
            return {"partner": [{"instanz": "hier.test", "stufe": 2, "rolle5": "original"}]}
    db.commit()
    try:
        monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _R(False))
        abgleich._gegen_holen(db, p)                   # unsigniert: seit 06.12.2026 gar nicht (weder Stufe noch Rolle)
        assert p.rolle5_gegen is None and p.stufe_gegen is None
        p.stufe_gegen_at = None
        monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _R(True))
        monkeypatch.setattr(signatur, "antwort_pruefen", lambda q, r: True)
        abgleich._gegen_holen(db, p)
        assert p.rolle5_gegen == "original"
    finally:
        p.eigener_betreiber, p.rolle5, p.rolle5_gegen, p.stufe_gegen, p.protokoll = False, None, None, None, None
        db.commit()


def test_a11e_uebernahme_nur_wenn_original_nicht_mehr_erreichbar(client, fed, tmp_path, monkeypatch):
    from app import models
    from app.api import deps as A
    from app.federation import hotswap as h
    from app.federation.modelle import FedPartnerLog
    db, p = fed["db"], fed["partner"]
    p.eigener_betreiber, p.rolle5, p.rolle5_gegen = True, "ersatz", "original"
    db.commit()
    monkeypatch.setattr(h, "ersatz_dir", lambda: tmp_path)
    bereit = {"basis_eingespielt": True, "pg_laeuft": True, "identitaet": True, "verzug_s": 5}
    monkeypatch.setattr(h, "status_ersatz", lambda: {**bereit, "original_signiert_vor_s": 30})
    admin = db.query(models.User).filter_by(is_admin=True).first()
    if admin is None:
        admin = models.User(email="hs-admin@test.local", display_name="hsadm", is_admin=True, password_hash="x")
        db.add(admin)
        db.commit()
    client.app.dependency_overrides[A.current_admin] = lambda: admin
    try:
        r = client.post("/api/fed/hotswap/uebernehmen", json={"instanz": PARTNER, "bestaetigung": PARTNER})
        assert r.status_code == 409 and r.json()["detail"].startswith("noch_erreichbar:")
        assert not (tmp_path / "uebernahme.json").exists()
        r = client.post("/api/fed/hotswap/uebernehmen", json={"instanz": PARTNER, "bestaetigung": PARTNER,
                                                              "original_abgeschaltet": True})
        assert r.status_code == 200 and (tmp_path / "uebernahme.json").exists()
        log = db.query(FedPartnerLog).filter_by(instanz=PARTNER, feld="hotswap_uebernahme").order_by(FedPartnerLog.id.desc()).first()
        assert "abgeschaltet" in log.neu and "30 s" in log.neu
        (tmp_path / "uebernahme.json").unlink()
        monkeypatch.setattr(h, "status_ersatz", lambda: {**bereit, "original_signiert_vor_s": 900})   # lange still
        assert h.uebernehmen(db, PARTNER)["ok"]
        monkeypatch.setattr(h, "status_ersatz", lambda: {**bereit, "original_signiert_vor_s": None})  # nie erreicht
        assert h.uebernehmen(db, PARTNER)["ok"]
    finally:
        client.app.dependency_overrides.pop(A.current_admin, None)
        db.query(FedPartnerLog).filter_by(instanz=PARTNER).filter(FedPartnerLog.feld.like("hotswap%")).delete(synchronize_session=False)
        p.eigener_betreiber, p.rolle5, p.rolle5_gegen = False, None, None
        db.commit()


def test_identitaet_traegt_basis_und_dateien(tmp_path, monkeypatch):
    """07.12.2026: das Identitaetspaket nennt den Basispfad des Originals und bringt die *_FILE-Dateien der .env mit;
    der Ersatz legt sie unter identitaet/basis und identitaet/dateien/<VAR> ab (hotswap-helfer.sh schreibt um)."""
    import os
    from pathlib import Path
    from app.federation import hotswap as h, konfig, versiegeln
    server = tmp_path / "repo" / "server"
    server.mkdir(parents=True)
    (server / "vapid.pem").write_text("VAPIDGEHEIM")
    (server / ".env").write_text("BASE_URL=https://x.example\nVAPID_PRIVATE_KEY_FILE=./vapid.pem\nFEHLT_FILE=/gibt/es/nicht\n")
    key = tmp_path / "k.pem"
    key.write_text("SCHLUESSEL")
    monkeypatch.setattr(h, "__file__", str(server / "app" / "federation" / "hotswap.py"))
    monkeypatch.setattr(konfig, "schluessel_pfad", lambda: key)
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "eigen.pem"))
    monkeypatch.setattr(versiegeln, "_pfad", lambda: tmp_path / "x25519")
    siegel = h.identitaet(versiegeln.oeffentlich_b64())
    monkeypatch.setattr(h, "_anfrage_json", lambda *a, **k: siegel)
    E = tmp_path / "ersatz"
    E.mkdir()
    h._identitaet_holen(None, E)
    assert (E / "identitaet" / "basis").read_text() == str(tmp_path / "repo")
    assert (E / "identitaet" / "dateien" / "VAPID_PRIVATE_KEY_FILE").read_text() == "VAPIDGEHEIM"
    assert not (E / "identitaet" / "dateien" / "FEHLT_FILE").exists()
    assert oct(os.stat(E / "identitaet" / "dateien" / "VAPID_PRIVATE_KEY_FILE").st_mode & 0o777) == "0o600"
    assert (E / "identitaet" / "original.env").read_text().startswith("BASE_URL=")
    assert Path(E / "identitaet" / "fed-schluessel.pem").read_text() == "SCHLUESSEL"


def _zwei_seiten(tmp_path, monkeypatch):
    """Original (Q) und Ersatz (E) als Ordner; die Abrufe gehen direkt an die Funktionen des Originals."""
    from urllib.parse import parse_qs, unquote, urlsplit
    from app.federation import hotswap as h
    Q, E = tmp_path / "q", tmp_path / "e"
    for w in ("data", "media"):
        (Q / w).mkdir(parents=True)
        (E / w).mkdir(parents=True)
    monkeypatch.setattr(h, "_wurzeln", lambda: {"data": Q / "data", "media": Q / "media"})
    abrufe = []

    def frage(p, m, pfad, body=None, timeout=60):
        q = {k: v[0] for k, v in parse_qs(urlsplit(pfad).query).items()}
        return h.dateien(float(q["seit"]), q.get("nach", ""), int(q.get("n", h.SEITE)), q.get("schnell") == "1")

    def herunter(p, pfad, ziel, timeout=0, anhaengen=False):
        rel = unquote(pfad.split("pfad=")[1])
        abrufe.append(rel)
        ziel.write_bytes((Q / rel).read_bytes())

    monkeypatch.setattr(h, "_anfrage_json", frage)
    monkeypatch.setattr(h, "_herunterladen", herunter)
    monkeypatch.setenv("FED_HOTSWAP_PAUSE_MS", "0")
    return h, Q, E, abrufe


def _inhalt(w):
    return {f.relative_to(w).as_posix(): f.read_bytes() for f in w.rglob("*") if f.is_file() and f.name != "voll-weg.txt"}


def test_dateiliste_seitenweise_vollstaendig_und_in_reihenfolge(tmp_path, monkeypatch):
    """22.12.2026: Dateien neben Unterordnern gingen an Seitengrenzen verloren; jede Seite lief durch alle Dateien."""
    h, Q, E, _ = _zwei_seiten(tmp_path, monkeypatch)
    alle = ["data/a.json", "data/s1/accel/0.bin", "data/s1/accel/1.bin", "data/s1/gps/0.json", "data/s1/meta.json",
            "data/s1-b/x", "data/s1.txt", "data/z", "media/a/b/c", "media/a.webp"]
    for r in alle:
        (Q / r).parent.mkdir(parents=True, exist_ok=True)
        (Q / r).write_bytes(b"1")
    for n in (1, 2, 3, 100):
        nach, aus = "", []
        while True:
            r = h.dateien(-1, nach, n)
            aus += [x[0] for x in r["dateien"]]
            if not r["weiter"]:
                break
            nach = r["weiter"]
        assert aus == sorted(alle), n
    gelesen = []
    echt = h.os.scandir
    monkeypatch.setattr(h.os, "scandir", lambda d: gelesen.append(str(d)) or echt(d))
    h.dateien(-1, "data/z", 100)
    assert not any("/s1" in d for d in gelesen)                 # schon erledigte Ordner werden gar nicht geoeffnet


def test_dateien_neu_voll_und_loeschen(tmp_path, monkeypatch):
    import os
    import time
    h, Q, E, abrufe = _zwei_seiten(tmp_path, monkeypatch)
    alt = time.time() - 10 * 86400
    for i in range(6):
        d = Q / "data" / f"s{i}" / "accel"
        d.mkdir(parents=True)
        (d / "0.bin").write_bytes(b"alt")
        os.utime(d / "0.bin", (alt, alt))
        os.utime(d, (alt, alt))
    (E / "data" / "weg").mkdir()
    (E / "data" / "weg" / "0.bin").write_bytes(b"x")            # beim Original geloeschtes Konto
    os.utime(E / "data" / "weg" / "0.bin", (alt, alt))
    st, erg = {}, {}
    monkeypatch.setattr(h, "SEITE_VOLL", 2)
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert _inhalt(E) == _inhalt(Q) and erg["dateien_weg"] == 1 and st["voll_at"] and "voll_start" not in st
    # danach: Neues kommt ueber die schnelle Liste, ohne vollen Durchgang
    abrufe.clear()
    (Q / "data" / "s9").mkdir()
    (Q / "data" / "s9" / "1.bin").write_bytes(b"neu")
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert abrufe == ["data/s9/1.bin"] and _inhalt(E) == _inhalt(Q)
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert len(abrufe) == 1 and time.time() - st["neu_seit"] < 10


def test_loeschen_haelt_an_wenn_zu_viel_fehlt(tmp_path, monkeypatch):
    import time
    h, Q, E, _ = _zwei_seiten(tmp_path, monkeypatch)
    for i in range(2100):
        (E / "data" / f"{i}.bin").write_bytes(b"x")
    st = {}
    h._dateien_holen(None, E, st, {}, time.time() + 60)         # Original ploetzlich leer
    assert st["loesch_halt"] == 2100 and len(list((E / "data").iterdir())) == 2100


def test_dateien_holen_gedrosselt_und_kaputte_datei_haelt_nicht_auf(tmp_path, monkeypatch):
    """Je Takt hoechstens FED_HOTSWAP_MB_JE_TAKT, der naechste Takt macht dort weiter; ein Fehler bei einer Datei wiederholt
    nur den schnellen Durchgang."""
    import time
    h, Q, E, abrufe = _zwei_seiten(tmp_path, monkeypatch)
    for i in range(10):
        (Q / "data" / f"{i:03d}.bin").write_bytes(b"x" * 1024 * 1024)
    monkeypatch.setenv("FED_HOTSWAP_MB_JE_TAKT", "3")
    st, erg = {"voll_at": time.time()}, {}
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert erg["dateien_neu"] == 3 and st["neu_nach"] == "data/002.bin"
    echt = h._herunterladen

    def kaputt(p, pfad, ziel, **k):
        if pfad.endswith("003.bin"):
            raise RuntimeError("HTTP 500")
        return echt(p, pfad, ziel, **k)

    monkeypatch.setattr(h, "_herunterladen", kaputt)
    monkeypatch.setenv("FED_HOTSWAP_MB_JE_TAKT", "100")
    seit = st["neu_seit"]
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert erg["dateien_neu"] == 6 and st["neu_seit"] == seit and not list(E.rglob("*.tmp"))
    monkeypatch.setattr(h, "_herunterladen", echt)
    h._dateien_holen(None, E, st, erg, time.time() + 30)
    assert _inhalt(E) == _inhalt(Q) and st["neu_seit"] > seit


def test_wal_fortschritt_bleibt_bei_abbruch(tmp_path, monkeypatch):
    import time
    import pytest
    from app.federation import hotswap as h
    (tmp_path / "wal").mkdir()

    def herunter(p, pfad, ziel, timeout=0):
        if pfad.endswith(W3):
            raise RuntimeError("The read operation timed out")
        ziel.write_bytes(b"w")

    quittiert = []
    monkeypatch.setattr(h, "_herunterladen", herunter)
    monkeypatch.setattr(h, "_anfrage_json", lambda p, m, pfad, body=None, timeout=60: quittiert.append(body) or {})
    st = {}
    with pytest.raises(RuntimeError):
        h._wal_holen(None, tmp_path, st, {"wal": [W1, W2, W3]}, {}, time.time() + 30)
    assert st["wal_bis"] == W2
    h._wal_holen(None, tmp_path, st, {"wal": [W1, W2]}, {}, time.time() + 30)
    assert quittiert[-1]["wal_bis"] == W2                       # auch ohne Neues


def test_meldungen_im_systemcheck(client, fed, tmp_path, monkeypatch):
    import time
    db = fed["db"]
    h, hf, spool = _original_aufbauen(fed, tmp_path, monkeypatch, zweiter=False)
    try:
        h.original_lauf(db)
        art = lambda: {k.split(":")[1] for _s, k, _t in h.meldungen(db)}  # noqa: E731
        assert art() == {"stumm"}
        k = h.stand_original(PARTNER)["kennung"]
        gut = {"standby": True, "db_verzug_s": 40, "dateien_verzug_s": 60, "voll_at": time.time(), "platte": {"platz": 60, "inodes": 70}}
        h.quittung({"bericht": gut, "kennung": k}, PARTNER)
        assert art() == set()
        h.quittung({"bericht": {**gut, "db_verzug_s": 4000, "dateien_verzug_s": 90000, "platte": {"platz": 60, "inodes": 95}},
                    "kennung": k}, PARTNER)
        assert art() == {"db", "dateien", "inodes"}
        h.quittung({"bericht": {**gut, "standby": False}, "kennung": k}, PARTNER)
        assert art() == {"standby"}
        (spool / "voll").write_text("")
        h.original_lauf(db)
        assert "pausiert" in art()
        from app.api import health
        monkeypatch.setattr(health, "_dienste", lambda: [])
        assert any(w["schluessel"] == "hotswap:pausiert" for w in health._hotswap(db))
    finally:
        _aufraeumen(fed)


def test_reiner_ersatzserver_aus_der_env(client, fed, tmp_path, monkeypatch):
    """22.12.2026: der Ersatz ist kein Federation-Partner mehr; beide Seiten kennen sich nur aus der .env."""
    from app.federation import hotswap as h
    db, p = fed["db"], fed["partner"]
    monkeypatch.setattr(h, "SPOOL", tmp_path)
    (tmp_path / "wal").mkdir()
    pub = p.schluessel
    p.aktiv = False                                              # als Partner abgeschaltet
    db.commit()
    try:
        assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 403
        monkeypatch.setenv("FED_HOTSWAP_ERSATZ", f"{PARTNER}|https://{PARTNER}|{pub}")
        assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 200
        assert [x.instanz for x in h.ersatz_partner(db)] == [PARTNER] and h.lesende_kopien(db) == [f"https://{PARTNER}/ersatz-lesen"]
        assert _get(client, fed, "/fed/v1/events").status_code == 403                  # sonst bekommt er nichts
        monkeypatch.setenv("FED_HOTSWAP_ERSATZ", f"{PARTNER}|https://{PARTNER}|{'A' * 43}=")
        assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 401           # falscher Schluessel
        monkeypatch.setenv("FED_HOTSWAP_ERSATZ", "kaputt")
        assert _get(client, fed, "/fed/v1/hotswap/stand").status_code == 403
    finally:
        p.aktiv = True
        db.commit()
    # Ersatz-Seite: ohne Datenbank; nach einer Uebernahme nie mehr ueberschreiben
    monkeypatch.setenv("FED_HOTSWAP_ORIGINAL", f"original.test|https://original.test|{pub}")
    q = h.original_partner(None)
    assert q.instanz == "original.test" and h.wirksam(q) == "ersatz"
    monkeypatch.setattr(h, "ersatz_dir", lambda: tmp_path)
    (tmp_path / "befoerdert").write_text("")
    assert h.ersatz_lauf(None) == {"befoerdert": True}
