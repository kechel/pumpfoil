"""Stufe 1 „Grundaustausch": was jeder Partner bekommt, ohne Einzelwahl.

UMFANG = genau das, was die Community-Bestenlisten zeigen (docs/FEDERATION.md, „Stufe 1 im Detail"): dieselbe Auswahl
wie `api/community._community` (nicht geloescht, nicht gemeldet, keine versteckten/gesperrten Konten, fertig
ausgewertet, klassifiziert), dazu Anzeigename, Land, Profilbild und die Abmeldung von globalen Events. Ein verborgener
Ort bleibt verborgen. Keine Koordinaten, keine Laeufe einzeln, keine Rohdaten, keine Medien.

WOZU beim Partner: Rekorde, Ranglisten, Team-Tafeln (Gaeste), globale Events, Banner, Feed „Sessions / Alle".

Seit 11.11.2026 dazu: `name` (Anzeigename JEDES eigenen Kontos, fuer netzweit eindeutige Namen — nur Name und seit
wann) und `spot` (Name, Mittelpunkt, Sessions je Spot, wie die Spot-Karte; ohne Sessions mit verborgenem Ort).

ARTEN im Aenderungs-Log: nutzer, session, name, spot, dann die Loeschmarken — in DIESER Reihenfolge geschrieben
(ausgeben), damit ein Partner nie eine Session ohne Fahrer sieht. Idempotent: geschrieben wird nur, was sich gegenueber
dem zuletzt weitergegebenen Stand (fed_ausgabe, Hash) geaendert hat; Einspielen ist ein Upsert je Schluessel.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .. import models, ortverbergen
from ..api import community
from . import kennung, konfig
from .modelle import FedAenderung, FedAusgabe, FedFremdNutzer, FedFremdSession, FedPartner

log = logging.getLogger(__name__)
S, AR, U = models.Session, models.AnalysisResult, models.User
STUFE = 1
ARTEN = ("nutzer", "session", "name", "spot", "team", "konto", "spotnotiz", "teilnahme", "team_mitglied", "loeschung_session",
         "loeschung_nutzer", "loeschung_name", "loeschung_spot", "loeschung_team", "loeschung_konto", "loeschung_spotnotiz",
         "loeschung_teilnahme", "loeschung_team_mitglied",
         # Likes + Kommentare netzweit (sozial_netz.py, 02.12.2026)
         "kommentar_in", "like_in", "kommentar", "loeschung_kommentar_in", "loeschung_like_in", "loeschung_kommentar",
         # Melden netzweit, pseudonym (sozial_netz.py, 02.12.2026)
         "meldung_in", "loeschung_meldung_in")
# Federationsweit ueber das Relay (27.11.2026, Jan: „kein node sollte irgendwas auf seinem lvl fehlen"): Namen (nur
# Hash, fuer netzweit eindeutige Namen), Spots (Aggregat) und Spot-Beschreibungen (nur mit „netzweit"-Ja des Verfassers)
RELAY_GEMEINGUT = ("name", "loeschung_name", "spot", "loeschung_spot", "spotnotiz", "loeschung_spotnotiz",
                   # Likes + Kommentare netzweit (sozial_netz.py, 02.12.2026): federationsweit, Zustimmung prueft der Stand
                   "kommentar", "loeschung_kommentar", "kommentar_in", "loeschung_kommentar_in", "like_in", "loeschung_like_in",
                   "meldung_in", "loeschung_meldung_in")

# Kennzahlen je Session, die die Bestenlisten brauchen (Spalten aus analysis_results)
_AR_FELDER = ("num_runs", "foiling_distance_m", "foiling_time_s", "max_speed_mps", "best_distance_m",
              "best_duration_s", "best_speed_mps", "best_glide_s", "pump_count", "pg_pump_count", "detection",
              "sprint_100m_mps", "sprint_200m_mps", "sprint_300m_mps", "sprint_60s_mps", "total_distance_m")


def _utc(t) -> str | None:
    if t is None:
        return None
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# Datenschutz (Jan 12.11.2026: „kein lvl darf mehr daten uebertragen als dokumentiert und gewollt und noetig"):
# Stufe 1 schickt NUR diese Felder je Art; alles andere wird vor dem Log entfernt und laut gemeldet. Erweitern nur
# zusammen mit docs/federation/FORMATE.md, transparenz.tsx und FedStufen.tsx (Test: test_stufe1_nur_erlaubte_felder).
ERLAUBT: dict[str, set[str]] = {
    "session": {"session_uuid", "nutzer", "start", "sport", "ort", "spot", "url", "netzweit", "caption", "am_brett", "foil",
                "ausruestung", "herkunft", "erkennung", "auswertung", "rangliste", "kommentare_aus",
                "like_count", "comment_count", "quelle", "geraet", "ersatzbild", "bilder", "pumps_quelle", *_AR_FELDER},
    # `quelle`/`geraet`/`ersatzbild` (03.12.2026, nennung.py/ersatzbild.py): Herkunft und Geraet als feste Felder (je
    # hoechstens 40 Zeichen, ohne Links) und die Ersatzzeichnung der Plattform schon in Stufe 1 — Jan: „nur leaderboards,
    # aber mit gps-bild, das sollten wir in stufe 1 erlauben, wenn das jemand nicht will muss er ja keines mitschicken".
    # `rangliste: false` (21.11.2026): Fahrer ohne „Ja … weltweite Ranglisten", der NUR diesem Knoten ausdruecklich eine
    # Stufe gegeben hat — dort sichtbar, aber nie in Bestenlisten, Performance oder Events (sonst sahe jeder Knoten andere
    # Ranglisten). Fehlt das Feld, zaehlt der Eintrag (alle bisherigen und alle netzweiten).
    "nutzer": {"id", "name", "land", "avatar", "url", "global_aus", "netzweit", "supporter", "anbieter", "rangliste"},
    # AUFTRAG-2 (14.11.2026): Mitmachen an einem federationsweiten Event eines anderen Gastgebers
    "teilnahme": {"gastgeber", "event", "nutzer", "seit", "paket_hash", "netzweit"},
    "team": {"name", "logo", "farbe", "land", "mitglieder", "netz", "beschreibung", "beitritt"},   # netz/beschreibung/beitritt: Team im Netz (27.11.)
    "team_mitglied": {"team_heimat", "team", "nutzer", "name", "land", "avatar", "seit", "netzweit"},   # teams_beitritt.py (27.11.)
    # AUFTRAG-3 L3 (Befund 2): Erlaubt-Liste fuer JEDE Art
    "name": {"h"},                      # AUFTRAG-5 E1: Hash des Anzeigenamens (namen.name_hash)
    "konto": set(),                     # nur „gibt es" (bis 06.12.2026 Uebergang Protokoll 9: `alt` = alte Konto-Nummer)
    "spot": {"name", "zusatz", "lat", "lon", "sessions"},
    "spotnotiz": {"nutzer", "name", "avatar", "text", "spot", "lat", "lon", "likes", "aktualisiert"},
    # Likes + Kommentare netzweit (sozial_netz.py, 02.12.2026)
    "kommentar": {"session", "autor", "text", "antwort_auf", "zeit", "ursprung"},
    "kommentar_in": {"session", "nutzer", "name", "avatar", "text", "antwort_auf", "zeit"},
    "like_in": {"session", "nutzer", "name", "avatar", "anonym"},
    "meldung_in": {"session", "art", "kommentar", "note"},     # nur Pseudonym im Schluessel, nie Name/Konto-ID
}

_AR_GROSS = ("track_geojson", "segments_json", "sensitivity_json", "start_attempts_json", "accel_windows_json", "lage_json",
             "metrics_json", "track_preview", "hr_by_min_json", "hr_foil_json", "low_end_json", "sprint_json")


def _abs(url: str | None) -> str | None:
    if not url:
        return None
    return url if url.startswith("http") else konfig.basis_url() + (url if url.startswith("/") else "/" + url)


def _global_aus(u: models.User) -> bool:
    try:
        return bool((json.loads(u.settings_json) if u.settings_json else {}).get("global_events_aus"))
    except (ValueError, TypeError):
        return False


def _land(u: models.User) -> str | None:
    try:
        return ((json.loads(u.settings_json) if u.settings_json else {}).get("land") or "").upper() or None
    except (ValueError, TypeError):
        return None


from .netzprivat import FELDER as NETZ_FELDER  # noqa: E402  ort, uhrzeit, caption, foil, puls (01.12.2026)

# Herkunft einer Session (19.11.2026, Jan: „Herkunft und Erkennungs-Version im Netz-Eintrag"): woher die Aufnahme kam —
# aus der Session-Kennung, REST-Fahrer ueberschreiben mit „rest". Alle werden mit derselben Erkennung ausgewertet
# (`erkennung` = Version); eine „eigene Messung" ohne Datei gibt es noch nicht.
_HERKUNFT_PRAEFIX = {"fit": "datei", "imp": "datei", "garmin": "verknuepfung", "polar": "verknuepfung",
                     "coros": "verknuepfung", "suunto": "verknuepfung", "merge": "zusammengefuehrt"}


def herkunft(session_uuid: str, rest_fahrer: bool) -> str:
    if rest_fahrer:
        return "rest"
    return _HERKUNFT_PRAEFIX.get((session_uuid or "").split("-", 1)[0], "app")


def _anbieter(u) -> str | None:
    try:
        return ((json.loads(u.settings_json) if u.settings_json else {}).get("rest_anbieter") or None)
    except (ValueError, TypeError):
        return None


def _rest_bis(u) -> bool | int:
    """True = REST-Fahrer; int = in ein eigenes Konto umgewandelt (rest_konto.py, 02.12.2026) — Sessions bis zu dieser
    Session-ID kamen noch ueber REST und behalten die Herkunft „rest"; False = nie REST."""
    if _anbieter(u) is not None:
        return True
    try:
        uw = (json.loads(u.settings_json) if u.settings_json else {}).get("rest_umgewandelt") or {}
        return int(uw.get("bis_session") or 0)
    except (ValueError, TypeError, AttributeError):
        return False


