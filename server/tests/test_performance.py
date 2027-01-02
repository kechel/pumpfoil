"""Performance-Reiter (18.11.2026): eigene Tagesplatzierung gegen alle Fahrer derselben Sportart am selben Tag."""
import json
import secrets
from datetime import datetime, timedelta, timezone


def _konto(client, mail):
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return client.get("/api/auth/me", headers=kopf).json()["id"], kopf


def _nutzer(mail):
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        u = models.User(email=mail, password_hash="x", display_name=mail.split("@")[0])
        db.add(u); db.commit()
        return u.id
    finally:
        db.close()


def _session(uid, tag, sprint_mps, dist_m, foil_s=None):
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        s = models.Session(session_uuid=secrets.token_hex(16), user_id=uid, started_at=tag,
                           ended_at=tag + timedelta(minutes=30), sport="pumpfoil", sport_class="pumpfoil",
                           is_pumpfoil=True, status="analyzed", data_quality="ok")
        db.add(s); db.flush()
        db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=3,
                                     best_distance_m=dist_m, best_duration_s=dist_m / 4, best_speed_mps=sprint_mps + 1,
                                     foiling_time_s=foil_s, best_distance_idx=2,
                                     # der laengste Lauf (Index 2) dauert dist/5 s, die laengste Laufzeit gehoert zu einem anderen
                                     segments_json=json.dumps([{"distance_m": 1, "duration_s": 1}, {"distance_m": 2, "duration_s": dist_m / 4},
                                                               {"distance_m": dist_m, "duration_s": dist_m / 5}]),
                                     sprint_100m_mps=sprint_mps, sprint_60s_mps=None,
                                     sprint_json=json.dumps({"v": 7, "best": {"sprint_100m": sprint_mps},
                                                             "lauf": {"sprint_100m": 1}})))
        db.commit()
        return s.id
    finally:
        db.close()


def test_platz_feld_und_mindestfeld(client):
    from app.api import community
    community._PERF_CACHE.clear()
    k = secrets.token_hex(3)
    tag = datetime(2026, 9, 3, 10, tzinfo=timezone.utc)
    ich, kopf = _konto(client, f"perf-ich-{k}@t.de")
    andere = [_nutzer(f"perf-{i}-{k}@t.de") for i in range(5)]   # direkt angelegt (Registrierung ist gedrosselt)
    sid = _session(ich, tag, 5.0, 300.0)
    for i, uid in enumerate(andere):          # 4.0, 4.5, 5.5, 6.0, 6.5 -> ich bin 4. von 6 beim Sprint
        _session(uid, tag, [4.0, 4.5, 5.5, 6.0, 6.5][i], 100.0 + i)
    # zweiter Tag mit nur mir: Feld 1 < Mindestfeld -> zaehlt nicht
    _session(ich, tag + timedelta(days=1), 7.0, 500.0)
    d = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()
    sp = [z for z in d["kategorien"]["sprint_100m"] if z["tag"] == "2026-09-03"]
    assert sp and sp[0]["platz"] == 4 and sp[0]["feld"] >= 6 and sp[0]["session_id"] == sid
    assert not [z for z in d["kategorien"]["sprint_100m"] if z["tag"] == "2026-09-04"]
    ld = [z for z in d["kategorien"]["run_distance"] if z["tag"] == "2026-09-03"][0]
    assert ld["platz"] == 1 and ld["perzentil"] == 100.0
    # Einzel-Lauf-Kategorien verweisen auf den Lauf, die Tagessumme nicht
    assert sp[0]["run_idx"] == 1 and ld["run_idx"] == 2
    # zweiter Wert (02.01.2027): Dauer desselben Laufs, nur beim laengsten Lauf
    assert ld["dauer_s"] == 60.0 and "dauer_s" not in sp[0]


def test_performance_foil_scoot_nur_mit_pumpfoil(client):
    """Foil Scoot gibt es nur als Mischung mit Pumpfoil (Jan 18.11.2026); ein altes `foil_scoot` landet dort."""
    _, kopf = _konto(client, f"perf-mix-{secrets.token_hex(3)}@t.de")
    for frage, sport in (("foil_scoot", "pumpfoil+foil_scoot"), ("pumpfoil%2Bfoil_scoot", "pumpfoil+foil_scoot"),
                         ("pumpfoil+foil_scoot", "pumpfoil+foil_scoot"), ("wingfoil", "pumpfoil")):
        assert client.get(f"/api/community/performance?sport={frage}", headers=kopf).json()["sport"] == sport



