"""Ausruestung in Stufe 1 (Jan 02.12.2026: „stufe 2 ausruestung senden wiederherstellen und text anpassen, das ist lvl1"):
Foil, Stab, Mastlaenge und Brett gehen im Stufe-1-Eintrag mit, nicht mehr in den Stufe-2-Details."""
from fed_hilfe import _konto, _sichtbare_session, fed  # noqa: F401  (Fixture)


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



def test_ausruestung_im_stufe1_eintrag(client, fed):  # noqa: F811
    from app import models
    from app.federation import stufe1, stufe2
    db = fed["db"]
    uid, _ = _konto(client, "ausr-s1@example.org", "AusrS1")
    s = _sichtbare_session(db, uid, "ausr-s1")
    st = models.Stab(user_id=uid, brand="Testmarke", model="Stab", size="200")
    b = models.Board(user_id=uid, name="Pumpbrett 90")
    db.add_all([st, b]); db.flush()
    s.stab_id, s.board_id, s.mast_len_cm = st.id, b.id, 75
    db.commit()
    sessions, _ = stufe1.aktueller_stand(db)
    d = next(v for v in sessions.values() if v.get("nutzer") == _fk(uid))
    assert d["ausruestung"] == {"stab": "Testmarke Stab 200", "mast_cm": 75, "board": "Pumpbrett 90"}
    assert "ausruestung" in stufe1.ERLAUBT["session"]
    assert "ausruestung" not in stufe2._medien(db, [s.id])[s.id]       # nicht (mehr) in den Stufe-2-Details
