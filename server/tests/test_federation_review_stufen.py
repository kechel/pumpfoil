"""Review 01.12.2026, Liste A: A9 Stufe 2 nur netzweit, A10 Sicherungsschluessel + Notfall, A21 AVV beim Empfaenger.
"""
import base64
import json
import pathlib

from fed_hilfe import PARTNER, _konto, _signiert, fed  # noqa: F401

VERPACKT = {"salt": "a", "iv": "b", "iter": 600000, "daten": "c"}


def _rsa_pub():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.DER,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo)).decode()


# ------------------------------------------------------------------ A9 (+ Jan 01.12.2026: Stufe 3/4 keine Fahrer-Wahl)
def test_a9_je_partner_nur_stufe_1_puls_ignoriert_stufe3_stillgelegt(client, fed):
    """Je Partner nur noch Stufe 1 (2 nur netzweit, 3/4 Auftragsverarbeitung) -> 400; Puls je Partner: Ja ignoriert,
    Nein raeumt einen alten Haken weg; Schluessel/Notfall-Kennung anlegen -> 410; Web ohne Fahrer-Einstieg in 3/4."""
    from app.federation import register
    from app.federation.modelle import FedFreigabe, FedNutzerSchluessel
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4
    db.commit()
    uid, h = _konto(client, "a9-web@example.org", "ANeunWeb")
    for n in (2, 3, 4, 5):
        r = client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": n})
        assert r.status_code == 400 and "netzweit" in r.json()["detail"] and "keine Fahrer-Wahl" in r.json()["detail"], n
    assert db.query(FedFreigabe).filter_by(user_id=uid).first() is None
    r = client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "puls": True})
    assert r.status_code == 200 and r.json()["puls"] is False and r.json()["stufe"] == 1
    assert db.query(FedFreigabe).filter_by(user_id=uid).first() is None and register.letzter(db, uid, f"puls:{PARTNER}") is None
    r = client.put("/api/fed/sicherung/schluessel", headers=h, json={"oeffentlich": _rsa_pub(), "privat_verpackt": VERPACKT})
    assert r.status_code == 410 and db.get(FedNutzerSchluessel, uid) is None
    assert client.put("/api/fed/sicherung/notfall", headers=h, json={"notfall_hash": "a" * 64}).status_code == 410
    # Alt-Bestand mit Stufe 3 + Puls-Haken: Nein geht (Widerruf), Stufe 1 geht (Register „widerrufen")
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=3, puls=True))
    register.eintragen(db, uid, f"puls:{PARTNER}", "erteilt")
    register.eintragen(db, uid, f"stufe:{PARTNER}", "erteilt", {"stufe": 3})
    db.commit()
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "puls": False}).json()["puls"] is False
    db.expire_all()
    assert db.query(FedFreigabe).filter_by(user_id=uid).one().puls is False
    assert register.letzter(db, uid, f"puls:{PARTNER}").wert == "widerrufen"
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 1}).json()["stufe"] == 1
    assert register.letzter(db, uid, f"stufe:{PARTNER}").wert == "widerrufen"
    # Web: kein Reiter „Einzelne Server", keine Radios 3/4, Backup- und Notfall-Seite ohne Route
    web = pathlib.Path(__file__).resolve().parents[2] / "web/src"
    ein = (web / "federation/FedEinstellungen.tsx").read_text()
    assert 'id: "server"' not in ein and "mehrTitel" not in ein and "setzen(p.instanz" not in ein and "/api/fed/freigaben\", { method" not in ein
    main = (web / "main.tsx").read_text()
    assert '"/federation/sicherung", element: <Navigate' in main and '"/federation/notfall", element: <Navigate' in main
    assert "/federation/notfall" not in (web / "federation/FedLogin.tsx").read_text()
    db.query(FedFreigabe).filter_by(user_id=uid).delete()
    p.stufe_max = 1
    db.commit()