def test_zeit_auf_dem_foil_ist_tagessumme(client):
    """Kategorie `foil_time_day` (Vorschlag eines Fahrers, 19.11.2026): Summe der Zeit auf dem Foil aller Sessions des Tages,
    nicht der Bestwert einer Session. `run_time` bleibt fuer aeltere Apps in der Antwort."""
    from app.api import community
    community._PERF_CACHE.clear()
    k = secrets.token_hex(3)
    tag = datetime(2026, 9, 10, 9, tzinfo=timezone.utc)
    ich, kopf = _konto(client, f"perf-ft-{k}@t.de")
    andere = [_nutzer(f"perf-ft-{i}-{k}@t.de") for i in range(5)]
    _session(ich, tag, 5.0, 300.0, foil_s=400)                    # zwei Sessions: 400 + 500 = 900 s
    gross = _session(ich, tag + timedelta(hours=3), 5.0, 200.0, foil_s=500)
    for i, uid in enumerate(andere):                              # 600, 700, 800, 1000, 1100 s an einem Stueck
        _session(uid, tag, 4.0, 100.0, foil_s=[600, 700, 800, 1000, 1100][i])
    d = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()
    z = [x for x in d["kategorien"]["foil_time_day"] if x["tag"] == "2026-09-10"][0]
    assert "run_idx" not in z
    assert z["wert"] == 900 and z["platz"] == 3 and z["session_id"] == gross     # Summe schlaegt 600/700/800
    assert "run_time" in d["kategorien"]


def test_saison_punkte(client):
    """Saison-Punkte (ab 1.1.2027): Platz 1-10 je Kategorie und Tag 25/20/16/…, nur ab Mindestfeld; +1 je Tag auf dem Wasser,
    auch an kleinen Tagen. Hier an einem eigenen Tag 2026 nachgerechnet (die Saison selbst startet erst 2027)."""
    from app.api import community
    from app.db import SessionLocal
    community._PERF_CACHE.clear()
    community._SAISON_CACHE.clear()
    k = secrets.token_hex(3)
    tag = datetime(2026, 9, 20, 9, tzinfo=timezone.utc)
    ich, kopf = _konto(client, f"saison-{k}@t.de")
    andere = [_nutzer(f"saison-{i}-{k}@t.de") for i in range(5)]
    _session(ich, tag, 7.0, 900.0, foil_s=1200)                 # ueberall vorne: 100 m, Strecke, Zeit auf dem Foil
    for i, uid in enumerate(andere):
        _session(uid, tag, 4.0 + i * 0.3, 100.0 + i, foil_s=300 + i)
    _session(ich, tag + timedelta(days=1), 5.0, 100.0, foil_s=100)   # allein: nur der Mitmach-Punkt
    db = SessionLocal()
    try:
        tab = community._saison_tabelle(db, "pumpfoil", "2026-09-20", "2026-09-21")
    finally:
        db.close()
    e = tab[ich]
    assert e["platzpunkte"] == 25 * 3          # 100 m, laengster Lauf, Zeit auf dem Foil (Minute fehlt in den Testdaten)
    assert e["tage"] == 2 and e["punkte"] == 75 + 2
    # Punkteverteilung je Kategorie (04.12.2026): Summe = Platzpunkte, Mitmach-Punkte stehen nicht darin
    assert e["kats"] == {"sprint_100m": 25, "run_distance": 25, "foil_time_day": 25}
    assert tab[andere[4]]["platzpunkte"] == 20 * 3 and tab[andere[0]]["platzpunkte"] == 9 * 3
    d = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()
    s = d["saison"]
    # Zeitraum-Auswahl je begonnener Saison (21.11.2026): vor dem 1.1.2027 noch keine
    from datetime import datetime as _dt, timezone as _tz
    assert d["saison_jahre"] == ([] if _dt.now(_tz.utc).year < 2027 else list(range(2027, _dt.now(_tz.utc).year + 1)))
    assert s["jahr"] == 2027 and s["regel"]["platz"][:3] == [25, 20, 16] and s["regel"]["max_tag"] == 101
    if not s["gestartet"]:
        assert s["punkte"] == 0 and s["rang"] is None