def netz_privat(u) -> dict[str, bool]:
    """Netz-Privatsphaere (AUFTRAG-5 E7): was der Fahrer IM NETZ zeigt — WIRKSAM, also Knoten UND Fahrer (netzprivat.py,
    01.12.2026). Vorgabe an (Jan 01.12.2026: „sollte default alles auf shown stehen"); ohne netzweites Ja geht ohnehin
    nichts hinaus, und der Zustimmungsdialog zeigt die Felder vorausgewaehlt (NetzweitWahl.tsx)."""
    from .netzprivat import wirksam
    return wirksam(u)


def sichtbar(db: Session, session_id: int, partner=None) -> bool:
    """Steht diese Session im Grundaustausch (dieselbe Regel wie `aktueller_stand`)? Fuer alles, was Partner an einer
    Session tun duerfen (sozial.py, AUFTRAG-1 S4): was nicht im Netz steht, gibt es fuer Partner nicht."""
    z = community._community(db.query(S.id, S.user_id, S.sport_class), viewer_id=None, accel_only=False, sport="all",
                             nur_foiling=True).filter(S.id == session_id).first()
    if z is None:
        return False
    # R2-F6 (Review 2): dieselben Ausschluesse wie aktueller_stand — unter 16/Widerspruch, Sportarten-Filter des Betreibers,
    # ohne „Ja" nichts. Vorher blieb eine Session nach dem Widerruf weiter kommentier- und likebar. 06.12.2026 (Review H1):
    # die Ausnahme „ohne Ja, aber ausdrueckliche Freigabe je Partner (fed_freigabe stufe >= 2)" ist entfallen (`partner`
    # bleibt als Parameter fuer die Aufrufer).
    from .jugend import hat_ja, ist_jung
    from .sportarten import raus_filter
    u = db.get(U, z.user_id)
    if u is None or ist_jung(u) or not raus_filter(db)(z.sport_class):
        return False
    from .. import garmin_teilbar as _gt   # 09.12.2026: Garmin Connect ohne eigene Aufnahme steht nicht im Netz
    if _gt.an() and (_s := db.get(S, session_id)) is not None and _gt.teilbar(db, _s) is None:
        return False
    return hat_ja(u)


