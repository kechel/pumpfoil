"""Protokoll 9 (04.12.2026): Netz-Kennung fuer Fahrer statt der Konto-Nummer (kennung.fahrer)."""
import re

from fed_hilfe import _konto, _sichtbare_session, fed  # noqa: F401  (Fixture)


def test_fahrer_kennung_rundweg_und_grenzen(fed):  # noqa: F811
    from app.federation import kennung
    k = kennung.fahrer(4711)
    assert len(k) == 33 and k.startswith("f") and re.fullmatch(r"[a-z2-7]{33}", k)
    assert kennung.fahrer_lokal_id(k) == 4711
    assert kennung.fahrer(4711) == k                         # stabil
    assert kennung.fahrer_lokal_id("4711") is None           # reine Nummer gilt seit 06.12.2026 nicht mehr (kein Uebergang)
    assert kennung.fahrer_lokal_id(kennung.netz(4711)) is None   # Session-Kennung ist keine Fahrer-Kennung
    fremd = k[:27] + "aaaaaa"                                 # anderer Heimat-Teil
    assert kennung.fahrer_lokal_id(fremd) is None
    assert kennung.fahrer_lokal_id("quatsch") is None and kennung.fahrer_lokal_id(None) is None


def test_stufe1_ohne_konto_nummer(client, fed):  # noqa: F811
    from app.db import Base
    from app.federation import ersatzbild, formbild, fremdpumps, nennung  # noqa: F401  (Tabellen registrieren)
    from app.federation import kennung, stufe1
    db = fed["db"]
    Base.metadata.create_all(bind=db.get_bind())     # Zusatztabellen (nennung, formbild …) auch im Einzellauf
    uid, _ = _konto(client, "p9@example.org", "ProtoNeun")
    _sichtbare_session(db, uid, "p9")
    sessions, nutzer = stufe1.aktueller_stand(db)
    fk = kennung.fahrer(uid)
    assert fk in nutzer and str(uid) not in nutzer
    assert nutzer[fk]["id"] == fk and nutzer[fk]["url"] is None
    eigene = [d for d in sessions.values() if d["nutzer"] == fk]
    assert eigene and all(not str(d["nutzer"]).isdigit() for d in sessions.values())
    assert not any(str(k).isdigit() for k in stufe1.konten_stand(db))
    assert not any(str(k).isdigit() for k in stufe1.namen_stand(db))