def test_heute_ist_vorlaeufig(client):
    """Der laufende Tag (UTC) traegt `vorlaeufig` (Web/Apps hinterlegen ihn gelb), vergangene Tage nicht."""
    from app.api import community
    community._PERF_CACHE.clear()
    k = secrets.token_hex(3)
    jetzt = datetime.now(timezone.utc).replace(hour=0, minute=5, second=0, microsecond=0)
    ich, kopf = _konto(client, f"perf-heute-{k}@t.de")
    andere = [_nutzer(f"perf-h{i}-{k}@t.de") for i in range(5)]
    for t in (jetzt, jetzt - timedelta(days=1)):
        _session(ich, t, 5.0, 300.0)
        for i, uid in enumerate(andere):
            _session(uid, t, 4.0 + i * 0.1, 100.0 + i)
    d = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()
    z = {x["tag"]: x for x in d["kategorien"]["sprint_100m"]}
    assert z[jetzt.date().isoformat()].get("vorlaeufig") is True
    assert "vorlaeufig" not in z[(jetzt - timedelta(days=1)).date().isoformat()]
    assert d["aktualisierung_min"] == 10


def test_saison_rangliste_top_ich_freunde():
    """Saison-Rangliste (04.12.2026): Top 10 nach Punkten, darunter die eigene Zeile und Freunde mit echtem Rang."""
    from app import models
    from app.api import community
    from app.db import SessionLocal
    k = secrets.token_hex(3)
    ids = [_nutzer(f"rl-{i}-{k}@t.de") for i in range(14)]
    ich, freund, fremd = ids[12], ids[13], ids[11]
    tab = {u: {"punkte": 1000 - i, "platzpunkte": 0, "tage": 1} for i, u in enumerate(ids[:11])}
    tab[ids[0]] = {"punkte": 1000, "platzpunkte": 990, "tage": 10, "kats": {"run_distance": 990}}
    tab[ich] = {"punkte": 5, "platzpunkte": 0, "tage": 1}
    tab[freund] = {"punkte": 7, "platzpunkte": 0, "tage": 1}
    db = SessionLocal()
    try:
        a, b = sorted((ich, freund))
        db.add(models.Friendship(user_lo=a, user_hi=b, status="accepted", requester_id=ich))
        db.commit()
        r = community._saison_rangliste(db, tab, ich)
    finally:
        db.close()
    assert [z["user_id"] for z in r["top"]] == ids[:10]
    assert r["ich"]["rank"] == 13 and r["ich"]["punkte"] == 5
    assert r["top"][0]["kats"] == {"run_distance": 990} and r["top"][1]["kats"] == {}
    assert [(z["user_id"], z["rank"]) for z in r["freunde"]] == [(freund, 12)]
    assert all(z["user_id"] != fremd for z in r["freunde"])      # Platz 11, kein Freund: nicht dabei


def test_saison_rangliste_schnitt_je_tag_ab_min_tagen():
    """Punkte je Tag (05.12.2026): nur Fahrer mit mindestens SAISON_MIN_TAGE Tagen bekommen einen Rang; wer weniger hat,
    sieht seine eigene Zeile ohne Rang. Ein einzelner starker Tag steht nicht vorn."""
    from app.api import community
    from app.db import SessionLocal
    m = community.SAISON_MIN_TAGE
    k = secrets.token_hex(3)
    ids = [_nutzer(f"sn-{i}-{k}@t.de") for i in range(4)]
    viel, selten_stark, einmal, ich = ids
    tab = {viel: {"punkte": 1000, "platzpunkte": 900, "tage": 100},        # 10 je Tag
           selten_stark: {"punkte": 12 * m, "platzpunkte": 11 * m, "tage": m},   # 12 je Tag
           einmal: {"punkte": 101, "platzpunkte": 100, "tage": 1},            # 101 an einem Tag: nicht gewertet
           ich: {"punkte": 40, "platzpunkte": 36, "tage": 4}}
    db = SessionLocal()
    try:
        r = community._saison_rangliste(db, tab, ich)
    finally:
        db.close()
    s = r["schnitt"]
    assert s["min_tage"] == m
    assert [(z["user_id"], z["rank"], z["schnitt"]) for z in s["top"]] == [(selten_stark, 1, 12.0), (viel, 2, 10.0)]
    assert s["ich"]["user_id"] == ich and s["ich"]["rank"] is None and s["ich"]["tage"] == 4
    assert [z["user_id"] for z in r["top"]][:2] == [viel, selten_stark]          # Gesamtwertung unveraendert