def aktueller_stand(db: Session, nur_nutzer: set[int] | None = None, *, ohne_ja: bool = True) -> tuple[dict[str, dict], dict[str, dict]]:
    """(sessions, nutzer): was jetzt weitergegeben wuerde, je Schluessel die Daten. `nur_nutzer`: nur diese Fahrer
    (inkrementeller Takt, Sync-Architektur Schritt 2) — None = alle (Vollabgleich). `ohne_ja=False`: auch Fahrer ohne
    „Ja … weltweite Ranglisten" (fuer die Bloecke, die nur an ausdruecklich freigegebene Knoten gehen, stufe2.ausgeben)."""
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1); seit 21.11.2026 auch ohne Ja
    gaeste |= jung_ids(db, ohne_ja=ohne_ja)    # AUFTRAG-5 E5: unter 16 verlaesst nichts den Knoten (wie Gaeste uebersprungen)
    # Speicher (Lauf 3, 12.11.2026): die grossen Textspalten der Analyse NICHT mitladen — Stufe 1 braucht nur die Kennzahlen
    # (_AR_FELDER). Vorher ~430 MB fuer 419 Sessions in jedem 20-s-Takt, die Testknoten liefen in den Swap.
    from sqlalchemy.orm import defer
    q = community._community(db.query(S, AR).options(*[defer(getattr(AR, c)) for c in _AR_GROSS]),
                             viewer_id=None, accel_only=False, sport="all", nur_foiling=True)
    if nur_nutzer is not None:
        q = q.filter(S.user_id.in_(nur_nutzer or {-1}))
    sessions: dict[str, dict] = {}
    nutzer_ids: set[int] = set()
    profil_verbirgt: dict[int, bool] = {}
    sid_zu_uuid: dict[int, str] = {}
    from .relay2 import zustimmung
    netzweit: dict[int, bool] = {}          # Relay-Stufe 2: Zustimmung je Nutzer (steht signiert im Beleg)
    netz_frei: dict[int, dict] = {}         # AUFTRAG-5 E7: Netz-Privatsphaere je Nutzer
    zeit_weg: dict[int, bool] = {}          # R2-F3: hide_time je Nutzer
    from .. import zeitverbergen
    rest_je: dict[int, bool] = {}           # REST-Fahrer (Herkunft „rest")
    from .sportarten import raus_filter
    sport_ok = raus_filter(db)              # Betreiber: nur diese Sportarten ins Netz (20.11.2026)
    zeilen = q.all()
    # Garmin Connect (09.12.2026, app/garmin_teilbar.py, Schalter FED_GARMIN_NUR_EIGENE): Sessions aus Garmin Connect gehen
    # nur mit der Auswertung der eigenen Aufnahme derselben Fahrt ins Netz; ohne eigene Aufnahme gar nicht (vorher
    # Weitergegebenes verschwindet dann per Loeschmarke). Metadaten und Nutzerinhalte bleiben die der sichtbaren Session.
    daten_von: dict[int, models.Session] = {}           # sichtbare id -> Session, aus der die Zahlen kommen
    from .. import garmin_teilbar as _gt
    _ersatz = _gt.ersatz_je_session(db, [s for s, _ in zeilen])
    if _ersatz:
        _eids = [e for e in _ersatz.values() if e]
        _ar_e = ({a.session_id: a for a in db.query(AR).options(*[defer(getattr(AR, c)) for c in _AR_GROSS])
                  .filter(AR.session_id.in_(_eids))} if _eids else {})
        _s_e = {x.id: x for x in db.query(S).filter(S.id.in_(_eids))} if _eids else {}
        _neu = []
        for s, ar in zeilen:
            if s.id not in _ersatz:
                _neu.append((s, ar))
                continue
            eid = _ersatz[s.id]
            if eid is None or eid not in _ar_e or eid not in _s_e:
                continue
            daten_von[s.id] = _s_e[eid]
            _neu.append((s, _ar_e[eid]))
        zeilen = _neu
    # Gemeinsame Auswertung (27.11.2026): womit jede Session gerechnet wurde (netzprofil) — reist signiert mit
    from . import netzprofil
    _dk = {s.id: daten_von[s.id].id if s.id in daten_von else s.id for s, _ in zeilen}     # Schluessel der Zahlen
    _fps_d = netzprofil.je_session(db, list(_dk.values()))
    fps = {sid: _fps_d[d] for sid, d in _dk.items() if d in _fps_d}
    from . import ersatzbild as _ersatz, nennung as _nennung      # Herkunft/Geraet + Ersatzzeichnung (03.12.2026)
    _sids = [s.id for s, _ in zeilen]
    nennungen = _nennung.je_session(db, _sids)
    abzeichen = _nennung.geraete_abzeichen(db, [s for s, _ in zeilen if s.id not in daten_von])
    if daten_von:   # Geraet der eigenen Aufnahme (die Uhr, auf der unsere App lief)
        _ab_e = _nennung.geraete_abzeichen(db, list(daten_von.values()))
        abzeichen.update({sid: _ab_e[e.id] for sid, e in daten_von.items() if e.id in _ab_e})
    ersatz = _ersatz.je_session(db, _sids)
    from . import formbild as _formbild                          # Bild der Fahrtform in Ebenen (03.12.2026)
    formbilder = _formbild.je_session(db, _sids)
    if daten_von:   # Formbild aus der Spur der eigenen Aufnahme (formbild.py rendert es unter deren id)
        _fb_e = _formbild.je_session(db, [e.id for e in daten_von.values()])
        for sid, e in daten_von.items():
            if e.id in _fb_e:
                formbilder[sid] = _fb_e[e.id]
            else:
                formbilder.pop(sid, None)
    fb_vorgabe = _formbild.knoten_vorgabe(db)
    from . import fremdpumps as _fremdpumps                      # Pumps laut Plattform (03.12.2026)
    fremd_pumps = _fremdpumps.je_session(db, _sids)
    fb_erlaubt: dict[int, bool] = {}
    komm_aus: dict[int, bool] = {}
    for s, ar in zeilen:
        if s.user_id in gaeste:
            continue        # Gaeste anderer Instanzen haben hier keine eigenen Sessions — sicherheitshalber
        if not sport_ok(s.sport_class):
            continue        # andere Sportart: nicht (mehr) im Netz -> Loeschmarke, falls sie vorher drin war
        if s.user_id not in profil_verbirgt:
            profil_verbirgt[s.user_id] = ortverbergen.profil_verbirgt(db.get(U, s.user_id))
        verborgen = ortverbergen.ist_verborgen(s, profil_verbirgt[s.user_id])
        # Protokoll 6 (R2-F3): Netz-Kennung statt session_uuid (kennung.py) — das Feld heisst weiter `session_uuid`
        kn = kennung.netz(s.id)
        d = {"session_uuid": kn, "nutzer": kennung.fahrer(s.user_id),     # Protokoll 9: Fahrer-Kennung statt Konto-Nr.
             "start": _utc(s.started_at),        # Format k1: immer UTC mit Z, Sekunden (bis 12.11.2026: Ortsversatz)
             "sport": s.sport_class or "pumpfoil",
             "ort": None if verborgen else (s.place_name or None),
             # Spot-Kennung (11.11.2026): Events/Team-Tafeln mit Spot-Beschraenkung beim Partner; verborgen -> keine
             "spot": None if verborgen or not s.spot_id else str(s.spot_id),
             # Kopfloser Knoten: keine Seite, auf die man verlinken koennte
             "url": None if konfig.kopflos() else f"{konfig.basis_url()}/sessions/{s.id}"}
        if s.user_id not in netzweit:
            netzweit[s.user_id] = zustimmung(db.get(U, s.user_id)) is True
        d["netzweit"] = netzweit[s.user_id]
        if s.user_id not in netz_frei:
            netz_frei[s.user_id] = netz_privat(db.get(U, s.user_id))
        nf = netz_frei[s.user_id]
        # AUFTRAG-5 E7 (Jan 14.11.2026, Netz-Privatsphaere, Vorgabe streng): ohne Freigabe „im Netz" kein Ort/Spot, Startzeit
        # nur auf die volle Stunde (Event-Zeitraeume bleiben so fast immer richtig), keine Bildunterschrift, kein Foil.
        if not nf["ort"]:
            d["ort"], d["spot"] = None, None
        if not nf["uhrzeit"] and s.started_at is not None:
            d["start"] = _utc(s.started_at.replace(minute=0, second=0, microsecond=0))
        # R2-F3 (Review 2): „Uhrzeit verbergen" (hide_time) gilt auch im Netz — wie lokal fuer andere: 12:00 Ortszeit des
        # Tages (Ortszeit nur, wenn der Ort raus darf; sonst UTC), vorher erfuhr das Netz die Stunde bzw. die exakte Zeit.
        if s.user_id not in zeit_weg:
            zeit_weg[s.user_id] = zeitverbergen.profil_verbirgt(db.get(U, s.user_id))
        if zeit_weg[s.user_id] and s.started_at is not None:
            tz = ortverbergen.ort_fuer_ausgabe(verborgen or not nf["ort"], s.place_name, s.place_lat, s.place_lon)[1]
            d["start"] = _utc(s.started_at + zeitverbergen.verschiebung(s.started_at, tz))
        # Bildunterschrift IMMER, auch bei verborgenem Ort (Jan 01.12.2026: „die caption bleibt an, immer, wer da einen ort
        # reinschreibt macht das selber") — ersetzt AUFTRAG-3 L2 Befund 5 (bei verborgenem Ort keine Caption).
        if s.caption:
            # Bildunterschrift steht lokal in jeder Feed-Kachel (SYNC-MATRIX Punkt 4). Bei verborgenem Ort NICHT: sie kann
            # den Ort verraten („heute am Steg in …") — AUFTRAG-3 L2, Befund 5.
            d["caption"] = s.caption
        # Baustein (5), 12.11.2026: Brett-Filter + Foil-Band auch fuer Partner-Daten. Beides steht lokal oeffentlich
        # (Session-Karte zeigt das Foil, Bestenlisten filtern danach) — gleicher Umfang wie die Community-Bestenlisten.
        if s.placement == "board":
            d["am_brett"] = True
        # 02.12.2026: „Kommentare aus" des Inhabers reist mit — andere Knoten schliessen den Kommentar-Kasten wie lokal
        if s.user_id not in komm_aus:
            from .. import kommentare as _komm
            komm_aus[s.user_id] = _komm.aus(db.get(U, s.user_id))
        if komm_aus[s.user_id]:
            d["kommentare_aus"] = True
        # Foil immer (Jan 01.12.2026: „das ist immer an, auch schon auf lvl1") — kein Netz-Schalter mehr
        if s.foil_id and (fo := db.get(models.Foil, s.foil_id)) is not None:
            d["foil"] = {"marke": fo.brand, "modell": fo.model, "groesse": fo.size,
                         "flaeche_cm2": fo.area_cm2, "spannweite_cm": fo.span_cm}
        # Stab, Mast, Brett wie das Foil in Stufe 1, immer (Jan 02.12.2026: „stufe 2 ausruestung senden wiederherstellen
        # … das ist lvl1"). Bis 01.12. reisten sie als `ausruestung` mit den Stufe-2-Details, am 01.12. gar nicht.
        a: dict = {}
        if getattr(s, "stab_id", None) and (st := db.get(models.Stab, s.stab_id)) is not None:
            a["stab"] = " ".join(x for x in (st.brand, st.model, st.size) if x)
        if getattr(s, "mast_len_cm", None):
            a["mast_cm"] = int(s.mast_len_cm)
        if getattr(s, "board_id", None) and (b := db.get(models.Board, s.board_id)) is not None and b.name:
            a["board"] = b.name
        if a:
            d["ausruestung"] = a
        for f in _AR_FELDER:
            v = getattr(ar, f, None)
            if v is not None:
                d[f] = v
        if s.user_id not in rest_je:
            rest_je[s.user_id] = _rest_bis(db.get(U, s.user_id))
        rb = rest_je[s.user_id]
        d["herkunft"] = herkunft((daten_von[s.id] if s.id in daten_von else s).session_uuid,
                                 rb is True or (type(rb) is int and 0 < s.id <= rb))
        # Pumps laut Plattform nur, wenn wir selbst keine Zahl haben — gekennzeichnet (pumps_quelle)
        if not d.get("pump_count") and (fp := fremd_pumps.get(s.id)) and fp["summe"] > 0:
            d["pump_count"], d["pumps_quelle"] = fp["summe"], fp["quelle"]
        if getattr(ar, "algo_version", None):
            d["erkennung"] = str(ar.algo_version)[:40]
        if fps.get(s.id):
            d["auswertung"] = fps[s.id]
        nn = nennungen.get(s.id) or {}
        if nn.get("quelle"):
            d["quelle"] = nn["quelle"]
        if (g := nn.get("geraet") or abzeichen.get(s.id)):
            d["geraet"] = g
        if (e := ersatz.get(s.id)):
            d["ersatzbild"] = _abs(e["url"])
        # Fahrtform nur, wenn die Plattform die Spur nicht zurueckhaelt: mit gps=false (nur Zeichnung) ist auch die Form
        # der Spur tabu — sonst ginge ueber das Bild hinaus, was die Plattform bewusst nicht teilt (03.12.2026)
        if s.user_id not in fb_erlaubt:
            fb_erlaubt[s.user_id] = _formbild.erlaubt(db, db.get(U, s.user_id), fb_vorgabe)
        gesperrt = (e and not e.get("gps", True)) or nn.get("gps") is False or not fb_erlaubt[s.user_id]
        if (fb := formbilder.get(s.id)) and not gesperrt:
            d["bilder"] = {e_: _abs(u) for e_, u in fb.items()}
        sessions[kn] = d
        sid_zu_uuid[s.id] = kn
        nutzer_ids.add(s.user_id)
    _zahlen_dazu(db, sessions, sid_zu_uuid)
    nutzer: dict[str, dict] = {}
    from .. import supporter as _sup
    sup = _sup.uebersicht(db, list(nutzer_ids)) if nutzer_ids else {}
    for u in db.query(U).filter(U.id.in_(nutzer_ids or {-1})):
        fk = kennung.fahrer(u.id)                            # Protokoll 9 (04.12.2026): nie die Konto-Nummer
        nutzer[fk] = {"id": fk, "name": u.display_name or "Foiler", "land": _land(u),
                      "avatar": _abs(u.avatar_url),
                      # Protokoll 9: kein Link auf /foiler/<Konto-Nr.> mehr (er verriete die Nummer); Feld bleibt, leer
                      "url": None,
                      "global_aus": _global_aus(u), "netzweit": zustimmung(u) is True}
        if (anb := _anbieter(u)):
            nutzer[fk]["anbieter"] = anb[:120]      # Kennzeichen „ueber <Anbieter>" (19.11.2026)
        st = sup.get(u.id) or {}
        if st.get("sichtbar") and st.get("stufe"):
            nutzer[fk]["supporter"] = int(st["stufe"])     # Abzeichen wie lokal neben dem Namen (Punkt 5)
    return sessions, nutzer



