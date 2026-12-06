"""Gemeinsame Test-Hilfen der Federation: Fixture `fed`, Konten, Sessions und ECHT signierte Eintraege.

Seit 22.11.2026 (Protokoll 8, Jan: „alles abdecken und richtig machen") laufen alle Federation-Tests mit den echten
Regeln: jeder Stufe-1-Eintrag braucht einen Beleg seiner Heimat, jede Session-Kennung gehoert zu ihrer Heimat
(kennung.gehoert). Diese Hilfen bauen solche Eintraege. Import aus den Testmodulen per `from fed_hilfe import …`
(tests/ hat kein __init__.py, pytest legt den Ordner selbst in sys.path — geht mit `pytest` und `python -m pytest`).
"""
import datetime as _dt_ab
_AB2000 = _dt_ab.date(2000, 1, 1)   # Stichtag (stichtag.py): Test-Partner beidseitig bestaetigt, ohne Grenze
import base64
import hashlib
import json
import secrets
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PARTNER = "partner.test"
SESSION_ARTEN = ("session", "loeschung_session", "details", "loeschung_details")


def _pub_b64(k: Ed25519PrivateKey) -> str:
    return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw,
                                                        serialization.PublicFormat.Raw)).decode()


@pytest.fixture
def fed(client, tmp_path, monkeypatch):
    """Federation an (eigene Instanz hier.test), ein Partner mit eigenem Schluessel."""
    from app.db import SessionLocal
    from app.federation import konfig
    from app.federation.modelle import FedAenderung, FedAusgabe, FedFremdNutzer, FedFremdSession, FedPartner

    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "k.pem"))
    monkeypatch.setenv("FED_ANSTOSS", "0")
    monkeypatch.setenv("FED_DM_SOFORT", "0")
    monkeypatch.setenv("FED_AVV_SPERRE_AUS", "1")     # wie im Testnetz; test_e9_* prueft die Sperre selbst
    monkeypatch.setenv("FED_GAST_VORGABE", "1")       # Gast-Anmeldung an (Vorgabe sonst AUS, 20.11.2026)
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "0")   # sync.lauf rechnet in Tests nie echte Sessions nach (test_federation_nachrechnen)
    konfig.privat.cache_clear()
    konfig.schluessel_erzeugen()
    partner_key = Ed25519PrivateKey.generate()
    db = SessionLocal()
    from app.federation.modelle import FedEventEinstellung, FedEventTeilnahme, FedFremdEventPaket, FedTeamBedingung
    for m in (FedFremdSession, FedFremdNutzer, FedAusgabe, FedAenderung, FedPartner, FedEventEinstellung, FedEventTeilnahme,
              FedFremdEventPaket, FedTeamBedingung):
        db.query(m).delete()
    p = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz=PARTNER, basis_url="https://partner.test", schluessel=_pub_b64(partner_key))
    db.add(p)
    db.commit()
    # Seit 21.11.2026 geht ohne „Ja … weltweite Ranglisten" nichts raus. Die Tests hier pruefen andere Dinge und gehen vom
    # Teilen aus — deshalb gilt standardmaessig jeder als „Ja"; die neue Regel selbst pruefen die test_ja_*-Tests
    # (Fixture `ohne_ja_echt`).
    from app.federation import jugend
    if not getattr(jugend, "_echt_ohne_ja", False):
        monkeypatch.setattr(jugend, "ohne_ja_ids", lambda db: set())
        monkeypatch.setattr(jugend, "hat_ja", lambda u: True)
    yield {"db": db, "partner": p, "key": partner_key}
    db.close()
    konfig.privat.cache_clear()


def _signiert(key, methode, pfad, body=b""):
    """Anfrage des Test-Partners, gebunden an diesen Knoten (Fed-An — seit 06.12.2026 Pflicht, signatur.pruefe_anfrage)."""
    import hashlib
    from app.federation import konfig
    an = konfig.instanz()
    datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = secrets.token_hex(12)
    text = f"{methode}\n{pfad}\n{datum}\n{hashlib.sha256(body).hexdigest()}\n{nonce}\nan:{an}".encode()
    return {"Fed-Instanz": PARTNER, "Fed-Datum": datum, "Fed-Nonce": nonce, "Fed-An": an,
            "Fed-Signatur": base64.b64encode(key.sign(text)).decode()}


def fk(uid: int) -> str:
    """Fahrer-Kennung eines EIGENEN Kontos (Protokoll 9) — Partner nennen unsere Fahrer nur so; eine reine Konto-Nummer
    gilt seit 06.12.2026 nicht mehr (kennung.fahrer_lokal_id)."""
    from app.federation import kennung
    return kennung.fahrer(uid)