def test_saison_auswahl_jahr(client):
    """Zeitraum-Auswahl „Season 2026/2027" (18.12.2026): `jahr` waehlt die Saison der Rangliste; 2026 = Probelauf seit
    PERF_AB, ein ausdruecklich gewaehltes, noch nicht begonnenes Jahr hat keine Rangliste; Unsinn faellt auf den Standard."""
    from app.api import community as C
    _, kopf = _konto(client, "perf-jahr@example.com")
    C._PERF_CACHE.clear(); C._SAISON_CACHE.clear()
    std = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()["saison"]
    j26 = client.get("/api/community/performance?sport=pumpfoil&jahr=2026", headers=kopf).json()["saison"]
    assert j26["jahr"] == 2026 and j26["gestartet"] is False
    assert j26["rangliste"]["probe_ab"] == C.PERF_AB.date().isoformat()
    quatsch = client.get("/api/community/performance?sport=pumpfoil&jahr=1999", headers=kopf).json()["saison"]
    assert quatsch["jahr"] == std["jahr"]
    if not std["gestartet"]:   # vor dem 1.1.2027: die kommende Saison ausdruecklich gewaehlt -> keine Probelauf-Rangliste
        j27 = client.get(f"/api/community/performance?sport=pumpfoil&jahr={std['jahr']}", headers=kopf).json()["saison"]
        assert "rangliste" not in j27


def test_kurzzeile_fuer_die_startseite(client, monkeypatch):
    """/performance/kurz (24.12.2026): neuester gewerteter Tag, darin der beste eigene Platz; Tage mit zu kleinem Feld und Konten
    ohne gewertete Tage liefern nichts; Saisonstand wie im Board."""
    from app.api import community
    community._PERF_CACHE.clear(); community._SAISON_CACHE.clear()
    k = secrets.token_hex(3)
    ich, kopf = _konto(client, f"perf-kurz-{k}@t.de")
    andere = [_nutzer(f"perf-kurz-{i}-{k}@t.de") for i in range(5)]
    leer = client.get("/api/community/performance/kurz", headers=kopf).json()
    assert leer == {"sport": "pumpfoil", "tag": None}
    alt, neu = datetime(2026, 9, 21, 10, tzinfo=timezone.utc), datetime(2026, 9, 22, 10, tzinfo=timezone.utc)
    _session(ich, alt, 9.0, 900.0)                                   # frueher Tag: ueberall Erster — zaehlt hier nicht
    _session(ich, neu, 5.0, 300.0)                                   # neuester: Sprint 4., Lauf 1.
    _session(ich, neu + timedelta(days=1), 9.0, 900.0)               # allein auf dem Wasser: Feld zu klein
    for i, uid in enumerate(andere):
        _session(uid, alt, 4.0, 100.0)
        _session(uid, neu, [4.0, 4.5, 5.5, 6.0, 6.5][i], 100.0 + i)
    community._PERF_CACHE.clear(); community._SAISON_CACHE.clear()
    d = client.get("/api/community/performance/kurz?sport=pumpfoil", headers=kopf).json()
    assert (d["tag"], d["kategorie"], d["platz"], d["wert"], d["vorlaeufig"]) == ("2026-09-22", "run_distance", 1, 300.0, False)
    assert d["dauer_s"] == 60.0
    assert d["feld"] >= 6 and d["saison"]["jahr"] >= 2027
    # Saison laeuft: Punkte und Rang wie im Board
    monkeypatch.setattr(community, "SAISON_JAHR", 2026)
    voll = client.get("/api/community/performance", headers=kopf).json()["saison"]
    if voll["jahr"] == 2026:
        s = client.get("/api/community/performance/kurz", headers=kopf).json()["saison"]
        assert s["gestartet"] and s["punkte"] > 0 and {x: s[x] for x in ("punkte", "tage", "rang", "fahrer")} == {x: voll[x] for x in ("punkte", "tage", "rang", "fahrer")}
    assert client.get("/api/community/performance/kurz?sport=foil_scoot", headers=kopf).json()["sport"] == "pumpfoil+foil_scoot"