def _zahlen_dazu(db: Session, sessions: dict[str, dict], sid_zu_uuid: dict[int, str]) -> None:
    """Likes und sichtbare Kommentare je Session (fuer Karten beim Partner; die Kommentare selbst holt der Partner live,
    s. sozial.py). Kommentare wie lokal fuer einen unbeteiligten Betrachter gezaehlt."""
    from sqlalchemy import func
    from .. import kommentare
    if not sid_zu_uuid:
        return
    ids = list(sid_zu_uuid)
    likes = dict(db.query(models.SessionLike.session_id, func.count()).filter(models.SessionLike.session_id.in_(ids))
                 .group_by(models.SessionLike.session_id).all())
    kanz = kommentare.anzahl(db, ids, models.User(id=-1))
    for sid, uuid in sid_zu_uuid.items():
        if likes.get(sid):
            sessions[uuid]["like_count"] = int(likes[sid])
        if kanz.get(sid):
            sessions[uuid]["comment_count"] = int(kanz[sid])


def namen_stand(db: Session) -> dict[str, dict]:
    """Anzeigenamen (nur als Hash) der eigenen Konten MIT Ja — ohne Gast-/Schatten-Konten anderer Instanzen, ohne unter 16.

    01.12.2026 (Review B8 / audit-stufe5-relay L5, Jan: „wer nicht eingewilligt hat, von dem geht nichts raus"): der
    Audit las „alle Konten"; tatsaechlich nimmt `raus_ids` seit 21.11.2026 auch alle ohne Ja heraus (ohne_ja_ids) — das
    bleibt so und ist jetzt ausdruecklich (Test test_b8_namens_hashes_nur_mit_ja). Folge: die netzweite Namenspruefung
    (namen.frei) kennt nur Namen von Fahrern mit Ja; Doppelte mit anderen bleiben moeglich (Hinweis im Profil)."""
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + (seit 21.11.2026) alle ohne Ja
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))} | jung_ids(db)
    from .namen import name_hash        # AUFTRAG-5 E1: nur noch gehasht, ohne Anlagedatum
    return {kennung.fahrer(uid): {"h": name_hash(name)}
            for uid, name in db.query(U.id, U.display_name).filter(U.display_name.isnot(None))
            if uid not in gaeste and (name or "").strip()}


def konten_stand(db: Session) -> dict[str, dict]:
    """Eigene Konten MIT Ja (fed_global True), ohne Gaeste anderer Instanzen, nie unter 16 — ohne Inhalt, nur damit ihr
    Verschwinden als Loeschmarke `loeschung_konto` bei allen Partnern ankommt (Jan 11.11.2026: Kontoloeschung netzweit,
    DSGVO „Loeschung ist absolut").

    01.12.2026 (Grundsatz drei Wahlen, Audit A-L7: „ohne Ja geht nichts raus" galt hier nicht — die Liste nannte die
    Kennungen ALLER Konten): nur noch Konten mit Ja. Folgen, geprueft:
      * Loeschung eines Kontos mit Ja: verschwindet aus der Liste -> loeschung_konto wie bisher.
      * Widerruf: das Konto verschwindet ebenso -> loeschung_konto; der Partner loescht alles zu diesem Fahrer (Gast-Konto
        mit DMs/Kommentaren/Likes, Namen, Sessions, Teilnahmen, Event-Daten; endgueltige Event-Ergebnisse behalten Name
        und Wert, nur Bild und Session-Link fallen weg — wie bei einer Loeschung). Das ist gewollt: „Netzweit-Widerruf wie
        Loeschung" (28.11.2026), „ohne Einwilligung keine serveruebergreifende Interaktion". Spiegel/Backup (Stufe 3/4,
        die einzigen Daten, die nicht am Ja haengen) gibt es seit 01.12.2026 nicht mehr als Fahrer-Wahl (Freigaben >= 2
        umgestellt, stufe5.ziele leer, Reste raeumt stufe4.spiegeln ab); der Hot Swap (Stufe 5) repliziert die ganze
        Datenbank unabhaengig vom Stufe-1-Feed — eine Loeschmarke nimmt ihm nichts.
      * Loeschung NACH einem Widerruf: der Partner hat schon alles geloescht, nichts geht verloren. Neues Ja danach ->
        Konto wieder in der Liste; eine spaetere Loeschung schickt wieder loeschung_konto, auch ueber das Relay
        (relay2.anhaengen zaehlt nur Loeschmarken nach dem letzten netzweiten Eintrag als „schon da").
      * Konten, die nie Ja hatten: standen bis heute in der Liste, beim ersten Lauf nach dem Update geht fuer sie einmal
        loeschung_konto raus — beim Partner liegt zu ihnen ohnehin nichts (ausser alten Gast-Konten von vor dem 01.12.,
        die damit verschwinden; Gast-Anmeldung braucht seit 01.12. das Ja).
    Das Format ist unveraendert (Art `konto`/`loeschung_konto`): Partner behandeln den Widerruf wie eine Kontoloeschung."""
    from .jugend import jung_ids, ohne_ja_ids
    gaeste = ({uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
              | jung_ids(db) | ohne_ja_ids(db))
    return {kennung.fahrer(uid): {} for (uid,) in db.query(U.id) if uid not in gaeste}


def spotnotizen_stand(db: Session) -> dict[str, dict]:
    """Spot-Beschreibungen, wie sie lokal alle Angemeldeten sehen (nicht ausgeblendet, nicht leer, Konto sichtbar) —
    „Spots als gemeinsames Gut" (SYNC-MATRIX Punkt 6, 11.11.2026). Ohne Fotos/Likes; Moderation bleibt hier: wird eine
    Beschreibung ausgeblendet oder geloescht, geht die Loeschmarke raus."""
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1)
    from .relay2 import zustimmung
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))} | jung_ids(db)
    SN, SP = models.SpotNote, models.Spot
    from sqlalchemy import func as _f
    likes = dict(db.query(models.SpotNoteLike.note_id, _f.count(models.SpotNoteLike.id))
                 .group_by(models.SpotNoteLike.note_id).all())
    # 01.12.2026 (Review B3, „Ort aus gilt ueberall"): eine Spot-Beschreibung traegt Spot-Name und -Lage und verraet, wo
    # der Verfasser faehrt — nur von Fahrern, deren Ort im Netz zaehlen darf (netzprivat.ort_ids, inkl. Knoten-Sperre:
    # Knoten mit Ort aus gibt keine Spot-Lagen ins Netz). Die Live-Profilseite laesst sie ebenso weg (foiler.py).
    from .netzprivat import ort_ids
    mit_ort = ort_ids(db)
    out = {}
    for n, sp, u in (db.query(SN, SP, U).join(SP, SP.id == SN.spot_id).join(U, U.id == SN.user_id)
                     .filter(SN.hidden.isnot(True), SN.text.isnot(None), SN.text != "", SP.merged_into.is_(None),
                             U.hidden.isnot(True), U.blocked.isnot(True), U.social_allowed.isnot(False))):
        if u.id in gaeste or sp.lat is None or sp.lon is None:
            continue
        if zustimmung(u) is not True:
            continue        # 27.11.2026: ohne „netzweit"-Ja geht keine Beschreibung an andere Server (FedStufen „ohne Ja")
        if u.id not in mit_ort:
            continue        # 01.12.2026: Netz-„Ort aus" (Fahrer oder Knoten)
        fk = kennung.fahrer(u.id)
        out[f"{sp.id}:{fk}"] = {"nutzer": fk, "name": u.display_name or "Foiler",
                                  "avatar": _abs(u.avatar_url), "text": n.text[:4000],
                                  "spot": sp.name, "lat": round(sp.lat, 5), "lon": round(sp.lon, 5),
                                  "likes": int(likes.get(n.id, 0)),
                                  "aktualisiert": (n.updated_at or n.created_at).isoformat()
                                  if (n.updated_at or n.created_at) else None}
    return out


