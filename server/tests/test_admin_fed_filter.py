"""Admin › Nutzer: Filter nach Federation-Zustimmung (07.12.2026) — Ja Stufe 2 / Ja Stufe 1 / Nein / nie gefragt."""
import json


def _konto(client, mail, settings=None, admin=False):
    from app import models
    from app.db import SessionLocal
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    db = SessionLocal()
    u = db.get(models.User, uid)
    if settings is not None:
        u.settings_json = settings
    if admin:
        u.is_admin = True
    db.commit()
    db.close()
    return h, uid


def test_filter_nach_zustimmung(client):
    ha, _ = _konto(client, "fedfilter-admin@t.de", admin=True)
    _, s2 = _konto(client, "fedfilter-s2@t.de", json.dumps({"fed_global": True, "fed_details_netzweit": True}))
    _, s1 = _konto(client, "fedfilter-s1@t.de", json.dumps({"fed_global": True}))
    _, nein = _konto(client, "fedfilter-nein@t.de", json.dumps({"fed_global": False}))
    _, offen = _konto(client, "fedfilter-offen@t.de", "")

    def ids(**aus):
        qs = "&".join(f"{k}=false" for k in aus)
        r = client.get(f"/api/admin/users?q=fedfilter&limit=200&{qs}", headers=ha)
        assert r.status_code == 200
        return {u["id"] for u in r.json()}

    alle = ids()
    assert {s2, s1, nein, offen} <= alle
    assert ids(fed_s1=1, fed_nein=1, fed_offen=1) & {s2, s1, nein, offen} == {s2}
    assert ids(fed_s2=1, fed_nein=1, fed_offen=1) & {s2, s1, nein, offen} == {s1}
    assert ids(fed_s2=1, fed_s1=1, fed_offen=1) & {s2, s1, nein, offen} == {nein}
    assert offen in ids(fed_s2=1, fed_s1=1, fed_nein=1) and not ids(fed_s2=1, fed_s1=1, fed_nein=1) & {s2, s1, nein}
    assert ids(fed_s2=1, fed_s1=1, fed_nein=1, fed_offen=1) == set()
    n = client.get("/api/admin/users/count?q=fedfilter&fed_offen=false&fed_nein=false", headers=ha).json()["total"]
    assert n == 2