def test_punkte_je_session(client):
    """Punkte an den Session-Kacheln (24.12.2026): je Tag gehoert eine Kategorie der Session mit dem besten Wert, der Mitmach-Punkt
    der laengsten; die Summe ist die Punktzahl der Rangliste. Andere Fahrer bekommen nichts zu sehen."""
    from app.api import community
    k = secrets.token_hex(3)
    ich, kopf = _konto(client, f"perf-pkt-{k}@t.de")
    andere = [_nutzer(f"perf-pkt-{i}-{k}@t.de") for i in range(5)]
    tag = datetime(2026, 10, 6, 9, tzinfo=timezone.utc)
    schnell = _session(ich, tag, 6.2, 200.0, foil_s=300)                          # Sprint: 2. von 6
    lang = _session(ich, tag + timedelta(hours=3), 5.0, 800.0, foil_s=900)        # Lauf: 1.; Tagessumme 1200 s: 1.
    allein = _session(ich, tag + timedelta(days=1), 5.0, 300.0, foil_s=100)       # Feld zu klein: nur der Mitmach-Punkt
    for i, uid in enumerate(andere):
        _session(uid, tag, [4.0, 4.5, 5.5, 6.0, 6.5][i], 100.0 + i, foil_s=200 + i)
    community._PERF_CACHE.clear(); community._SAISON_CACHE.clear()
    p = client.get("/api/community/performance/sessions", headers=kopf).json()["punkte"]
    assert p == {str(schnell): 20, str(lang): 25 + 25 + 1, str(allein): 1}
    d = client.get(f"/api/community/performance/session/{schnell}", headers=kopf).json()
    assert d["punkte"] == 20 and d["mitmachen"] == 0 and d["zaehlt"] is False and d["vorlaeufig"] is False
    assert [(x["kategorie"], x["platz"], x["punkte"]) for x in d["kategorien"]] == [("sprint_100m", 2, 20)] and d["kategorien"][0]["feld"] == 6
    d = client.get(f"/api/community/performance/session/{lang}", headers=kopf).json()
    assert {x["kategorie"]: (x["platz"], x["wert"]) for x in d["kategorien"]} == {"run_distance": (1, 800.0), "foil_time_day": (1, 1200.0)}
    assert {x["kategorie"]: x.get("dauer_s") for x in d["kategorien"]} == {"run_distance": 160.0, "foil_time_day": None}
    z = client.get("/api/community/performance?jahr=2026", headers=kopf).json()["saison"]["rangliste"]
    meine = [x for x in z["top"] + ([z["ich"]] if z["ich"] else []) if x["user_id"] == ich]
    assert meine and meine[0]["punkte"] == sum(p.values())
    _, fremd = _konto(client, f"perf-pkt-fremd-{k}@t.de")
    assert client.get(f"/api/community/performance/session/{lang}", headers=fremd).json()["kategorien"] == []


