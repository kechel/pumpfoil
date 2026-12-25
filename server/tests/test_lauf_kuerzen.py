"""„Anfang/Ende kürzen" (Web, 23.10.2026): ein aussortierter Bereich am Rand eines Laufs kürzt genau diesen
Lauf — der Kürzen-Dialog (web/src/components/LaufKuerzen.tsx) speichert nichts anderes."""


def _konto(client, mail):
    tok = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"}).json()["access_token"]
    auth = {"Authorization": "Bearer " + tok}
    uhr = {"X-Device-Token": client.post("/api/devices/mint?label=Uhr", headers=auth).json()["device_token"]}
    return auth, uhr


def _gps_lauf(client, uhr, uuid):
    """60 s stehen, 120 s mit 6 m/s geradeaus, 60 s stehen — ein GPS-Lauf."""
    assert client.post("/api/ingest/session", headers=uhr, json={
        "session_uuid": uuid, "started_at": "2026-10-20T10:00:00Z", "sport": "pumpfoil",
        "gps_hz": 1, "accel_hz": 25, "accel_scale": 1000}).status_code == 200
    pts, x = [], 0.0
    for i in range(240):
        v = 6.0 if 60 <= i < 180 else 0.0
        x += v
        lat = 47.0 + x / 111_320.0
        pts.append([i * 1000, lat, 9.0, 4.0, 120, v])
    assert client.post(f"/api/ingest/session/{uuid}/chunk", headers=uhr, json={
        "index": 0, "kind": "gps", "encoding": "json", "data": pts}).status_code == 200
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=uhr, json={"total_chunks": 1})
    assert r.status_code == 200, r.text
    return r.json()["session_id"]


def _laeufe(client, auth, sid):
    a = client.get(f"/api/sessions/{sid}", headers=auth).json()["analysis"]
    return [(s["t_start_ms"], s["t_end_ms"]) for s in (a or {}).get("segments") or []]


def test_rand_aussortieren_kuerzt_den_lauf(client):
    auth, uhr = _konto(client, "lauf-kuerzen@b.de")
    sid = _gps_lauf(client, uhr, "lauf-kuerzen-1")
    vorher = _laeufe(client, auth, sid)
    assert len(vorher) == 1, vorher
    von, bis = vorher[0]
    # Ende um 30 s kuerzen (so schickt es der Dialog: [neues Ende, altes Ende], Session-ms; hier kein Trim)
    r = client.post(f"/api/sessions/{sid}/runs/exclude", headers=auth, json={"start_ms": bis - 30_000, "end_ms": bis})
    assert r.status_code == 200, r.text
    nachher = _laeufe(client, auth, sid)
    assert len(nachher) == 1, nachher
    assert abs(nachher[0][0] - von) <= 2000                       # Anfang bleibt
    assert abs(nachher[0][1] - (bis - 30_000)) <= 3000            # Ende ~30 s frueher
    # rueckgaengig ueber den Hinweis-Kasten: Bereich wieder aufnehmen
    assert client.post(f"/api/sessions/{sid}/runs/include", headers=auth, json={"range_index": 0}).status_code == 200
    assert abs(_laeufe(client, auth, sid)[0][1] - bis) <= 2000


def test_antwort_nach_aenderung_ist_die_volle_session(client):
    """Web und iOS uebernehmen die Antwort direkt als Session: sie muss alles tragen, was GET liefert — sonst fehlen danach
    Name, Geraet, Likes und bei getrennten Sessions „Trennung aufheben" (25.12.2026)."""
    auth, uhr = _konto(client, "lauf-kuerzen-voll@b.de")
    sid = _gps_lauf(client, uhr, "lauf-kuerzen-voll-1")
    von, bis = _laeufe(client, auth, sid)[0]
    teile = client.post(f"/api/sessions/{sid}/split", headers=auth, json={"cuts": [150_000], "sports": ["pumpfoil"] * 2}).json()["ids"]
    assert client.post(f"/api/community/sessions/{teile[0]}/like", headers=auth).json()["liked"] is True
    for methode, pfad, rumpf in (
            ("POST", "runs/exclude", {"start_ms": von, "end_ms": von + 5000}), ("POST", "runs/include", {"range_index": 0}),
            ("PUT", "trim", {"trim_start_ms": 10_000, "trim_end_ms": None}), ("POST", "reanalyze", None)):
        r = client.request(methode, f"/api/sessions/{teile[0]}/{pfad}", headers=auth, json=rumpf)
        assert r.status_code == 200, (pfad, r.text)
        voll = client.get(f"/api/sessions/{teile[0]}", headers=auth).json()
        assert r.json() == voll, (pfad, [k for k in voll if voll[k] != r.json().get(k)])
        assert voll["split_teile"] == teile and voll["device_label"] and voll["owner_name"] and voll["like_count"] == 1

