"""Gemeinsame Auswertung im Netz (27.11.2026): Profil erzwungen nur im Netzbetrieb, Stand in /fed/v1/info."""
import os
from datetime import datetime, timedelta, timezone

import pytest
from fed_hilfe import PARTNER, _konto, _sichtbare_session, einspielen, fed, kn  # noqa: F401  (Fixture)


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



@pytest.fixture(autouse=True)
def _schalter_zuruecksetzen(monkeypatch):
    """anwenden() schreibt os.environ direkt — vorher alle Profil-Schalter bei monkeypatch anmelden, damit sie nach dem
    Test wieder so sind wie vorher (sonst liefen spaetere Tests mit erzwungenem v2/v3)."""
    from app.federation import netzprofil
    for k in netzprofil.PROFIL:
        war = k in os.environ
        monkeypatch.setenv(k, os.environ.get(k, ""))    # setenv merkt sich den Zustand davor (auch „nicht gesetzt")
        if not war:
            monkeypatch.delenv(k)


def test_profil_nur_im_netz(monkeypatch):
    from app.federation import netzprofil
    monkeypatch.delenv("FED_INSTANZ", raising=False)
    monkeypatch.setenv("DETECTOR_V3", "0")
    netzprofil.anwenden()
    assert os.environ["DETECTOR_V3"] == "0"            # Einzelserver: nichts erzwungen
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    for k in netzprofil.PROFIL:
        monkeypatch.setenv(k, "0")
    netzprofil.anwenden()
    assert {k: os.environ[k] for k in netzprofil.PROFIL} == netzprofil.PROFIL


def test_stand_fingerabdruck_haengt_am_profil(monkeypatch):
    from app.federation import netzprofil
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    netzprofil.anwenden()
    a = netzprofil.stand()
    assert a["erzwungen"] and len(a["fingerabdruck"]) == 16 and {"v2", "v3", "pg"} <= set(a["teile"])
    monkeypatch.setenv("DETECTOR_V3", "0")                # Abweichung -> anderer Fingerabdruck
    assert netzprofil.stand()["fingerabdruck"] != a["fingerabdruck"]


def test_info_meldet_auswertung(client, monkeypatch, tmp_path):
    from app.federation import konfig, netzprofil
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "k.pem"))
    konfig.privat.cache_clear()
    konfig.schluessel_erzeugen()
    netzprofil.anwenden()
    j = client.get("/fed/v1/info").json()
    assert j["auswertung"]["fingerabdruck"] == netzprofil.stand()["fingerabdruck"]
    konfig.privat.cache_clear()


def _f(name, fp, angekuendigt, gilt_ab):
    return {"fassung": name, "fingerabdruck": fp, "angekuendigt": angekuendigt, "gilt_ab": gilt_ab}


def test_gueltigkeit_vorlauf_stichtag_nachzuegler():
    """Fassung A gilt ab Ankuendigung; B wird angekuendigt (Vorlauf: A und B), gilt ab gilt_ab, A noch 30 Tage."""
    from app.federation import netzprofil as N
    t = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    liste = [_f("a", "a" * 16, "2026-11-01T00:00:00Z", "2026-11-08T00:00:00Z"),
             _f("b", "b" * 16, "2026-12-01T00:00:00Z", "2026-12-08T00:00:00Z")]
    assert N.gueltige(t("2026-10-01T00:00:00"), liste) is None              # vor der ersten Ankuendigung: keine Regel
    assert N.gueltige(t("2026-11-02T00:00:00"), liste) == {"a" * 16}
    assert N.gueltige(t("2026-12-02T00:00:00"), liste) == {"a" * 16, "b" * 16}   # Vorlauf
    assert N.gueltige(t("2027-01-06T00:00:00"), liste) == {"a" * 16, "b" * 16}   # Nachzuegler (< gilt_ab B + 30 Tage)
    assert N.gueltige(t("2027-01-08T00:00:00"), liste) == {"b" * 16}
    assert N.zaehlt({"auswertung": "a" * 16}, t("2026-11-20T00:00:00"), liste)
    assert not N.zaehlt({"auswertung": "a" * 16}, t("2027-02-01T00:00:00"), liste)
    assert not N.zaehlt({}, t("2026-11-20T00:00:00"), liste)                   # ohne Stand zaehlt nichts, sobald es Fassungen gibt
    assert N.zaehlt({}, t("2026-11-20T00:00:00"), [])                           # ohne Fassung: alles zaehlt