def test_tageswertung(client):
    """/performance/tag (28.12.2026): Top 10 je Kategorie eines Tages, darunter ich und Freunde mit echtem Platz; Plaetze und Punkte wie
    im Raster und in der Saison-Regel, Verweis auf den Lauf, Filter der Community-Seite wirken nicht."""
    from app import models
    from app.api import community
    from app.db import SessionLocal
    community._PERF_CACHE.clear()
    k = secrets.token_hex(3)
    tag = datetime(2026, 9, 14, 10, tzinfo=timezone.utc)
    ich, kopf = _konto(client, f"perf-tag-{k}@t.de")
    andere = [_nutzer(f"perf-tag-{i}-{k}@t.de") for i in range(13)]
    for i, uid in enumerate(andere):                                  # Sprint 8.0, 7.9, ... — die ersten zwei gleichauf
        _session(uid, tag, 8.0 if i < 2 else 8.0 - i / 10, 900.0 - 10 * i, 600.0)
    mein = _session(ich, tag, 5.0, 2000.0, 100.0)                     # Sprint: letzter (14.), laengster Lauf: 1.
    zweite = _session(ich, tag + timedelta(hours=2), 4.0, 100.0, 700.0)   # Tageszeit 800 s: 1., groesster Anteil hier
    db = SessionLocal()
    try:
        a, b = sorted((ich, andere[11]))
        db.add(models.Friendship(user_lo=a, user_hi=b, status="accepted", requester_id=ich))
        db.commit()
    finally:
        db.close()
    community._PERF_CACHE.clear()
    d = client.get("/api/community/performance/tag?tag=2026-09-14&friends=1&region=PL", headers=kopf).json()
    assert (d["tag"], d["vorlaeufig"], d["ab"]) == ("2026-09-14", False, "2026-08-01")
    assert list(d["kategorien"]) == list(community.SAISON_KATS)
    s = d["kategorien"]["sprint_100m"]
    assert s["feld"] == 14 and s["gewertet"] and len(s["top"]) == 10
    assert [(z["platz"], z["punkte"]) for z in s["top"][:3]] == [(1, 25), (1, 25), (3, 16)]
    assert s["top"][0]["run_idx"] == 1 and s["top"][0]["session_id"] and "_u" not in s["top"][0]
    assert (s["ich"]["user_id"], s["ich"]["platz"], s["ich"]["punkte"], s["ich"]["session_id"]) == (ich, 14, 0, mein)
    assert [(z["user_id"], z["platz"]) for z in s["freunde"]] == [(andere[11], 12)]
    lauf = d["kategorien"]["run_distance"]
    assert (lauf["top"][0]["user_id"], lauf["top"][0]["run_idx"], lauf["ich"]) == (ich, 2, None)
    assert lauf["top"][0]["dauer_s"] == 400.0 and all("dauer_s" in z for z in lauf["top"]) and "dauer_s" not in s["top"][0]
    zeit = d["kategorien"]["foil_time_day"]["top"][0]
    assert (zeit["user_id"], zeit["wert"], zeit["session_id"], "run_idx" in zeit) == (ich, 800.0, zweite, False)
    assert d["kategorien"]["sprint_60s"] == {"feld": 0, "gewertet": False, "mitmachen": 0, "top": [], "ich": None, "freunde": []}
    # dieselben Plaetze wie im eigenen Raster
    raster = client.get("/api/community/performance", headers=kopf).json()["kategorien"]
    for kat, x in d["kategorien"].items():
        z = [r for r in raster[kat] if r["tag"] == "2026-09-14"]
        meine = x["ich"] or next((r for r in x["top"] if r["user_id"] == ich), None)
        assert [(r["platz"], r["feld"]) for r in z] == ([(meine["platz"], x["feld"])] if meine else [])
    # der mitgeschickte Filter hat die gemeinsamen Tageswerte nicht eingeengt
    assert len(community._perf_tageswerte(SessionLocal(), "pumpfoil", "sprint_100m",
                                          community._perf_kategorien()["sprint_100m"])["2026-09-14"]) == 14
    # Alles, was zu einem Fahrer dasteht, ergibt seine Tagespunkte der Saison: Platzpunkte + ein Mitmach-Punkt (bei der Foil-Zeit)
    assert {kat: x["mitmachen"] for kat, x in d["kategorien"].items() if x["mitmachen"]} == {"foil_time_day": 1}
    summe = sum(z["punkte"] + x["mitmachen"] for x in d["kategorien"].values()
                for z in x["top"] + ([x["ich"]] if x["ich"] else []) if z["user_id"] == ich)
    community._SAISON_CACHE.clear()
    db = SessionLocal()
    try:
        assert community._saison_tabelle(db, "pumpfoil", "2026-09-14", "2026-09-14")[ich]["punkte"] == summe
    finally:
        db.close()
    # Gleichstand auf Platz 10: beide stehen in der Liste (beide bekommen die Punkte)
    _session(andere[10], tag + timedelta(hours=3), 8.0 - 9 / 10, 100.0)
    community._PERF_CACHE.clear()
    s = client.get("/api/community/performance/tag?tag=2026-09-14", headers=kopf).json()["kategorien"]["sprint_100m"]
    assert [(z["platz"], z["punkte"]) for z in s["top"][-2:]] == [(10, 2), (10, 2)] and len(s["top"]) == 11
    assert s["ich"]["platz"] == 14 and [z["platz"] for z in s["freunde"]] == [12]
    # ausserhalb der Daten: auf den Rand gesetzt; Unsinn: 422
    assert client.get("/api/community/performance/tag?tag=2020-01-01", headers=kopf).json()["tag"] == "2026-08-01"
    zukunft = client.get("/api/community/performance/tag?tag=2099-01-01", headers=kopf).json()
    assert zukunft["tag"] == zukunft["heute"] and zukunft["vorlaeufig"]
    assert client.get("/api/community/performance/tag?tag=gestern", headers=kopf).status_code == 422
