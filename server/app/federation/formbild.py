"""Bild der Fahrtform je Session in Stufe 1, in Ebenen (03.12.2026).

Jan, 03.12.2026: „dann sollten wir auf lvl1 genauso immer ein bild des gps-tracks uebertragen oder?" / „ja genau, nur die
form der fahrt, text entsprechend anpassen, und vielleicht doch erweitern so dass wir auch unterschiedliche 'layer' als
unterschiedliche bilder haben, also z.b. mit flying sprint 100m / 1min / carves".

  * Nur die FORM der LAEUFE (On-Foil-Strecken): Linie auf transparentem Grund, keine Karte, keine Koordinaten, keine
    Zeiten, nichts zwischen den Laeufen (seit RENDER_V 2, Jan: „nur runs, und nichts anderes ... auch nicht ausgegraut").
  * Ebenen (je ein eigenes Bild, nur wenn es sie gibt): `form`, `sprint_100m` und `sprint_60s` (bestes Sprint-Fenster der
    Session hervorgehoben), `carves` (erkannte Carves wie /sessions/{id}/carves).
  * Erzeugt im Abgleich-Takt (Schritt „formbilder", hoechstens N je Takt), nicht bei jeder Ausgabe; neu, wenn sich die
    Auswertung, der Zuschnitt oder die Ort-Sichtbarkeit aendert. Abgelegt als WebP unter media/fed-form/.
  * Stufe 1 traegt `bilder` = {Ebene: Adresse bei der Heimat}; der Empfaenger holt lokale Kopien wie Fotos (medien.lokal)
    und zeigt sie, wo es keine Karte gibt (Partner ohne Stufe 2). Eine Ersatzzeichnung der Plattform hat Vorrang.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

log = logging.getLogger(__name__)

ORDNER = "fed-form"
EBENEN = ("form", "sprint_100m", "sprint_60s", "carves")
# Kachel-Minibild (03.12.2026, Jan: „lass uns mal die gps-bilder auch in den kacheln anzeigen"): klein mit dicken Linien,
# nur die Laeufe, einfarbig — die Liste nimmt es als Maske und faerbt es in der Farbe des Modus/Knotens
MINI = "mini"
ALLE = EBENEN + (MINI,)
RENDER_V = 2                     # hochzaehlen, wenn sich das Aussehen aendert -> alle neu
JE_TAKT = 15
BREITE = 1000
_CYAN, _GRAU, _AMBER, _MAGENTA = (34, 211, 238), (148, 163, 184), (245, 158, 11), (232, 121, 249)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedSessionFormbild(Base):
    __tablename__ = "fed_session_formbild"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stand: Mapped[str] = mapped_column(String(40))
    bilder_json: Mapped[str] = mapped_column(Text, default="{}")      # {Ebene: Dateiname}
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def tabelle_anlegen(conn) -> None:
    FedSessionFormbild.__table__.create(bind=conn, checkfirst=True)


def _stand(s, ar, nur_laeufe: bool) -> str:
    roh = json.dumps([RENDER_V, ar.algo_version, ar.num_runs, ar.foiling_distance_m, s.trim_start_ms, s.trim_end_ms,
                      bool(nur_laeufe)], default=str)
    return hashlib.sha256(roh.encode()).hexdigest()[:40]


def je_session(db: Session, session_ids) -> dict[int, dict[str, str]]:
    """{session_id: {Ebene: "/media/fed-form/…"}}."""
    ids = sorted({int(i) for i in session_ids})
    if not ids:
        return {}
    out = {}
    for z in db.query(FedSessionFormbild).filter(FedSessionFormbild.session_id.in_(ids)):
        try:
            b = json.loads(z.bilder_json or "{}")
        except ValueError:
            b = {}
        if b:
            out[z.session_id] = {e: f"/media/{ORDNER}/{d}" for e, d in b.items() if e in ALLE}
    return out


# ------------------------------------------------------------------ Zeichnen
def _projektion(punkte: list[list[float]], breite: int = BREITE):
    BREITE = breite                                            # noqa: N806 — lokale Breite (Minibild)
    lat0 = sum(p[1] for p in punkte) / len(punkte)
    k = math.cos(math.radians(lat0))
    xs = [p[0] * k for p in punkte]
    ys = [p[1] for p in punkte]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    hoehe = int(min(max(BREITE * h / w, BREITE * 0.42), BREITE))
    rand = max(6, BREITE // 25)
    m = min((BREITE - 2 * rand) / w, (hoehe - 2 * rand) / h)
    ox = (BREITE - w * m) / 2
    oy = (hoehe - h * m) / 2

    def f(p):
        return (ox + (p[0] * k - x0) * m, hoehe - (oy + (p[1] - y0) * m))
    return f, hoehe


def _bild(laeufe, paddeln, hervor: list[list[list[float]]] | None, farbe, gedimmt: bool, breite: int = BREITE,
          linie_lauf: int = 5) -> bytes:
    from PIL import Image, ImageDraw
    alle = [p for l in laeufe for p in l] + [p for p in (paddeln or [])] + [p for h in (hervor or []) for p in h]
    f, hoehe = _projektion(alle, breite)
    BREITE_ = breite
    S = 2                                                      # doppelt zeichnen, dann verkleinern (glatte Linien)
    img = Image.new("RGBA", (BREITE_ * S, hoehe * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def linie(pkt, rgb, alpha, breite):
        if len(pkt) >= 2:
            d.line([(x * S, y * S) for x, y in (f(p) for p in pkt)], fill=(*rgb, alpha), width=breite * S, joint="curve")

    if paddeln:
        linie(paddeln, _GRAU, 140, 2)
    for l in laeufe:
        linie(l, _CYAN, 120 if gedimmt else 255, linie_lauf)
    for h in hervor or []:
        linie(h, farbe, 255, 8)
    if breite == BREITE:                                       # Startpunkt nur im grossen Bild
        erster = (laeufe[0] if laeufe else paddeln)[0]
        x, y = f(erster)
        d.ellipse(((x - 7) * S, (y - 7) * S, (x + 7) * S, (y + 7) * S), fill=(*_CYAN, 255))
    img = img.resize((BREITE_, hoehe), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=82, method=6)
    return buf.getvalue()


def rendern(db: Session, s, ar, nur_laeufe: bool, nur_mini: bool = False) -> dict[str, bytes]:
    """{Ebene: WebP} fuer eine Session (leer, wenn es keine Laeufe mit Spur gibt). `nur_mini`: nur das Kachel-Minibild
    (Nachruesten ohne die teuren Ebenen neu zu rechnen)."""
    from . import stufe2
    try:
        gj = json.loads(ar.track_geojson) if isinstance(ar.track_geojson, str) else ar.track_geojson
        segs = json.loads(ar.segments_json or "[]")
    except (ValueError, TypeError):
        return {}
    alle = stufe2._koordinaten(gj) if gj else []
    if len(alle) < 2:
        return {}
    tempo = stufe2._lauf_tempo(ar.track_geojson if isinstance(ar.track_geojson, str) else json.dumps(gj), segs, False, s,
                               ar.sprint_json)
    laeufe = [[p[:2] for p in l.get("p") or []] for l in tempo]
    laeufe = [l for l in laeufe if len(l) >= 2]
    if not laeufe:
        return {}
    mini = {MINI: _bild(laeufe, None, None, _CYAN, False, breite=160, linie_lauf=5)}
    if nur_mini:
        return mini
    # Nur die Laeufe (On-Foil), nichts dazwischen — auch nicht grau (Jan 03.12.2026). `nur_laeufe` (verborgener Ort)
    # ist damit immer erfuellt, bleibt aber Teil des Stands.
    paddeln = None
    out = {**mini, "form": _bild(laeufe, paddeln, None, _CYAN, False)}
    for kz in ("sprint_100m", "sprint_60s"):
        best = None
        for l in tempo:
            sp = (l.get("sprints") or {}).get(kz)
            if sp and len(sp.get("pkt") or []) >= 2 and (best is None or sp["wert"] > best["wert"]):
                best = sp
        if best:
            out[kz] = _bild(laeufe, paddeln, [best["pkt"]], _AMBER, False)
    try:
        from .. import models
        from ..api.sessions import get_carves
        inhaber = db.get(models.User, s.user_id)
        arcs = get_carves(s.id, user=inhaber, db=db).get("arcs") or [] if inhaber is not None else []
        bogen = [[[p[1], p[0]] for p in a] for a in arcs if len(a) >= 2]   # [lat, lon, g] -> [lon, lat]
        if bogen:
            out["carves"] = _bild(laeufe, paddeln, bogen, _MAGENTA, False)
    except Exception:  # noqa: BLE001 — Carves sind eine Zugabe; ohne Rohdaten eben keine Ebene
        log.debug("Formbild: keine Carves fuer Session %s", s.id, exc_info=True)
    return out


# ------------------------------------------------------------------ Wer will das Bild im Netz? (03.12.2026)
# Jan: einmalig im Profil statt je Session; dazu eine Vorgabe des Knotens (ein Plattform-Partner zeigt seinen Fahrern
# standardmaessig nur die Zeichnung) und je Session `gps=false` beim Upload. Wirksam: Session-Angabe gps=false sperrt
# immer; sonst die Wahl des Fahrers; ohne eigene Wahl die Vorgabe des Knotens (Standard: an).
VORGABE_SCHLUESSEL = "fahrtbild_vorgabe"
FAHRER_SCHLUESSEL = "fed_fahrtbild"


def knoten_vorgabe(db: Session) -> bool:
    from .auftritt import _lesen
    try:
        return _lesen(db, VORGABE_SCHLUESSEL, True) is not False
    except Exception:  # noqa: BLE001 — Tabelle fehlt (frischer Knoten/Tests)
        return True


def fahrer_wahl(u) -> bool | None:
    try:
        v = (json.loads(u.settings_json) if u is not None and u.settings_json else {}).get(FAHRER_SCHLUESSEL)
    except (ValueError, TypeError):
        return None
    return v if isinstance(v, bool) else None


def erlaubt(db: Session, u, vorgabe: bool | None = None) -> bool:
    w = fahrer_wahl(u)
    return w if w is not None else (knoten_vorgabe(db) if vorgabe is None else vorgabe)


def fahrer_setzen(db: Session, u, an: bool | None, weg: str = "web", details: dict | None = None,
                  beim_ja: bool = False) -> dict:
    """an=None: zurueck auf die Vorgabe des Knotens. Traegt die wirksame Wahl ins Einwilligungs-Register (Art
    `netz:fahrtbild`, wie Ort/Startzeit/Puls). Markiert den Fahrer fuer den Abgleich. Committet."""
    from . import geaendert
    from .register import eintragen
    vorher = erlaubt(db, u)
    try:
        d = json.loads(u.settings_json) if u.settings_json else {}
    except (ValueError, TypeError):
        d = {}
    if an is None:
        d.pop(FAHRER_SCHLUESSEL, None)
    else:
        d[FAHRER_SCHLUESSEL] = bool(an)
    u.settings_json = json.dumps(d)
    nachher = erlaubt(db, u)
    if beim_ja or nachher != vorher or an is None:
        eintragen(db, u.id, "netz:fahrtbild", "erteilt" if nachher else "widerrufen",
                  {**(details or {}), **({"vorgabe_knoten": True} if an is None else {})} or None, weg=weg,
                  auch_ohne_vorher=True)
    geaendert.nutzer_markieren(db, [u.id])
    db.commit()
    return stand(db, u)


def knoten_setzen(db: Session, admin_id: int, an: bool) -> bool:
    from sqlalchemy import text
    from .auftritt import InstEinstellung
    e = db.get(InstEinstellung, VORGABE_SCHLUESSEL) or InstEinstellung(schluessel=VORGABE_SCHLUESSEL, wert_json="true")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(bool(an)), admin_id, _jetzt()
    db.add(e)
    db.execute(text("INSERT INTO fed_geaendert (user_id, at) VALUES (0, now()) "       # alle neu ausgeben
                    "ON CONFLICT (user_id) DO UPDATE SET at = excluded.at"))
    db.commit()
    return bool(an)


def stand(db: Session, u) -> dict:
    return {"an": erlaubt(db, u), "eigen": fahrer_wahl(u), "vorgabe": knoten_vorgabe(db)}


# ------------------------------------------------------------------ Takt
def _speichern(daten: bytes) -> str:
    from ..config import get_settings
    name = hashlib.sha256(daten).hexdigest()[:32] + ".webp"
    ziel = get_settings().media_dir / ORDNER / name
    if not ziel.is_file():                  # neu schreiben + tauschen, nie an Ort und Stelle (media ist hardgelinkt)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_suffix(".tmp")
        tmp.write_bytes(daten)
        tmp.replace(ziel)
    return name


def nachziehen(db: Session, je_takt: int = JE_TAKT) -> int:
    """Fehlende oder veraltete Formbilder fuer Sessions erzeugen, die ins Netz gehen (Fahrer mit Ja). -> Anzahl neu."""
    from sqlalchemy.orm import load_only
    from .. import models, ortverbergen
    from .relay2 import zustimmung
    from .stufe1 import netz_privat
    from . import geaendert
    S, AR, U = models.Session, models.AnalysisResult, models.User
    # Einmal je Fassung alles neu ausgeben (03.12.2026): bis c0286016 markierte ein fertiges Bild den Fahrer nicht —
    # die schon gerenderten Bilder standen deshalb bei den Partnern noch nicht im Stufe-1-Eintrag
    from ..config import get_settings
    marke = get_settings().data_dir / f"fed-formbild-v{RENDER_V}-ausgegeben"
    if not marke.exists():
        from sqlalchemy import text
        db.execute(text("INSERT INTO fed_geaendert (user_id, at) VALUES (0, now()) "      # 0 = „alles pruefen"
                        "ON CONFLICT (user_id) DO UPDATE SET at = excluded.at"))
        db.commit()
        marke.touch()
    ja: dict[int, bool] = {}
    alt = {z.session_id: z for z in db.query(FedSessionFormbild)}
    zeilen = (db.query(S, AR).join(AR, AR.session_id == S.id)
              .options(load_only(AR.id, AR.algo_version, AR.num_runs, AR.foiling_distance_m))
              .filter(S.deleted.isnot(True) | _garmin_eigene(S), AR.num_runs > 0)
              .order_by(S.started_at.desc().nullslast()).all())   # neueste zuerst: frische Sessions sofort, Altbestand danach
    n = 0
    for s, ar in zeilen:
        if s.user_id not in ja:
            u = db.get(U, s.user_id)
            ja[s.user_id] = bool(u is not None and zustimmung(u) is True)
        if not ja[s.user_id]:
            continue
        u = db.get(U, s.user_id)
        nur_laeufe = ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(u)) or not netz_privat(u)["ort"]
        st = _stand(s, ar, nur_laeufe)
        z = alt.get(s.id)
        nur_mini = False
        if z is not None and z.stand == st:
            try:
                vorhanden = json.loads(z.bilder_json or "{}")
            except ValueError:
                vorhanden = {}
            if not vorhanden or MINI in vorhanden:
                continue
            nur_mini = True                                    # Altbestand vor dem Minibild: nur das nachruesten
        if n >= je_takt * (4 if nur_mini else 1):
            break
        ar_voll = db.get(AR, ar.id)
        db.refresh(ar_voll)
        try:
            neu = {e: _speichern(b) for e, b in rendern(db, db.get(S, s.id), ar_voll, nur_laeufe, nur_mini).items()}
            bilder = {**vorhanden, **neu} if nur_mini else neu
        except Exception:  # noqa: BLE001 — eine kaputte Session haelt den Takt nicht auf
            log.exception("Formbild: Session %s", s.id)
            bilder = vorhanden if nur_mini else {}
        if z is None:
            z = FedSessionFormbild(session_id=s.id)
            db.add(z)
        z.stand, z.bilder_json, z.at = st, json.dumps(bilder), _jetzt()
        db.commit()
        geaendert.nutzer_markieren(db, [s.user_id])           # sonst geht der neue Stufe-1-Eintrag erst beim Vollabgleich raus
        db.commit()
        n += 1
    return n


def _garmin_eigene(S):
    """Garmin Connect (09.12.2026, app/garmin_teilbar.py): das Formbild fuer das Netz kommt aus der Spur der eigenen
    Aufnahme derselben Fahrt — die ist ausgeblendet, wird hier aber mit gerendert (nur mit Schalter)."""
    from sqlalchemy import and_, exists, false
    from sqlalchemy.orm import aliased
    from .. import garmin_teilbar
    if not garmin_teilbar.an():
        return false()
    G = aliased(S)
    return and_(S.merged_into.isnot(None), ~S.session_uuid.like("garmin-%"),
                exists().where(and_(G.id == S.merged_into, G.deleted.isnot(True), G.session_uuid.like("garmin-%"))))


def aufraeumen(db: Session) -> int:
    """Dateien in media/fed-form/, auf die keine Zeile mehr zeigt (aelter als 1 Tag), loeschen."""
    import time
    from ..config import get_settings
    ordner = get_settings().media_dir / ORDNER
    if not ordner.is_dir():
        return 0
    benutzt = set()
    for (bj,) in db.query(FedSessionFormbild.bilder_json):
        try:
            benutzt |= set(json.loads(bj or "{}").values())
        except ValueError:
            continue
    grenze, n = time.time() - 86400, 0
    for f in ordner.iterdir():
        if f.is_file() and f.suffix == ".webp" and f.name not in benutzt and f.stat().st_mtime < grenze:
            f.unlink(missing_ok=True)
            n += 1
    return n