def test_auswertung_je_session_und_im_netz_eintrag(client, fed):
    """Jede gespeicherte Auswertung merkt sich den Fingerabdruck; der Stufe-1-Eintrag traegt ihn als `auswertung`."""
    from app.federation import netzprofil as N, stufe1
    db = fed["db"]
    N.anwenden()
    uid, _ = _konto(client, "np@example.org", "Netzprofil")
    s = _sichtbare_session(db, uid, "np-uuid")
    soll = N.fp_fuer(s.sport_class)                       # je Rechenweg (Sportart), seit 03.12.2026
    assert N.je_session(db, [s.id]) == {s.id: soll}
    sessions, _ = stufe1.aktueller_stand(db)
    eintraege = [d for d in sessions.values() if d.get("nutzer") == _fk(uid)]
    assert eintraege and eintraege[0]["auswertung"] == soll
    e = N.eigener_stand(db)
    assert e["aktuell"] >= 1 and e["aktuell"] <= e["gesamt"]


def test_partner_eintrag_mit_ungueltigem_stand_zaehlt_nicht(fed, monkeypatch):
    """Mit angekuendigter Fassung zaehlt ein Partner-Eintrag in Bestenlisten nur mit gueltigem Fingerabdruck."""
    from app.federation import netzprofil as N
    from app.federation.bestenlisten import ranglisten_dazu
    db, p = fed["db"], fed["partner"]
    def ses(uuid, fp):
        d = {"session_uuid": kn(uuid), "nutzer": "21", "sport": "pumpfoil", "start": "2026-11-20T10:00:00+00:00",
             "num_runs": 4, "foiling_distance_m": 700, "url": "https://partner.test/s"}
        if fp:
            d["auswertung"] = fp
        return {"art": "session", "schluessel": kn(uuid), "daten": d}
    einspielen(fed["key"], db, p, [{"art": "nutzer", "schluessel": "21", "daten": {"id": "21", "name": "Fassungstest", "land": "DE"}},
                                   ses("np-gut", "c" * 16), ses("np-alt", "d" * 16), ses("np-ohne", None)])
    db.commit()
    jetzt = datetime.now(timezone.utc)
    liste = [_f("c", "c" * 16, (jetzt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), (jetzt - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))]
    monkeypatch.setattr(N, "fassungen", lambda: liste)
    out = {"runs": [], "distance": [], "run_distance": []}
    ranglisten_dazu(db, out, "all", accel_only=False, sport="pumpfoil", foil_band="all", spot=None)
    zeile = [x for x in out["runs"] if x.get("name") == "Fassungstest"]
    assert zeile and zeile[0]["runs"] == 4                    # nur die Session mit gueltigem Stand (4 statt 12 Laeufe)
    monkeypatch.setattr(N, "fassungen", lambda: [])          # ohne Fassung: alle drei zaehlen (nur Anzeige)
    out = {"runs": [], "distance": [], "run_distance": []}
    ranglisten_dazu(db, out, "all", accel_only=False, sport="pumpfoil", foil_band="all", spot=None)
    assert [x["runs"] for x in out["runs"] if x.get("name") == "Fassungstest"] == [12]


def test_import_huelle_enthaelt_code_ausserhalb_von_analysis():
    """03.12.2026: ml/pumps.py (Pump-Kadenz) u. a. muessen in den Fingerabdruck — Infrastruktur und Spots nicht."""
    from app.federation import netzprofil as N
    H = N._huelle()
    dateien, api = H.huelle(H.start_001())
    rel = {str(p.relative_to(N._APP)) for p in dateien}
    for muss in ("ml/pumps.py", "ml/features.py", "sportarten.py", "sportprofil.py", "analysis/gps.py"):
        assert muss in rel, muss
    for nie in ("models.py", "db.py", "storage.py", "spots.py", "api/sessions.py"):
        assert nie not in rel, nie
    assert "brett_auto_urteil" in api.get("app.api.sessions", [])
    assert {"quellen", "api", "modelle", "tabellen", "rechenwege", "bausteine"} == set(N.code_teile_statisch())