def test_a9_umstellung_freigaben_je_partner_auf_1_idempotent(client, fed):
    """Start-Migration: Stufe 2–4 je Partner -> 1, Puls weg, Register „widerrufen" (weg umstellung), Heimat-Schluessel
    weg; danach schickt der Takt DELETE an die Partner (Spiegel; das Stufe-3-Backup samt Aufraeumen ist seit
    06.12.2026 ausgebaut, Review H1)."""
    from app.federation import register, signatur, stufe4
    from app.federation.modelle import FedFreigabe, FedNutzerSchluessel, FedSpiegelAus
    db, p = fed["db"], fed["partner"]
    a, _ = _konto(client, "a9-um1@example.org", "ANeunUmEins")
    b, _ = _konto(client, "a9-um2@example.org", "ANeunUmZwei")
    c, _ = _konto(client, "a9-um3@example.org", "ANeunUmDrei")
    db.add_all([FedFreigabe(user_id=a, partner_id=p.id, stufe=2, puls=True), FedFreigabe(user_id=b, partner_id=p.id, stufe=3),
                FedFreigabe(user_id=c, partner_id=p.id, stufe=4),
                FedNutzerSchluessel(user_id=b, oeffentlich="x", privat_verpackt=json.dumps(VERPACKT)),
                FedSpiegelAus(partner_id=p.id, user_id=c, block="_profil", hash="h")])
    for u, n in ((a, 2), (b, 3), (c, 4)):
        register.eintragen(db, u, f"stufe:{PARTNER}", "erteilt", {"stufe": n})
    register.eintragen(db, a, f"puls:{PARTNER}", "erteilt")
    db.commit()
    assert register.freigaben_je_partner_umstellen(db) >= 3
    db.expire_all()
    fa, fb, fc = (db.query(FedFreigabe).filter_by(user_id=u).one() for u in (a, b, c))
    assert (fa.stufe, fa.puls, fb.stufe, fc.stufe) == (1, False, 1, 1)
    assert db.get(FedNutzerSchluessel, b) is None
    for u in (a, b, c):
        e = register.letzter(db, u, f"stufe:{PARTNER}")
        assert e.wert == "widerrufen" and e.weg == register.UMSTELLUNG_0112 and "01.12.2026" in json.loads(e.details_json)["grund"]
    assert register.letzter(db, a, f"puls:{PARTNER}").wert == "widerrufen"
    assert register.freigaben_je_partner_umstellen(db) == 0                    # idempotent
    # Aufraeumen beim Partner im naechsten Takt: DELETE je Block, Ausgabe-Zeilen weg
    gesendet = []

    class _R:
        status_code, text = 200, ""
    import pytest as _pt
    mp = _pt.MonkeyPatch()
    mp.setattr(signatur, "anfrage", lambda q, m, pfad, body=None, timeout=20: gesendet.append((m, pfad)) or _R())
    try:
        stufe4.spiegeln(db)
    finally:
        mp.undo()
    assert ("DELETE", f"/fed/v1/spiegel/{c}/_profil") in set(gesendet)
    assert not db.query(FedSpiegelAus).filter_by(user_id=c).count()
    db.query(FedFreigabe).filter(FedFreigabe.user_id.in_([a, b, c])).delete(synchronize_session=False)
    db.commit()


# ------------------------------------------------------------------ A10
def _schluessel_ablegen(db, p, ru="77", notfall_hash=None):
    """Altbestand: ein beim Partner abgelegter Stufe-3-Schluessel (das Ablegen selbst ist seit 06.12.2026 ausgebaut,
    Review H1 — das Aufraeumen vorhandener Zeilen bleibt)."""
    from app.federation.modelle import FedSicherungSchluessel
    pub = _rsa_pub()
    db.add(FedSicherungSchluessel(partner_id=p.id, remote_user=ru, oeffentlich=pub, privat_verpackt=json.dumps(VERPACKT),
                                  notfall_hash=notfall_hash))
    db.commit()
    return pub


def _block_ablegen(db, p, ru="77", block="_profil"):
    from app.federation.modelle import FedSicherungEin
    db.add(FedSicherungEin(partner_id=p.id, remote_user=ru, block=block, sha256="", groesse=1))
    db.commit()