def _partner_beleg(key, art, k, d, heimat=PARTNER):
    """Beleg wie stufe1.beleg_art, aber vom Partner-Schluessel signiert."""
    from app.federation.kanon import text
    from app.federation.reihenfolge import jetzt
    inhalt = text({**d, "heimat": heimat, "art": art, "schluessel": k, "signiert": jetzt()})
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def _konto(client, mail, name):
    r = client.post("/api/auth/register", json={"email": mail, "password": "testtest9", "display_name": name})
    tok = r.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    return client.get("/api/auth/me", headers=h).json()["id"], h


def _sichtbare_session(db, uid, uuid):
    """Session, die im Grundaustausch steht (community-sichtbar: analysiert, Pumpfoil, mit Lauf)."""
    from app import models
    s = models.Session(user_id=uid, session_uuid=uuid, started_at=datetime.now(timezone.utc),
                       is_pumpfoil=True, status="analyzed", sport_class="pumpfoil")
    db.add(s)
    db.flush()
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=3, foiling_distance_m=500.0, detection="model"))
    db.commit()
    return s


def _kn(db, uuid):
    """Netz-Kennung (Protokoll 6, kennung.py) einer lokalen Session nach ihrer session_uuid."""
    from app import models
    from app.federation import kennung
    return kennung.netz(db.query(models.Session.id).filter_by(session_uuid=uuid).scalar())


def _partner_session_beleg(key, uuid, d, heimat=PARTNER):
    """Beleg wie stufe1.beleg, vom Partner-Schluessel signiert."""
    from app.federation.kanon import text
    from app.federation.reihenfolge import jetzt
    inhalt = text({**d, "heimat": heimat, "session_uuid": uuid, "signiert": jetzt()})
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def kn(name: str, heimat: str = PARTNER) -> str:
    """Gueltige Netz-Kennung (Protokoll 8) fuer einen lesbaren Testnamen, an `heimat` gebunden. Schon gueltige bleiben."""
    from app.federation import kennung
    if isinstance(name, str) and len(name) == 33 and name.startswith("k"):
        return name
    roh = base64.b32encode(hashlib.sha256(f"{heimat}|{name}".encode()).digest()).decode().lower()[:26]
    return "k" + roh + kennung._heimat_teil(heimat)


def beleg(key, art: str, k: str, d: dict | None, heimat: str = PARTNER, signiert: str | None = None) -> dict:
    """Beleg der Heimat wie auf dem echten Knoten: Session-Beleg (stufe1.beleg) bzw. beleg_art fuer alle anderen Arten."""
    from app.federation.kanon import text
    from app.federation.reihenfolge import jetzt
    d = {x: v for x, v in (d or {}).items() if x != "beleg"}
    if art == "session":
        inhalt = text({**d, "heimat": heimat, "session_uuid": k, "signiert": signiert or jetzt()})
    else:
        inhalt = text({**d, "heimat": heimat, "art": art, "schluessel": k, "signiert": signiert or jetzt()})
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def eintrag(key, art: str, k: str, d: dict | None = None, heimat: str = PARTNER, herkunft: bool = False) -> dict:
    """Ein signierter Feed-/Relay-Eintrag. Session-Schluessel werden zur Netz-Kennung (kn); Loeschmarken tragen nur den
    Beleg. `herkunft=True`: mit Feld `herkunft` (Relay-Log)."""
    if art in SESSION_ARTEN:
        k = kn(k, heimat)
    if art.startswith("loeschung_"):
        daten = {**(d or {}), "beleg": beleg(key, art, k, {"at": "2026-11-22T00:00:00+00:00"}, heimat)}
    else:
        dd = dict(d or {})
        if art == "session":
            dd["session_uuid"] = k
        daten = {**dd, "beleg": beleg(key, art, k, dd, heimat)}
    e = {"art": art, "schluessel": k, "daten": daten}
    return {**e, "herkunft": heimat} if herkunft else e


def signieren(key, eintraege: list[dict], heimat: str = PARTNER) -> list[dict]:
    """Rohe Testeintraege {art, schluessel, daten} wie von der Heimat signiert (Belege, Netz-Kennungen fuer Sessions).
    Schon signierte (mit `beleg`) und Arten ausserhalb von Stufe 1 bleiben, wie sie sind."""
    out = []
    for e in eintraege:
        d = e.get("daten")
        if (isinstance(d, dict) and d.get("beleg")) or e.get("art") in ("loeschung_alles", "neu_holen"):
            out.append(e)
            continue
        out.append(eintrag(key, e["art"], str(e["schluessel"]), d, heimat))
    return out


def einspielen(key, db, p, eintraege: list[dict], heimat: str | None = None) -> int:
    """abgleich.einspielen mit echt signierten Eintraegen der Heimat `p` (Schluessel `key`)."""
    from app.federation import abgleich
    return abgleich.einspielen(db, p, signieren(key, eintraege, heimat or p.instanz))