def test_fingerabdruck_je_rechenweg_unabhaengig(monkeypatch):
    """Ein Baustein nur fuer Snowboard und eine neue Sportart aendern keinen anderen Rechenweg."""
    from app.federation import netzprofil as N
    vorher = N.rechenweg_fingerabdruecke()
    assert len(vorher) == len(set(vorher.values())) == len(N.rechenweg_ids())
    orig = N.rechenweg_datei
    alt = orig("snowboard_alpin")
    monkeypatch.setattr(N, "rechenweg_datei",
                        lambda rw: ({**alt, "bausteine": {"schwung": [("schwung_002", "2027-01-10T08:00:00Z")]}}
                                    if rw == "snowboard_alpin" else orig(rw)))
    N._rechenweg_teile.cache_clear(); N._rw_fps.cache_clear()
    try:
        nachher = N.rechenweg_fingerabdruecke()
        assert nachher["snowboard_alpin"] != vorher["snowboard_alpin"]
        assert {k: v for k, v in nachher.items() if k != "snowboard_alpin"} == \
               {k: v for k, v in vorher.items() if k != "snowboard_alpin"}
    finally:
        N._rechenweg_teile.cache_clear(); N._rw_fps.cache_clear()


def test_dauerhaft_gueltig_wenn_fassung_eigenen_rechenweg_nicht_aendert():
    """Fassung B aendert nur Snowboard (rueckwirkend): Pumpfoil-Ergebnisse aus A bleiben gueltig, Snowboard nicht."""
    from datetime import datetime, timezone
    from app.federation import netzprofil as N
    a = {"fassung": "A", "fingerabdruck": "a" * 16, "gilt_ab": "2026-11-01T00:00:00Z",
         "rechenwege": {"pumpfoil": "p" * 16, "snowboard_alpin": "s" * 16}}
    b = {"fassung": "B", "fingerabdruck": "b" * 16, "gilt_ab": "2026-12-01T00:00:00Z", "wirkt_ab": None,
         "rechenwege": {"pumpfoil": "p" * 16, "snowboard_alpin": "t" * 16}}
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    assert N.dauerhaft_gueltig("p" * 16, start, [a, b])
    assert not N.dauerhaft_gueltig("s" * 16, start, [a, b])
    assert N.zaehlt({"auswertung": "p" * 16, "start": start.isoformat()}, datetime(2027, 3, 1, tzinfo=timezone.utc), [a, b])
    assert "t" * 16 in N.gueltige(datetime(2027, 3, 1, tzinfo=timezone.utc), [a, b])


def test_alter_globaler_stand_bleibt_bei_fassung_fuer_andere_sportart_gueltig():
    """03.12.2026 (node1): Pumpfoil-Sessions mit dem Stand von VOR den Rechenwegen wurden offen, als eine rueckwirkende
    Fassung nur Snowboard aenderte. Sie bleiben gueltig; Snowboard-Sessions mit altem Stand nicht."""
    from datetime import datetime, timezone
    from app.federation import netzprofil as N
    a = {"fassung": "a", "fingerabdruck": "a" * 16, "gilt_ab": "2026-11-01T00:00:00Z"}
    b = {"fassung": "b", "fingerabdruck": "b" * 16, "gilt_ab": "2026-12-03T10:16:00Z", "wirkt_ab": "2026-12-03T10:16:00Z",
         "rechenwege": {"pumpfoil": "p" * 16, "snowboard_alpin": "s" * 16}}
    c = {"fassung": "c", "fingerabdruck": "c" * 16, "gilt_ab": "2026-12-03T10:48:00Z", "wirkt_ab": None,
         "rechenwege": {"pumpfoil": "p" * 16, "snowboard_alpin": "t" * 16}}
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    assert N.dauerhaft_gueltig("a" * 16, start, [a, b, c], "pumpfoil")
    assert not N.dauerhaft_gueltig("a" * 16, start, [a, b, c], "snowboard_alpin")
    assert N.dauerhaft_gueltig("p" * 16, start, [a, b, c], "pumpfoil")
    assert not N.dauerhaft_gueltig("s" * 16, start, [a, b, c], "snowboard_alpin")