def test_a10_schluessel_weg_bei_senken_loeschung_blockade(client, fed):
    """Altbestand an Stufe-3-Schluesseln/-Bloecken verschwindet beim Senken der Stufe, bei der Kontoloeschung der
    Heimat und bei der Blockade. Die Backup-Endpunkte selbst gibt es seit 06.12.2026 nicht mehr."""
    from app.federation import blockade, grenzen, stufe1
    from app.federation.modelle import FedSicherungEin, FedSicherungSchluessel
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 3
    db.commit()
    hat = lambda: db.query(FedSicherungSchluessel).filter_by(partner_id=p.id, remote_user="77").count()  # noqa: E731
    pk = "/fed/v1/sicherung/77/_schluessel"
    assert client.delete(pk, headers=_signiert(fed["key"], "DELETE", pk)).status_code in (404, 405)
    # (2) Stufe senken: grenzen.aufraeumen nimmt Schluessel + Bloecke mit
    _schluessel_ablegen(db, p)
    _block_ablegen(db, p)
    p.stufe_max = 2
    db.commit()
    grenzen.aufraeumen(db)
    assert hat() == 0 and db.query(FedSicherungEin).filter_by(partner_id=p.id, remote_user="77").count() == 0
    # (3) Kontoloeschung bei der Heimat
    p.stufe_max = 3
    db.commit()
    _schluessel_ablegen(db, p)
    stufe1._konto_weg(db, p, "77")
    db.commit()
    assert hat() == 0
    # (4) Blockade
    _schluessel_ablegen(db, p)
    blockade.fremdes_loeschen(db, p)
    db.commit()
    assert hat() == 0
    p.stufe_max = 1
    db.commit()


# ------------------------------------------------------------------ A21
def test_a21_empfaenger_verlangt_avv_fuer_stufe_3_und_4(client, fed, monkeypatch):
    from app.federation import grenzen
    from app.federation.modelle import FedSicherungEin, FedSicherungSchluessel, FedSpiegelEin, nimmt_an
    db, p = fed["db"], fed["partner"]
    monkeypatch.setenv("FED_AVV_SPERRE_AUS", "0")
    p.stufe_max, p.avv_am, p.eigener_betreiber = 4, None, False
    db.commit()
    assert nimmt_an(p, 2) and not nimmt_an(p, 3) and not nimmt_an(p, 4)
    pm = "/fed/v1/spiegel/78/konto"
    r = client.put(pm, content=b"{}", headers=_signiert(fed["key"], "PUT", pm, b"{}"))
    assert r.status_code == 403 and "nicht freigeschaltet" in r.json()["detail"]     # Sender lernt (gegen_lernen)
    p.avv_am = "2026-12-01"
    db.commit()
    _block_ablegen(db, p, ru="78", block="blk")          # Stufe-3-Altbestand (Ablegen seit 06.12.2026 ausgebaut)
    _schluessel_ablegen(db, p, ru="78")
    db.add(FedSpiegelEin(partner_id=p.id, remote_user="78", block="x", groesse=1))
    db.commit()
    grenzen.aufraeumen(db)                               # mit AVV: alles bleibt
    assert db.query(FedSicherungEin).filter_by(partner_id=p.id, remote_user="78").count() == 1
    assert db.query(FedSpiegelEin).filter_by(partner_id=p.id, remote_user="78").count() == 1
    p.avv_am = None                                      # AVV ausgetragen -> Empfaenger raeumt selbst auf
    db.commit()
    grenzen.aufraeumen(db)
    assert db.query(FedSicherungEin).filter_by(partner_id=p.id).count() == 0
    assert db.query(FedSicherungSchluessel).filter_by(partner_id=p.id).count() == 0
    assert db.query(FedSpiegelEin).filter_by(partner_id=p.id).count() == 0
    monkeypatch.setenv("FED_AVV_SPERRE_AUS", "1")        # Testnetz-Schalter gilt auch beim Empfaenger
    assert nimmt_an(p, 4)
    p.stufe_max = 1
    db.commit()
