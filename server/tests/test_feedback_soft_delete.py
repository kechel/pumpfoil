"""Feedback loeschen = nur ausblenden (Jan 17.12.2026: „bau feedback loeschen mal auf soft-delete um").

Zeile und Anhaenge bleiben, die Admin-Liste und der Zaehler sehen sie nicht mehr. Die Kontoloeschung loescht
dagegen weiter hart — und raeumt jetzt auch die Anhang-DATEIEN weg, die vorher liegen blieben.
"""
import io

from PIL import Image


def _konto(client, mail, admin=False):
    client.post("/api/auth/register", json={"email": mail, "password": "geheim123", "name": mail[:5]})
    tok = client.post("/api/auth/login", json={"email": mail, "password": "geheim123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}
    if admin:
        from app import models
        from app.db import SessionLocal
        db = SessionLocal()
        db.query(models.User).filter_by(email=mail).first().is_admin = True
        db.commit(); db.close()
    return auth


def _melden(client, auth, text, bild=False):
    fid = client.post("/api/feedback", headers=auth, json={"text": text, "url": "/x"}).json()["id"]
    if bild:
        b = io.BytesIO(); Image.new("RGB", (40, 30), (10, 200, 10)).save(b, format="PNG")
        r = client.post(f"/api/feedback/{fid}/attachment", headers=auth,
                        files={"file": ("shot.png", b.getvalue(), "image/png")})
        assert r.status_code == 200, r.text
    return fid


def _zeile(fid):
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        fb = db.get(models.Feedback, fid)
        n_anh = db.query(models.FeedbackAttachment).filter_by(feedback_id=fid).count()
        return fb, n_anh
    finally:
        db.close()


def test_loeschen_blendet_nur_aus(client):
    admin = _konto(client, "fbsoft-admin@example.com", admin=True)
    nutzer = _konto(client, "fbsoft-nutzer@example.com")
    fid = _melden(client, nutzer, "bitte weg", bild=True)
    assert any(f["id"] == fid for f in client.get("/api/admin/feedback", headers=admin).json())

    assert client.delete(f"/api/admin/feedback/{fid}", headers=admin).json() == {"ok": True}

    assert not any(f["id"] == fid for f in client.get("/api/admin/feedback", headers=admin).json())
    fb, n_anh = _zeile(fid)
    assert fb is not None and fb.deleted_at is not None
    assert n_anh == 1
    # Zweimal loeschen ist harmlos und verschiebt den Zeitpunkt nicht.
    vorher = fb.deleted_at
    assert client.delete(f"/api/admin/feedback/{fid}", headers=admin).status_code == 200
    assert _zeile(fid)[0].deleted_at == vorher


def test_alle_loeschen_laesst_sterne_und_zeilen_stehen(client):
    admin = _konto(client, "fbsoft-admin2@example.com", admin=True)
    nutzer = _konto(client, "fbsoft-nutzer2@example.com")
    offen = _melden(client, nutzer, "offen")
    stern = _melden(client, nutzer, "schoenes zitat")
    assert client.post(f"/api/admin/feedback/{stern}/star?starred=true", headers=admin).status_code == 200

    r = client.delete("/api/admin/feedback/all", headers=admin).json()
    assert r["ok"] and r["deleted"] >= 1

    ids = {f["id"] for f in client.get("/api/admin/feedback", headers=admin).json()}
    assert stern in ids and offen not in ids
    assert _zeile(offen)[0].deleted_at is not None
    assert _zeile(stern)[0].deleted_at is None
    # Ein zweites „Alle loeschen" zaehlt die schon ausgeblendeten nicht noch einmal.
    assert client.delete("/api/admin/feedback/all", headers=admin).json()["deleted"] == 0


def test_kontoloeschung_entfernt_zeilen_und_anhang_dateien(client):
    from app import models
    from app.config import get_settings
    from app.db import SessionLocal
    from app.loeschung import konto_loeschen

    admin = _konto(client, "fbsoft-admin3@example.com", admin=True)
    nutzer = _konto(client, "fbsoft-weg@example.com")
    fid = _melden(client, nutzer, "mit bild", bild=True)
    client.delete(f"/api/admin/feedback/{fid}", headers=admin)     # schon ausgeblendet -> trotzdem restlos weg

    db = SessionLocal()
    stored = db.query(models.FeedbackAttachment).filter_by(feedback_id=fid).one().stored
    datei = get_settings().data_dir / "feedback" / stored
    assert datei.is_file()
    u = db.query(models.User).filter_by(email="fbsoft-weg@example.com").one()
    konto_loeschen(db, u)
    assert db.get(models.Feedback, fid) is None
    assert db.query(models.FeedbackAttachment).filter_by(feedback_id=fid).count() == 0
    db.close()
    assert not datei.exists()