def teams_stand(db: Session) -> dict[str, dict]:
    """Freigegebene Teams (ohne das offizielle) mit freigegebenem Auftritt, deren Leitung die Team-Bedingungen
    angenommen hat (AUFTRAG-2, 14.11.2026). Zwei Umfaenge je angenommener Fassung (fedweit.TEAM_BEDINGUNG_FASSUNG):
      * Fassung 1 (nur fuer federationsweite Events): nur oeffentliche Teams, als Mitglieder NUR die, die an einem
        laufenden oder anstehenden federationsweiten Event mitmachen; ohne solche geht das Team nicht hinaus.
      * Fassung 2 (27.11.2026, Team im Netz): das Team geht immer hinaus (auch ohne Event, auch ohne „Bestenlisten
        oeffentlich" — die Leitung entscheidet), mit Beschreibung und allen aktiven Mitgliedern, die dieser
        Mitgliedschaft zugestimmt haben (fedweit.mitglied_zustimmungen), samt Anzeigename. `netz: true`.
    Nie: Gast-/Schatten-Konten anderer Knoten, unter 16 + Widerspruch, versteckte Konten."""
    from .. import teams as T
    from .fedweit import aktive_teilnehmer, angenommene_teams, mitglied_zustimmungen, team_netz_teams
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1)
    ok_teams, netz_teams = angenommene_teams(db), team_netz_teams(db)
    if not ok_teams:
        return {}
    aktiv = aktive_teilnehmer(db)
    zust = mitglied_zustimmungen(db) if netz_teams else set()
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))} | jung_ids(db)
    gaeste |= {uid for (uid,) in db.query(U.id).filter(U.hidden.is_(True))}     # R2-F16: versteckte Konten nicht
    og = T.offizielles_team_id(db)
    from .teams_beitritt import fremde_mitglieder
    fremd = fremde_mitglieder(db) if netz_teams else {}    # ueber das Netz beigetreten (teams_beitritt.py, 27.11.2026)
    M, Tm = models.TeamMitglied, models.Team
    out: dict[str, dict] = {}
    for t in (db.query(Tm).filter(Tm.id.in_(ok_teams), Tm.frei_am.isnot(None), Tm.geloescht_am.is_(None))
              .order_by(Tm.id).all()):
        netz = t.id in netz_teams
        if t.id == og or (not netz and not t.oeffentlich):
            continue
        a = T.auftritt(t, False)
        e = {"name": a["name"], "logo": _abs(a.get("logo_url")), "farbe": a.get("farbe"), "land": a.get("land"),
             "mitglieder": []}
        if netz:
            e["netz"] = True
            e["beschreibung"] = (a.get("beschreibung") or "")[:2000]
            e["beitritt"] = ("zu" if not t.anmeldungen_zulassen else "offen" if t.automatisch_akzeptieren else "anfrage")
        namen = {}
        if netz:
            ids = [uid for (uid,) in db.query(M.user_id).filter(M.team_id == t.id, M.status == "aktiv")]
            namen = dict(db.query(U.id, U.display_name).filter(U.id.in_(ids or [-1])).all())
        for mt in db.query(M).filter(M.team_id == t.id, M.status == "aktiv").order_by(M.user_id):
            if netz and mt.user_id in fremd and (t.id, mt.user_id) in zust:
                h, rid = fremd[mt.user_id]
                e["mitglieder"].append({"id": rid, "heimat": h, "primaer": False,
                                        "seit": mt.seit.isoformat() if mt.seit else None,
                                        "name": (namen.get(mt.user_id) or "")[:80],
                                        "rolle": mt.rolle if mt.rolle in ("leiter", "moderator") else "mitglied"})
                continue
            if mt.user_id in gaeste:
                continue
            if netz and (t.id, mt.user_id) not in zust:
                continue
            if not netz and mt.user_id not in aktiv:
                continue
            m = {"id": kennung.fahrer(mt.user_id), "primaer": bool(mt.primaer), "seit": mt.seit.isoformat() if mt.seit else None}
            if netz:
                m["name"] = (namen.get(mt.user_id) or "")[:80]
                m["rolle"] = mt.rolle if mt.rolle in ("leiter", "moderator") else "mitglied"
            e["mitglieder"].append(m)
        if netz or e["mitglieder"]:
            out[str(t.id)] = e
    return out


def spots_stand(db: Session) -> dict[str, dict]:
    """Spots wie die Spot-Karte sie allen Angemeldeten zeigt (community._spot_eintraege ohne Betrachter: ohne Sessions
    mit verborgenem Ort), nur echte Spots mit Id.

    01.12.2026 (Review B3 / audit-stufe1 L1, L2, L4; Jan: „Ort aus gilt auch fuer Spots und Heatmaps"): Zahl und
    Mittelpunkt kommen nur noch aus Sessions von Fahrern, deren Ort im Netz zaehlen darf (netzprivat.ort_ids: mit Ja, nie
    unter 16, keine Gaeste, Ort bei Fahrer UND Knoten an) und deren Sportart der Knoten ins Netz gibt (sportarten
    `raus`). Ein Spot ohne solche Sessions geht nicht (mehr) hinaus -> Loeschmarke. Knoten mit Ort aus: gar keine Spots.
    Name und Gewaesser kommen weiter aus der Spot-Karte; Sessions ohne Spot-Id (die die Karte per Namen einfaltet)
    zaehlen hier nicht mit.

    RUECKSCHLUSS Session -> Spot (L2: neue Session ohne Ort und die um 1 gestiegene Spot-Zahl im selben Ausgabelauf):
    Wir verzoegern oder runden NICHT, sondern lassen Fahrer mit Netz-„Ort aus" gar nicht mitzaehlen. Dann steigt eine
    Spot-Zahl nur durch Sessions, die ihren Spot ohnehin selbst im Netz tragen (`spot`-Feld der Session) — es gibt nichts
    zurueckzurechnen, auch nicht an ruhigen Spots und auch nicht ueber mehrere Laeufe. Rundung/Mindestzahl haette die
    Karte fuer alle verfaelscht und den Rueckschluss nur seltener gemacht; eine Verzoegerung verschiebt ihn nur.
    (Lokal verborgene Orte zaehlen wie bisher nicht — _verborgen_cond.)"""
    from sqlalchemy import func, not_
    from .netzprivat import ort_ids
    from .sportarten import lesen as _sport_lesen
    erlaubt = ort_ids(db)
    if not erlaubt:
        return {}
    q = (community._community(db.query(S.spot_id, func.avg(S.place_lat), func.avg(S.place_lon), func.count()),
                              None, False, "all")
         .filter(S.spot_id.isnot(None), S.place_lat.isnot(None), not_(community._verborgen_cond(db)),
                 S.user_id.in_(erlaubt)))
    raus = _sport_lesen(db)["raus"]
    if raus is not None:
        q = q.filter(func.coalesce(S.sport_class, "pumpfoil").in_(raus or ["-"]))
    je_spot = {sid: (lat, lon, n) for sid, lat, lon, n in q.group_by(S.spot_id).all()}
    if not je_spot:
        return {}
    marker = {sid: (a, b) for sid, a, b in db.query(models.Spot.id, models.Spot.marker_lat, models.Spot.marker_lon)
              .filter(models.Spot.id.in_(list(je_spot)), models.Spot.marker_lat.isnot(None),
                      models.Spot.marker_lon.isnot(None))}
    out = {}
    for e in community._spot_eintraege(db, None, False, "all"):
        sid = e.get("spot_id")
        if not sid or sid not in je_spot:
            continue
        lat, lon, n = je_spot[sid]
        lat, lon = marker.get(sid, (lat, lon))       # von Hand gesetzter Marker gilt wie auf der Karte
        if lat is None or lon is None:
            continue
        out[str(sid)] = {"name": e["spot"], "zusatz": e.get("water"), "lat": round(float(lat), 5),
                         "lon": round(float(lon), 5), "sessions": int(n)}
    return out


# ------------------------------------------------------------------ Heimat: ins Log
# ------------------------------------------------------------------ Herkunfts-Beleg je Session (Jan 12.11.2026)
# „bei sessions und leaderboards … welcher node die 'rekordzeit' behauptet hat, und das 'rogue nodes' da nichts
# einschleusen koennen ausser in ihrem eigenen namen": die HEIMAT signiert die Stufe-1-Kennzahlen jeder eigenen Session
# (kanonisches JSON inkl. heimat + session_uuid). Der Beleg reist mit — in die Partner-Kopie und in jede Bestenlisten-
# Zeile eines globalen Events, die ein ANDERER Knoten (Gastgeber) fuer diesen Fahrer ausweist. Jeder Empfaenger prueft
# gegen den Schluessel der Heimat (events.gastgeber_schluessel: direkt oder selbst bei ihr abgefragt).
def _beleg_inhalt(heimat: str, k: str, d: dict) -> str:
    from .kanon import text
    from .reihenfolge import jetzt
    return text({**{x: v for x, v in d.items() if x != "beleg"}, "heimat": heimat, "session_uuid": k, "signiert": jetzt()})


def beleg(k: str, d: dict) -> dict:
    import base64
    inhalt = _beleg_inhalt(konfig.instanz(), k, d)
    return {"inhalt": inhalt, "sig": base64.b64encode(konfig.privat().sign(inhalt.encode())).decode()}


def beleg_art(art: str, k: str, d: dict) -> dict:
    """Beleg fuer Nutzer-Eintraege und Loeschmarken (Relay-Stufe 2): Inhalt + heimat + art + schluessel, signiert."""
    import base64
    from .kanon import text
    from .reihenfolge import jetzt
    inhalt = text({**{x: v for x, v in d.items() if x != "beleg"}, "heimat": konfig.instanz(), "art": art, "schluessel": k,
                   "signiert": jetzt()})
    return {"inhalt": inhalt, "sig": base64.b64encode(konfig.privat().sign(inhalt.encode())).decode()}


def beleg_pruefen(b: dict | None, schluessel: str | None) -> dict | None:
    """Gepruefter Inhalt eines Belegs (dict mit heimat, session_uuid, Kennzahlen) oder None."""
    import base64
    if not b or not b.get("inhalt") or not b.get("sig") or not schluessel:
        return None
    try:
        konfig.lade_oeffentlich(schluessel).verify(base64.b64decode(b["sig"]), str(b["inhalt"]).encode())
        from .kanon import pruef_marke
        if not pruef_marke(str(b["inhalt"])):        # Marke jcs1 = Zusage kanonischer Bytes; gebrochen -> verworfen
            return None
        return json.loads(b["inhalt"])
    except Exception:  # noqa: BLE001
        return None


