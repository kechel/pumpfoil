"""Eigenes Profilbild entfernen (06.12.2026): DELETE /api/auth/me/avatar, wiederholbar, Datei wird aufgeraeumt."""
import io

from PIL import Image


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 30, 30)).save(b, "PNG")
    return b.getvalue()


def test_profilbild_hochladen_und_entfernen(client):
    r = client.post("/api/auth/register", json={"email": "avatar-weg@example.org", "password": "supersecret"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post("/api/auth/me/avatar", headers=h, files={"file": ("a.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url and url.startswith("/media/")
    from app.config import get_settings
    datei = get_settings().media_dir / url[len("/media/"):]
    assert datei.exists()
    r = client.delete("/api/auth/me/avatar", headers=h)
    assert r.status_code == 200 and r.json()["avatar_url"] is None
    assert not datei.exists()
    assert client.get("/api/auth/me", headers=h).json()["avatar_url"] is None
    assert client.delete("/api/auth/me/avatar", headers=h).status_code == 200     # wiederholbar
