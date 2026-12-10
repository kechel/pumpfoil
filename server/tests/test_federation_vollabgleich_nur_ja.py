"""Vollabgleich nur fuer Fahrer, die etwas ins Netz geben koennen (10.12.2026): Konten ohne Ja und ohne fruehere Ausgabe
kommen nicht mehr in die Warteschlange — sie verbrauchten sonst das Session-Budget je Takt."""
import secrets

from fed_hilfe import fed  # noqa: F401  (Fixture)


def test_alle_markieren_nur_ja_freigabe_oder_fruehere_ausgabe(fed, monkeypatch):  # noqa: F811
    from sqlalchemy import text

    from app import models
    from app.federation import ausgabe, jugend
    from app.federation.modelle import FedAusgabe, FedFreigabe
    db, p = fed["db"], fed["partner"]

    def konto(n):
        u = models.User(email=f"{n}-{secrets.token_hex(4)}@x.de", password_hash="x", display_name=f"{n}{secrets.token_hex(2)}")
        db.add(u)
        db.flush()
        return u
    ja, nein, frei, frueher = konto("ja"), konto("nein"), konto("frei"), konto("frueher")
    db.add(FedFreigabe(user_id=frei.id, partner_id=p.id))
    db.add(FedAusgabe(art="nutzer", schluessel=f"x-{frueher.id}", stufe=1, hash="h", nutzer_id=frueher.id))
    db.commit()
    alle = {uid for (uid,) in db.query(models.User.id)}
    monkeypatch.setattr(jugend, "ohne_ja_ids", lambda db: alle - {ja.id})
    db.execute(text("DELETE FROM fed_geaendert"))
    ausgabe.alle_markieren(db)
    db.commit()
    drin = {uid for (uid,) in db.execute(text("SELECT user_id FROM fed_geaendert"))}
    assert {ja.id, frei.id, frueher.id} <= drin
    assert nein.id not in drin