def _schluessel_marke() -> str:
    return (konfig.oeffentlich_b64() or "")[:16]


def ausgeben(db: Session, hash_fn, nur_nutzer: set[int] | None = None) -> tuple[int, dict[str, dict]]:
    """Aenderungen gegenueber dem letzten Stand ins Log. Gibt (neue Eintraege, aktueller Session-Stand) zurueck —
    den Stand braucht Stufe 2. Aufrufer haelt die Sperre und committet.
    `nur_nutzer` (Sync-Architektur Schritt 2): nur Sessions/Nutzer-Eintraege dieser Fahrer vergleichen — die in
    fed_geaendert markierten. Loeschmarken entstehen fuer ihre frueheren Eintraege (fed_ausgabe.nutzer_id), auch wenn
    Session oder Konto inzwischen hart geloescht sind. None = Vollabgleich (erster Lauf, auf Anforderung)."""
    from sqlalchemy import or_
    sessions, nutzer = aktueller_stand(db, nur_nutzer)
    q_alt = db.query(FedAusgabe).filter_by(stufe=STUFE)
    if nur_nutzer is not None:
        q_alt = q_alt.filter(or_(FedAusgabe.art.notin_(("session", "nutzer")), FedAusgabe.nutzer_id.in_(nur_nutzer or {-1})))
    alt = {(a.art, a.schluessel): a for a in q_alt}
    neu = 0

    def schreib(art: str, schluessel: str, daten: dict | None):
        nonlocal neu
        if daten is not None and art in ERLAUBT:
            fremd = set(daten) - ERLAUBT[art]
            if fremd:                       # Datenschutz: nie mehr als dokumentiert (FORMATE.md, Transparenz-Texte)
                log.error("Federation Stufe 1: nicht dokumentierte Felder %s in %s/%s — entfernt", sorted(fremd), art, schluessel)
                daten = {k: v for k, v in daten.items() if k in ERLAUBT[art]}
        if art == "session" and daten is not None:
            daten = {**daten, "beleg": beleg(schluessel, daten)}
        elif art == "nutzer" and daten is not None:
            daten = {**daten, "beleg": beleg_art("nutzer", schluessel, daten)}
        elif art in ERLAUBT and daten is not None:
            # R2-F25 (Protokoll 8): JEDE Art traegt einen Beleg der Heimat (vorher nur Session/Nutzer/Teilnahme)
            daten = {**daten, "beleg": beleg_art(art, schluessel, daten)}
        elif art.startswith("loeschung_"):
            daten = {"beleg": beleg_art(art, schluessel, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds")})}
            if art == "loeschung_teilnahme":
                daten["netzweit"] = True          # Rueckzug geht auch ins Relay-Log (anhaengen prueft, ob es dort lief)
        if art in ("nutzer", "session", "loeschung_session", "loeschung_nutzer", "teilnahme", "loeschung_teilnahme",
                   "loeschung_konto"):
            from .relay2 import anhaengen        # Relay-Stufe 2: eigene netzweite Eintraege (bzw. ihr Rueckzug)
            anhaengen(db, konfig.instanz(), art, schluessel, daten)
        elif art in RELAY_GEMEINGUT:
            from .relay2 import anhaengen        # Namen (Hash), Spots, Spot-Beschreibungen: federationsweit (27.11.2026)
            anhaengen(db, konfig.instanz(), art, schluessel, {**(daten or {}), "netzweit": True})
        elif art in ("team_mitglied", "loeschung_team_mitglied"):
            from .relay2 import anhaengen        # Beitritt zu einem Team eines anderen Knotens: federationsweit
            anhaengen(db, konfig.instanz(), art, schluessel, daten if art == "team_mitglied" else {**(daten or {}), "netzweit": True})
        elif art in ("team", "loeschung_team"):
            from .relay2 import team_anhaengen   # Team im Netz: federationsweit ueber das Relay (27.11.2026)
            team_anhaengen(db, konfig.instanz(), art, schluessel, daten)
        db.add(FedAenderung(art=art, schluessel=schluessel, stufe=STUFE,
                            daten_json=json.dumps(daten, default=str) if daten is not None else None))
        neu += 1

    namen, spots, teams, konten = namen_stand(db), spots_stand(db), teams_stand(db), konten_stand(db)
    notizen = spotnotizen_stand(db)
    from . import sozial_netz
    k_in, l_in, komm = sozial_netz.kommentar_in_stand(db), sozial_netz.like_in_stand(db), sozial_netz.kommentar_stand(db)
    meld = sozial_netz.meldung_in_stand(db)
    from .fedweit import teilnahme_stand
    teilnahmen = teilnahme_stand(db)
    from .teams_beitritt import stand as _tm_stand
    beitritte = _tm_stand(db)
    for art, menge in (("nutzer", nutzer), ("session", sessions), ("name", namen), ("spot", spots), ("team", teams),
                       ("konto", konten), ("spotnotiz", notizen), ("teilnahme", teilnahmen),
                       ("team_mitglied", beitritte), ("kommentar_in", k_in), ("like_in", l_in), ("kommentar", komm),
                       ("meldung_in", meld)):
        for k, d in menge.items():
            # Marker im Hash -> jeder Eintrag geht einmal neu raus: 1 = mit Beleg, 2 = Beleg k1 (kanonisch + signiert-Zeit)
            # Schluessel im Vergleichswert: nach einem Schluesselwechsel gilt jeder Beleg als geaendert und wird neu signiert
            # ausgegeben (Lauf 6: 381 Nutzer-Belege von node5 trugen noch die Signatur des alten Schluessels)
            # Marke `_relay` (27.11.2026): Namen, Spots, Spot-Beschreibungen gehen einmal neu hinaus, damit direkte
            # Partner sie (mit Beleg) ins Relay weiterreichen koennen
            h = hash_fn({**d, "_beleg": 2, "_k": _schluessel_marke()} if art in ("session", "nutzer")
                        else {**d, "_relay": 1} if art in RELAY_GEMEINGUT else d)
            a = alt.get((art, k))
            nid = kennung.fahrer_lokal_id(d["nutzer"] if art == "session" else d["id"]) if art in ("session", "nutzer") else None
            if a is None:
                db.add(FedAusgabe(art=art, schluessel=k, stufe=STUFE, hash=h, nutzer_id=nid))
                schreib(art, k, d)
            else:
                if nid is not None and a.nutzer_id != nid:
                    a.nutzer_id = nid                # Altbestand (vor Schritt 2) bzw. Besitzerwechsel nachtragen
                if a.hash != h:
                    a.hash = h
                    schreib(art, k, d)
    for art, menge in (("session", sessions), ("nutzer", nutzer), ("name", namen), ("spot", spots), ("team", teams),
                       ("konto", konten), ("spotnotiz", notizen), ("teilnahme", teilnahmen),
                       ("team_mitglied", beitritte), ("kommentar_in", k_in), ("like_in", l_in), ("kommentar", komm),
                       ("meldung_in", meld)):
        for (a_art, k), a in alt.items():
            if a_art == art and k not in menge:
                db.delete(a)
                if art == "konto" and k.isdigit():
                    # Protokoll 9 (04.12.2026): alter Schluessel = Konto-Nummer. KEINE Loeschmarke — der Partner wuerde das
                    # Gast-Konto dieses Fahrers samt DMs/Kommentaren loeschen; das Konto lebt unter der Kennung weiter.
                    continue
                schreib(f"loeschung_{art}", k, None)
    return neu, sessions


# ------------------------------------------------------------------ Partner: einspielen
def _dt(s: str | None):
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def _nutzer(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=k).first()
    if d is None:
        # Loeschmarke „nutzer" heisst NUR: der Fahrer hat gerade keine community-sichtbare Session mehr (versteckt,
        # alles geloescht, …) — NICHT, dass sein Konto weg ist. Bis 11.11.2026 wurde hier sein Gast-Konto gesperrt und
        # die Zeile geloescht (falsch: er konnte danach z. B. nicht mehr schreiben). Jetzt: nur seine Sessions weg; die
        # Kontoloeschung kommt als eigenes Signal `loeschung_konto` (_konto_weg). Die Zeile bleibt, wenn an ihr ein
        # Gast-Konto haengt — sie markiert es als Gast (namen_stand/konten_stand duerfen es nicht als eigenes melden).
        db.query(FedFremdSession).filter_by(partner_id=p.id, remote_user_id=k).delete()
        if n is not None and not n.user_id:
            db.delete(n)
        return
    if d.get("beleg") is not None:
        b = beleg_pruefen(d["beleg"], p.schluessel)
        if b is None or b.get("heimat") != p.instanz or b.get("art") != "nutzer" or b.get("schluessel") != k:
            log.warning("Federation: Nutzer %s von %s mit ungueltigem Beleg — ignoriert", k, p.instanz)
            return
        d = {**{x: v for x, v in b.items() if x not in ("heimat", "art", "schluessel", "kanon", "signiert")}, "beleg": d["beleg"]}
    elif getattr(p, "nur_relay", False):
        return                              # weitergereicht ohne Beleg: nie
    if n is None:
        n = FedFremdNutzer(partner_id=p.id, remote_id=k)
        db.add(n)
    n.display_name = (d.get("name") or "")[:80] or None
    n.land = (d.get("land") or "")[:8] or None
    from .avatare import lokal
    n.avatar_url = lokal(db, (d.get("avatar") or "")[:400] or None)      # Bild lokal, nie Fremd-Link (avatare.py)
    n.global_aus = bool(d.get("global_aus"))
    n.supporter = int(d["supporter"]) if isinstance(d.get("supporter"), int) else None
    n.anbieter = (str(d.get("anbieter"))[:120] if d.get("anbieter") else None)
    n.aktualisiert_at = datetime.now(timezone.utc)
    if n.user_id:   # Gast-/Schatten-Konto zeigt dasselbe Bild (Kommentare, Chat, Bestenlisten) — Jan 11.11.2026
        gast = db.get(models.User, n.user_id)
        if gast is not None and n.avatar_url and gast.avatar_url != n.avatar_url:
            gast.avatar_url = n.avatar_url


def _session(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    if d is not None:
        from .sportarten import rein_ok
        if not rein_ok(db, d.get("sport")):
            d = None        # Betreiber nimmt diese Sportart nicht an (20.11.2026): wie geloescht, nicht weiterreichen
    from . import kennung
    if d is not None and not kennung.gehoert(k, p.instanz):
        # (Loeschmarken gelten auch fuer fremd geformte Schluessel: eine Zeile loescht ohnehin nur ihre eigene Heimat)
        # R2-F28 (Protokoll 8): die Kennung muss zur Heimat gehoeren — sonst koennte ein Partner eine fremde Kennung als
        # Erster anmelden und die echte Session der anderen Heimat hier blockieren
        log.warning("Federation: Session-Kennung %s passt nicht zu %s — ignoriert", k[:40], p.instanz)
        return
    f = db.query(FedFremdSession).filter_by(session_uuid=k).first()
    if f is not None and f.partner_id != p.id:
        log.warning("Federation: session_uuid %s kommt von %s, gehoert aber %s — ignoriert", k, p.instanz, f.partner_id)
        return
    if d is None:
        if f:
            db.delete(f)
        return
    if db.query(models.Session.id).filter_by(session_uuid=k).first():
        log.warning("Federation: session_uuid %s gibt es hier schon lokal — von %s ignoriert", k, p.instanz)
        return
    if d.get("beleg") is not None:
        b = beleg_pruefen(d["beleg"], p.schluessel)
        if b is None or b.get("session_uuid") != k or b.get("heimat") != p.instanz or str(b.get("nutzer")) != str(d.get("nutzer")):
            log.warning("Federation: Session %s von %s mit ungueltigem Beleg — ignoriert", k, p.instanz)
            return
        d = {**{x: v for x, v in b.items() if x not in ("heimat", "session_uuid", "kanon", "signiert") and x in ERLAUBT["session"]},
             "beleg": d["beleg"]}   # es gilt das Signierte (R2-F12: nur dokumentierte Felder)
    elif getattr(p, "nur_relay", False):
        return                              # weitergereicht ohne Beleg: nie
    from . import stichtag
    if not stichtag.session_ok(p, d.get("start")):
        if f:                               # Empfaenger haelt nie mehr, als der Stichtag der Verbindung erlaubt
            db.delete(f)
        return
    neu = f is None
    if neu:
        f = FedFremdSession(partner_id=p.id, session_uuid=k)
        db.add(f)
    if not neu:
        # REST-Ereignis „aenderung.session" (01.12.2026, Audit REST L14): der Eintrag hat sich inhaltlich geaendert (z. B.
        # Ort/Uhrzeit nachtraeglich verborgen, Foil/Sportart/Bildunterschrift) — Anbieter mit Kopie holen neu ab. Der Beleg
        # allein (neu signiert, gleicher Inhalt) zaehlt nicht.
        try:
            alt = {x: v for x, v in json.loads(f.daten_json or "{}").items() if x != "beleg"}
        except ValueError:
            alt = {}
        jetzt_ = {x: v for x, v in d.items() if x != "beleg"}
        if alt != jetzt_:
            from .ereignisse import melden
            melden(db, "aenderung.session", {"heimat": p.instanz, "session_uuid": k,
                                             "felder": sorted(x for x in set(alt) | set(jetzt_) if alt.get(x) != jetzt_.get(x))})
    f.remote_user_id = str(d.get("nutzer") or "")
    f.started_at = _dt(d.get("start"))
    f.sport = d.get("sport")
    f.stufe = 2 if f.details_json else 1
    f.daten_json = json.dumps(d)
    f.aktualisiert_at = datetime.now(timezone.utc)
    if neu:
        db.flush()
        from .stufe2 import wartende_anwenden      # Details, die vor ihrer Session kamen (20.11.2026)
        wartende_anwenden(db, p, k)



def _name(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    from .modelle import FedFremdName
    n = db.query(FedFremdName).filter_by(partner_id=p.id, remote_id=k).first()
    if d is None:
        if n:
            db.delete(n)
        return
    if n is None:
        n = FedFremdName(partner_id=p.id, remote_id=k)
        db.add(n)
    n.name, n.name_klein = "", str(d.get("h") or "")[:80]    # AUFTRAG-5 E1: nur der Hash (R2-F12: kein Klartext mehr)
    n.seit = None


def _spot(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    from .modelle import FedFremdSpot
    s = db.query(FedFremdSpot).filter_by(partner_id=p.id, remote_id=k).first()
    if d is None:
        if s:
            db.delete(s)
        return
    try:
        lat, lon = float(d["lat"]), float(d["lon"])
    except (KeyError, TypeError, ValueError):
        return
    if s is None:
        s = FedFremdSpot(partner_id=p.id, remote_id=k)
        db.add(s)
    s.name = str(d.get("name") or "")[:120]
    s.zusatz = (str(d.get("zusatz") or "")[:120]) or None
    s.lat, s.lon, s.sessions = lat, lon, int(d.get("sessions") or 0)


def _team(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    from .modelle import FedFremdTeam
    t = db.query(FedFremdTeam).filter_by(partner_id=p.id, remote_id=k).first()
    if d is None:
        if t:
            db.delete(t)
        return
    if t is None:
        t = FedFremdTeam(partner_id=p.id, remote_id=k)
        db.add(t)
    from .avatare import lokal
    d = dict(d, logo=lokal(db, d.get("logo")))                  # Wappen lokal (avatare.py)
    t.daten_json = json.dumps(d)


def _rueckruf_fahrer(db: Session, p: FedPartner, k: str) -> None:
    """REST-Ereignis „rueckruf.fahrer" mit den Sessions, die damit wegfallen (vor dem Loeschen gesammelt)."""
    uuids = [u for (u,) in db.query(FedFremdSession.session_uuid).filter_by(partner_id=p.id, remote_user_id=k).limit(1000)]
    if uuids or db.query(FedFremdNutzer.id).filter_by(partner_id=p.id, remote_id=k).first():
        from .ereignisse import melden
        melden(db, "rueckruf.fahrer", {"heimat": p.instanz, "fahrer": k, "sessions": uuids})


def _konto_weg(db: Session, p: FedPartner, k: str) -> None:
    """Konto bei der Heimat geloescht -> hier ALLES zu diesem Fahrer weg: Gast-/Schatten-Konto ueber die normale
    Kontoloeschung (DMs, Kommentare, Likes, Bilder … — app/loeschung.py), dazu Name, Sessions, Spiegel und
    verschluesselte Backup-Bloecke. Wiederholbar (zweimal angewendet = gleicher Stand).
    Seit 01.12.2026 kommt die Marke auch beim Widerruf der Einwilligung (konten_stand fuehrt nur Konten mit Ja)."""
    import shutil
    from . import stufe3, stufe4
    from .anmeldung import gast_mail
    from .modelle import (FedFremdName, FedFremdSpotNotiz, FedSicherungEin, FedSicherungSchluessel, FedSpiegelEin,
                          FedSpiegelKonto)
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=k).first()
    uid = n.user_id if n else None
    gast = db.get(models.User, uid) if uid else db.query(models.User).filter_by(email=gast_mail(k, p.instanz)).first()
    try:  # AUFTRAG-2 3.8: endgueltige federationsweite Ergebnisse -> Platzhalter; Teilnahmen weg
        from .fedweit import konto_weg_fremd
        konto_weg_fremd(db, p, k)
    except Exception:  # noqa: BLE001
        log.exception("Federation: Platzhalter fuer geloeschtes Partner-Konto nicht gesetzt")
    db.query(FedFremdSession).filter_by(partner_id=p.id, remote_user_id=k).delete()
    db.query(FedFremdName).filter_by(partner_id=p.id, remote_id=k).delete()
    db.query(FedFremdSpotNotiz).filter_by(partner_id=p.id, remote_user=k).delete()
    # 01.12.2026 (Review A10): auch der verpackte Sicherungsschluessel + Notfall-Hash (blieben sonst nach der Loeschung)
    for M in (FedSicherungEin, FedSicherungSchluessel, FedSpiegelEin, FedSpiegelKonto):
        db.query(M).filter_by(partner_id=p.id, remote_user=k).delete()
    if n is not None:
        db.delete(n)
    db.flush()
    if k.isdigit():
        for ordner in (stufe3._ordner(p.id, k), stufe4._ordner(p.id, k)):
            shutil.rmtree(ordner, ignore_errors=True)
    if gast is not None:
        from ..loeschung import konto_loeschen
        konto_loeschen(db, gast)          # committet selbst, Dateien danach
    log.info("Federation: Konto %s von %s geloescht (Gast-Konto: %s)", k, p.instanz, bool(gast))


def _spotnotiz(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    from .modelle import FedFremdSpotNotiz
    n = db.query(FedFremdSpotNotiz).filter_by(partner_id=p.id, schluessel=k[:90]).first()
    if d is None:
        if n:
            db.delete(n)
        return
    try:
        lat, lon = float(d["lat"]), float(d["lon"])
    except (KeyError, TypeError, ValueError):
        return
    text = str(d.get("text") or "").strip()[:4000]
    if not text:
        return
    if n is None:
        n = FedFremdSpotNotiz(partner_id=p.id, schluessel=k[:90])
        db.add(n)
    from .avatare import lokal
    n.remote_user = str(d.get("nutzer") or "")[:40]
    n.name = (str(d.get("name") or "")[:80]) or None
    n.avatar_url = lokal(db, (d.get("avatar") or "")[:400] or None)
    n.text, n.lat, n.lon = text, lat, lon
    n.likes = int(d.get("likes") or 0)
    n.aktualisiert = (str(d.get("aktualisiert") or "")[:40]) or None


def _s2(p) -> bool:
    from .details_netz import partner_s2
    return partner_s2(p)


def beleg_gilt(p: FedPartner, art: str, k: str, d: dict | None) -> bool:
    """R2-F25 (Protokoll 8): jeder Stufe-1-Eintrag (auch Loeschmarken, Namen, Spots, Teams, Konten, Notizen) braucht einen
    Beleg genau dieser Heimat fuer genau diese Art und diesen Schluessel. Kein Rueckfall auf unsignierte Eintraege."""
    b = beleg_pruefen((d or {}).get("beleg"), p.schluessel) if isinstance(d, dict) else None
    if b is None or b.get("heimat") != p.instanz:
        return False
    if art == "session":
        return b.get("session_uuid") == k
    return b.get("art") == art and b.get("schluessel") == k


def einspielen(db: Session, p: FedPartner, art: str, k: str, d: dict | None) -> bool:
    """False nur, wenn der Eintrag als aelter/schon bekannt verworfen wurde (Relay-Stufe 2 reicht ihn dann nicht weiter)."""
    from .reihenfolge import pruefen as _reihe
    if not _reihe(db, p, art, k, d):
        return False                        # aelterer oder schon bekannter Beleg (wieder eingespielt): ohne Wirkung
    if not beleg_gilt(p, art, k, d):
        log.warning("Federation: %s/%s von %s ohne gueltigen Heimat-Beleg — ignoriert", art, k[:40], p.instanz)
        return False
    if isinstance(d, dict) and art in ERLAUBT and art != "session":
        # R2-F25: es gilt das Signierte (Felder aus dem Beleg, nicht aus dem ungepruefen Begleittext)
        b = beleg_pruefen(d.get("beleg"), p.schluessel)
        if b is not None:
            d = {**{x: v for x, v in b.items() if x in ERLAUBT[art]}, "beleg": d["beleg"]}
    if isinstance(d, dict) and art in ERLAUBT:
        # R2-F12 (Review 2): auch beim EMPFANG nur die dokumentierten Felder, fuer JEDE Art (vorher landete alles, was ein
        # Partner schickte, in daten_json und Anzeigen). Fruehere Formen (z. B. `name` im Klartext) gelten nicht mehr.
        d = {x: v for x, v in d.items() if x in ERLAUBT[art] or x == "beleg"}
    if art in ("spotnotiz", "loeschung_spotnotiz"):
        _spotnotiz(db, p, k, d if art == "spotnotiz" else None)
        return True
    from . import sozial_netz
    if art in sozial_netz.ARTEN:                    # Likes + Kommentare netzweit (02.12.2026)
        if art.startswith("loeschung_") and getattr(p, "nur_relay", False):
            from .relay2 import _tombstone_ok
            if not _tombstone_ok(p, art, k, d):
                return False
        sozial_netz.einspielen(db, p, art, k, d)
        if not getattr(p, "nur_relay", False):      # von einem direkten Partner: ins eigene Relay-Log (federationsweit)
            from .relay2 import anhaengen
            anhaengen(db, p.instanz, art, k, {**(d or {}), "netzweit": True})
        return True
    if art == "konto":
        return True                       # nur „gibt es"; zaehlt erst, wenn es verschwindet
    if art == "loeschung_konto":
        if getattr(p, "nur_relay", False):
            from .relay2 import _tombstone_ok
            if not _tombstone_ok(p, art, k, d):
                return False
        _rueckruf_fahrer(db, p, k)
        _konto_weg(db, p, k)
        if not getattr(p, "nur_relay", False):       # AUFTRAG-3 L4: Kontoloeschung eines direkten Partners weiterreichen
            from .relay2 import anhaengen
            anhaengen(db, p.instanz, art, k, d)
        return True
    if art in ("teilnahme", "loeschung_teilnahme"):
        if art == "loeschung_teilnahme" and getattr(p, "nur_relay", False):
            from .relay2 import _tombstone_ok
            if not _tombstone_ok(p, art, k, d):
                return False
        from .fedweit import teilnahme_einspielen
        teilnahme_einspielen(db, p, k, d if art == "teilnahme" else None)
    elif art in ("team", "loeschung_team"):
        _team(db, p, k, d if art == "team" else None)
    elif art in ("team_mitglied", "loeschung_team_mitglied"):
        from .details_netz import partner_s2
        if not getattr(p, "nur_relay", False) and not partner_s2(p):
            return True             # Beitritt nur ueber Stufe 2 (27.11.2026): von einem Stufe-1-Partner ohne Wirkung
        if art == "loeschung_team_mitglied" and getattr(p, "nur_relay", False):
            from .relay2 import _tombstone_ok
            if not _tombstone_ok(p, art, k, d):
                return False
        from .teams_beitritt import einspielen as _tm
        _tm(db, p, k, d if art == "team_mitglied" else None)
    elif art in ("name", "loeschung_name"):
        _name(db, p, k, d if art == "name" else None)
    elif art in ("spot", "loeschung_spot"):
        _spot(db, p, k, d if art == "spot" else None)
    elif art == "nutzer":
        _nutzer(db, p, k, d)
    elif art == "loeschung_nutzer":
        _rueckruf_fahrer(db, p, k)
        _nutzer(db, p, k, None)
    elif art == "session":
        _session(db, p, k, d)
    elif art == "loeschung_session":
        if db.query(FedFremdSession.id).filter_by(session_uuid=k, partner_id=p.id).first():
            from .ereignisse import melden          # REST-Anbieter: Anzeige entfernen (19.11.2026)
            melden(db, "rueckruf.session", {"heimat": p.instanz, "session_uuid": k})
        _session(db, p, k, None)
    # Relay-Stufe 2: was ein DIREKTER Partner uns gibt, kommt (mit Zustimmung + Beleg) ins eigene Relay-Log
    if art in ("nutzer", "session", "loeschung_nutzer", "loeschung_session", "teilnahme", "loeschung_teilnahme",
               "loeschung_konto") \
            and not getattr(p, "nur_relay", False):
        db.flush()                          # Sitzung ohne Autoflush: sonst sieht die Abfrage die neue Zeile nicht
        if art == "session" and not db.query(FedFremdSession.id).filter_by(session_uuid=k, partner_id=p.id).first():
            return True                          # abgelehnt (Beleg) oder Kollision
        if art == "nutzer" and not db.query(FedFremdNutzer.id).filter_by(partner_id=p.id, remote_id=k).first():
            return True
        if art == "teilnahme":
            from .modelle import FedFremdTeilnahme
            if not db.query(FedFremdTeilnahme.id).filter_by(partner_id=p.id, schluessel=k[:300]).first():
                return True                      # Beleg ungueltig -> nicht weiterreichen
        from .relay2 import anhaengen
        anhaengen(db, p.instanz, art, k, d)
    elif art in RELAY_GEMEINGUT and not getattr(p, "nur_relay", False):
        from .relay2 import anhaengen            # Namen/Spots/Beschreibungen eines direkten Partners weiterreichen
        anhaengen(db, p.instanz, art, k, {**(d or {}), "netzweit": True})
    elif art in ("team_mitglied", "loeschung_team_mitglied") and not getattr(p, "nur_relay", False) and _s2(p):
        from .relay2 import anhaengen            # Beitritt eines Partner-Fahrers weiterreichen (27.11.2026, nur Stufe 2)
        anhaengen(db, p.instanz, art, k, d if art == "team_mitglied" else {**(d or {}), "netzweit": True})
    elif art in ("team", "loeschung_team") and not getattr(p, "nur_relay", False):
        from .relay2 import team_anhaengen       # Team im Netz eines direkten Partners weiterreichen (27.11.2026)
        team_anhaengen(db, p.instanz, art, k, d)
    return True
