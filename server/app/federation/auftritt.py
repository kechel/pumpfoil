"""Instanz-Auftritt: Aussehen, Betreiber/Impressum und Inhalte je Instanz.

Jan, 10.11.2026: „koennen wir schon das layout individuell anpassen auf anderen nodes? … farben / padding /
linienstaerken / radien der kaesten, anderes logo, schriftarten … die texte auf der startseite … wie in einem blog …
die nerd-artikel … sowie das impressum sollten dann einstellbar werden". Ohne Federation (FED_INSTANZ leer) nimmt
das Web seine eingebauten Standards.

Daten:
  inst_einstellung  schluessel -> JSON   name | betreiber | design | schalter | plattform
  inst_seite        (slug, sprache) -> Markdown; art: start | nerd | seite | impressum | datenschutz
  Dateien (Logo, Favicon, Schrift) unter MEDIA_DIR/inst/, URL steht im Design.

Oeffentlich:  GET /api/inst/auftritt, GET /api/inst/seite/{slug}?lang=
Admin:        PUT /api/inst/einstellung/{schluessel}, POST /api/inst/datei/{art}, PUT/DELETE /api/inst/seite
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..api.deps import current_admin
from ..config import get_settings
from ..db import Base, get_db

router = APIRouter(prefix="/api/inst", tags=["instanz"])

SCHLUESSEL = ("name", "betreiber", "design", "schalter", "plattform")
ARTEN = ("start", "nerd", "seite", "impressum", "datenschutz")
# Dateien: erlaubte Endungen je Art (kein SVG: koennte Skript enthalten), Hoechstgroesse
DATEI_ARTEN = {"logo_dunkel": ("png", "webp", "jpg", "jpeg"), "logo_hell": ("png", "webp", "jpg", "jpeg"),
               "favicon": ("png", "ico"), "schrift": ("woff2", "woff"), "bild": ("png", "webp", "jpg", "jpeg"),
               # Plattform-Kennung fuer andere Knoten (plattform.py, 27.11.2026) — bewusst eigene Bilder, nicht das Layout-Logo
               "plattform_logo": ("png", "webp", "jpg", "jpeg"), "plattform_icon": ("png", "webp", "jpg", "jpeg"),
               "plattform_logo_hell": ("png", "webp", "jpg", "jpeg"), "plattform_icon_hell": ("png", "webp", "jpg", "jpeg"),
               # Schaufenster des Knotens (Popup in der Mesh-Ansicht, 01.12.2026) — wird beim Upload auf Web-Mass gebracht
               "plattform_werbung": ("png", "webp", "jpg", "jpeg"), "plattform_werbung_breit": ("png", "webp", "jpg", "jpeg")}
MAX_DATEI = 3 * 1024 * 1024
MAX_DATEI_ART = {"plattform_werbung": 10 * 1024 * 1024, "plattform_werbung_breit": 10 * 1024 * 1024}   # Exporte aus Grafikprogrammen; landet danach bei <= 1 MB
_FARBE = re.compile(r"^\d{1,3} \d{1,3} \d{1,3}$")      # „r g b" wie die CSS-Variablen der Grautoene


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class InstEinstellung(Base):
    __tablename__ = "inst_einstellung"
    schluessel: Mapped[str] = mapped_column(String(40), primary_key=True)
    wert_json: Mapped[str] = mapped_column(Text)
    geaendert_von: Mapped[int | None] = mapped_column(Integer)
    geaendert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class InstSeite(Base):
    __tablename__ = "inst_seite"
    __table_args__ = (UniqueConstraint("slug", "sprache", name="uq_inst_seite"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), index=True)
    sprache: Mapped[str] = mapped_column(String(8))
    art: Mapped[str] = mapped_column(String(16))
    titel: Mapped[str] = mapped_column(String(160))
    md: Mapped[str] = mapped_column(Text)
    pos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sichtbar: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    geaendert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def _lesen(db: Session, k: str, standard):
    e = db.get(InstEinstellung, k)
    try:
        return json.loads(e.wert_json) if e else standard
    except ValueError:
        return standard


# ------------------------------------------------------------------ Pruefen
def _design_pruefen(d: dict) -> dict:
    """Nur bekannte Felder, Werte in sinnvollen Grenzen — alles andere faellt weg (kein CSS-Einschleusen)."""
    aus: dict = {}
    for gruppe in ("akzent", "grau_dunkel", "grau_hell"):
        g = d.get(gruppe)
        if isinstance(g, dict):
            aus[gruppe] = {str(k): v for k, v in g.items() if str(k).isdigit() and isinstance(v, str) and _FARBE.match(v)}
    zahlen = {"radius": (0, 32), "linie": (0, 4), "basis": (12, 20)}
    for k, (lo, hi) in zahlen.items():
        if d.get(k) is not None:
            try:
                aus[k] = max(lo, min(hi, float(d[k])))
            except (TypeError, ValueError):
                pass
    for k in ("logo_dunkel", "logo_hell", "favicon", "schrift"):
        v = d.get(k)
        if isinstance(v, str) and v.startswith("/media/inst/") and ".." not in v:
            aus[k] = v
    if isinstance(d.get("schrift_name"), str):
        aus["schrift_name"] = re.sub(r"[^A-Za-z0-9 _-]", "", d["schrift_name"])[:40]
    return aus


def _betreiber_pruefen(d: dict) -> dict:
    felder = ("name", "anschrift", "email", "telefon", "verantwortlich", "zusatz")
    return {k: str(d.get(k) or "")[:500] for k in felder}


def _schalter_pruefen(d: dict) -> dict:
    return {"nerd_eingebaut": bool(d.get("nerd_eingebaut", True)), "start_eigen": bool(d.get("start_eigen", False)),
            "landing_eingebaut_zeigen": bool(d.get("landing_eingebaut_zeigen", True)),
            # 07.12.2026 (Jan: „wo stelle ich ab, dass man sich als user registrieren kann?" — node5 nur zum Lesen):
            # keine neuen Konten (Registrierung mit Passwort und erste Anmeldung per Google/Apple/Facebook), Webseite und
            # Anmeldung bestehender Konten bleiben. Gaeste anderer Knoten und REST-Fahrer des Betreibers sind keine
            # Registrierung und bleiben moeglich.
            "registrierung_aus": bool(d.get("registrierung_aus", False))}


def registrierung_offen(db: Session) -> bool:
    """Duerfen sich hier neue Konten anlegen? Ohne Federation immer (pumpfoil.org); kopflos nie; sonst Schalter."""
    from . import konfig
    if not konfig.aktiv():
        return True
    if konfig.kopflos():
        return False
    return not _schalter_pruefen(_lesen(db, "schalter", {}) or {})["registrierung_aus"]


# ------------------------------------------------------------------ Oeffentlich
@router.get("/auftritt")
def auftritt(db: Session = Depends(get_db)) -> dict:
    """Alles, was das Web beim Start braucht. Ohne Eintraege: leere Werte -> eingebaute Standards."""
    seiten = (db.query(InstSeite.slug, InstSeite.art, InstSeite.titel, InstSeite.pos, InstSeite.sprache)
              .filter(InstSeite.sichtbar.is_(True)).order_by(InstSeite.pos, InstSeite.slug).all())
    je: dict[str, dict] = {}
    for slug, art, titel, pos, sprache in seiten:
        x = je.setdefault(slug, {"slug": slug, "art": art, "pos": pos, "titel": {}})
        x["titel"][sprache] = titel
    betr = _lesen(db, "betreiber", {})
    return {"eigen": True, "name": _lesen(db, "name", ""), "design": _lesen(db, "design", {}),
            "schalter": _schalter_pruefen(_lesen(db, "schalter", {})),
            "betreiber_gesetzt": bool((betr or {}).get("name")), "seiten": list(je.values()),
            # Livegang (02.12.2026): pumpfoil.org behaelt sein eingebautes Impressum (konfig.impressum_eingebaut)
            "impressum_eingebaut": __import__("app.federation.konfig", fromlist=["x"]).impressum_eingebaut()}


@router.get("/seite/{slug}")
def seite(slug: str, lang: str = "de", db: Session = Depends(get_db)) -> dict:
    """Seite in der gewuenschten Sprache, sonst Englisch, sonst Deutsch, sonst irgendeine."""
    rows = db.query(InstSeite).filter_by(slug=slug, sichtbar=True).all()
    if not rows:
        raise HTTPException(404, "Seite unbekannt")
    nach = {r.sprache: r for r in rows}
    r = nach.get(lang) or nach.get(lang.split("-")[0]) or nach.get("en") or nach.get("de") or rows[0]
    out = {"slug": r.slug, "art": r.art, "titel": r.titel, "md": r.md, "sprache": r.sprache}
    if r.art == "impressum":
        out["betreiber"] = _lesen(db, "betreiber", {})
    return out


@router.get("/impressum")
def impressum(lang: str = "de", db: Session = Depends(get_db)) -> dict:
    """Betreiber + Impressum-/Datenschutz-Seiten. `gesetzt: false` -> das Web zeigt einen Platzhalter statt der
    eingebauten pumpfoil.org-Angaben (ein fremder Betreiber darf nie mit SmartKomm im Impressum erscheinen)."""
    betr = _lesen(db, "betreiber", {})
    teile = {}
    for art in ("impressum", "datenschutz"):
        rows = db.query(InstSeite).filter_by(art=art, sichtbar=True).all()
        nach = {r.sprache: r for r in rows}
        r = nach.get(lang) or nach.get("en") or nach.get("de") or (rows[0] if rows else None)
        if r:
            teile[art] = {"titel": r.titel, "md": r.md}
    return {"gesetzt": bool(betr.get("name")), "betreiber": betr, **teile}


# ------------------------------------------------------------------ Admin
@router.get("/admin")
def admin_alles(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return {k: _lesen(db, k, {} if k != "name" else "") for k in SCHLUESSEL} | {
        "seiten": [{"id": s.id, "slug": s.slug, "sprache": s.sprache, "art": s.art, "titel": s.titel, "md": s.md,
                    "pos": s.pos, "sichtbar": s.sichtbar} for s in db.query(InstSeite).order_by(InstSeite.art, InstSeite.pos, InstSeite.slug)]}


@router.put("/einstellung/{schluessel}")
def einstellung_setzen(schluessel: str, body: dict = Body(...), admin: models.User = Depends(current_admin),
                       db: Session = Depends(get_db)) -> dict:
    if schluessel not in SCHLUESSEL:
        raise HTTPException(404, "unbekannt")
    wert = body.get("wert")
    if schluessel == "name":
        wert = str(wert or "")[:60]
    elif schluessel == "design":
        wert = _design_pruefen(wert or {})
    elif schluessel == "betreiber":
        wert = _betreiber_pruefen(wert or {})
    elif schluessel == "schalter":
        wert = _schalter_pruefen(wert or {})
    elif schluessel == "plattform":
        from .plattform import _STAND, pruefen as _plattform_pruefen
        wert = _plattform_pruefen(wert or {})
        _STAND["t"] = 0.0                      # /fed/v1/info zeigt den neuen Stand sofort (sonst bis 60 s)
    e = db.get(InstEinstellung, schluessel) or InstEinstellung(schluessel=schluessel, wert_json="null")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(wert), admin.id, _jetzt()
    db.add(e)
    db.commit()
    return {"schluessel": schluessel, "wert": wert}


@router.post("/datei/{art}")
async def datei(art: str, file: UploadFile = File(...), admin: models.User = Depends(current_admin)) -> dict:
    if art not in DATEI_ARTEN:
        raise HTTPException(404, "unbekannte Art")
    endung = (file.filename or "").rsplit(".", 1)[-1].lower()
    if endung not in DATEI_ARTEN[art]:
        raise HTTPException(400, f"erlaubt: {', '.join(DATEI_ARTEN[art])}")
    grenze = MAX_DATEI_ART.get(art, MAX_DATEI)
    roh = await file.read(grenze + 1)
    if len(roh) > grenze:
        raise HTTPException(413, f"hoechstens {grenze // (1024 * 1024)} MB")
    kopf = {"png": b"\x89PNG", "jpg": b"\xff\xd8", "jpeg": b"\xff\xd8", "webp": b"RIFF", "woff2": b"wOF2", "woff": b"wOFF",
            "ico": b"\x00\x00\x01\x00"}[endung]
    if not roh.startswith(kopf):
        raise HTTPException(400, "Dateiinhalt passt nicht zur Endung")
    if art in ("plattform_werbung", "plattform_werbung_breit"):
        from .plattform import KANTEN, werbung_web
        try:
            roh, endung = werbung_web(roh, KANTEN[art.removeprefix("plattform_")]), "webp"
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
    ziel = get_settings().media_dir / "inst"
    ziel.mkdir(parents=True, exist_ok=True)
    name = f"{art}-{secrets.token_hex(8)}.{endung}"
    (ziel / name).write_bytes(roh)
    return {"url": f"/media/inst/{name}"}


@router.put("/seite")
def seite_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    slug = str(body.get("slug") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
        raise HTTPException(400, "slug: Kleinbuchstaben, Ziffern, Bindestrich")
    sprache = str(body.get("sprache") or "de")[:8]
    art = body.get("art")
    if art not in ARTEN:
        raise HTTPException(400, f"art: {', '.join(ARTEN)}")
    s = db.query(InstSeite).filter_by(slug=slug, sprache=sprache).first() or InstSeite(slug=slug, sprache=sprache)
    s.art, s.titel = art, str(body.get("titel") or slug)[:160]
    s.md = str(body.get("md") or "")[:200_000]
    s.pos = int(body.get("pos") or 0)
    s.sichtbar = bool(body.get("sichtbar", True))
    s.geaendert_at = _jetzt()
    db.add(s)
    db.commit()
    return {"id": s.id, "slug": s.slug, "sprache": s.sprache}


@router.delete("/seite/{seite_id}")
def seite_loeschen(seite_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    s = db.get(InstSeite, seite_id)
    if s is None:
        raise HTTPException(404, "unbekannt")
    db.delete(s)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ PWA-Manifest und App-Icons je Instanz
# Bis 11.11.2026 installierte sich jede Instanz als „Pumpfoil" mit dem Cyan-Icon (beim Build fest). Jetzt liefern diese
# Routen — vor der allgemeinen Auslieferung von web/dist eingehaengt — Manifest und Icons aus dem Auftritt: Name, Farben,
# Icons aus dem hochgeladenen Favicon (beim ersten Abruf skaliert, unter media/inst/icons/ gemerkt). Ohne eigenen
# Auftritt (pumpfoil.org, oder kein Favicon gesetzt) die eingebauten Dateien wie bisher.
datei_router = APIRouter(tags=["instanz"])
_ICONS = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180, "favicon-32.png": 32, "favicon-16.png": 16}


def _eingebaut(name: str):
    from fastapi.responses import FileResponse
    p = get_settings().web_dist / name
    if not p.is_file():
        raise HTTPException(404, "Not Found")
    return FileResponse(p, headers={"Cache-Control": "no-cache"})


def _rgb_hex(v: str | None, standard: str) -> str:
    try:
        r, g, b = (int(x) for x in (v or "").split())
        return f"#{r:02x}{g:02x}{b:02x}"
    except ValueError:
        return standard


@datei_router.get("/manifest.webmanifest")
def manifest(db: Session = Depends(get_db)):
    from fastapi.responses import Response
    design, name = _lesen(db, "design", {}) or {}, _lesen(db, "name", "") or ""
    if not design.get("favicon") and not name:
        return _eingebaut("manifest.webmanifest")
    grund = _rgb_hex((design.get("grau_dunkel") or {}).get("950"), "#020617")
    m = {"name": name or "Pumpfoil", "short_name": (name or "Pumpfoil")[:12], "description": "Pump-Foil-Sessions auswerten",
         "start_url": "/", "scope": "/", "display": "standalone", "background_color": grund, "theme_color": grund,
         "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                   {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
    return Response(json.dumps(m, ensure_ascii=False), media_type="application/manifest+json",
                    headers={"Cache-Control": "no-cache"})


def _icon_route(dateiname: str, kante: int):
    def icon(db: Session = Depends(get_db)):
        from fastapi.responses import FileResponse
        fav = (_lesen(db, "design", {}) or {}).get("favicon")
        quelle = get_settings().media_dir / fav[len("/media/"):] if isinstance(fav, str) and fav.startswith("/media/inst/") else None
        if quelle is None or not quelle.is_file():
            return _eingebaut(dateiname)
        ziel = get_settings().media_dir / "inst" / "icons" / f"{quelle.stem}-{kante}.png"
        if not ziel.is_file():
            from PIL import Image
            ziel.parent.mkdir(parents=True, exist_ok=True)
            bild = Image.open(quelle).convert("RGBA")
            bild = bild.resize((kante, kante), Image.LANCZOS)
            tmp = ziel.with_suffix(".tmp")
            bild.save(tmp, "PNG")
            tmp.replace(ziel)
        return FileResponse(ziel, media_type="image/png", headers={"Cache-Control": "no-cache"})
    icon.__name__ = f"icon_{kante}_{dateiname.split('.')[0].replace('-', '_')}"
    return icon


def design_css(d: dict) -> str:
    """Python-Fassung von web/src/federation/auftritt.ts designCss — BEIDE gleich halten (Test vergleicht die Ausgabe).
    Werte kommen aus _design_pruefen (nur Ziffern-Schluessel, Farben nach _FARBE, Zahlen begrenzt, Pfade /media/inst/)."""
    def zahl(v):                        # wie JavaScripts String(number): ganze Zahl ohne ".0", sonst kuerzeste Darstellung
        v = float(v)
        return str(int(v)) if v.is_integer() else repr(v)
    zeilen = [f"--b-{k}: {v};" for k, v in (d.get("akzent") or {}).items()]
    dunkel = [f"--s-{k}: {v};" for k, v in (d.get("grau_dunkel") or {}).items()]
    hell = [f"--s-{k}: {v};" for k, v in (d.get("grau_hell") or {}).items()]
    if d.get("radius") is not None:
        r = float(d["radius"])
        zeilen += [f"--r-lg: {zahl(r * 0.6667)}px;", f"--r-xl: {zahl(r)}px;", f"--r-2xl: {zahl(r * 1.3333)}px;"]
    if d.get("linie") is not None:
        zeilen.append(f"--line: {zahl(float(d['linie']))}px;")
    if d.get("basis") is not None:
        zeilen.append(f"--basis: {zahl(float(d['basis']))}px;")
    if d.get("schrift"):
        zeilen.append('--font-inst: "InstSchrift";')
    css = ":root{" + "".join(zeilen) + "}"
    if d.get("akzent"):
        css += ("body{background-color:rgb(var(--b-700))}html.theme-light body{background-color:rgb(var(--b-400))}"
                "#titlebar-tint{background:rgb(var(--b-700))}html.theme-light #titlebar-tint{background:rgb(var(--b-400))}"
                ".nav-active{color:rgb(var(--b-400))}html.theme-light .nav-active{color:rgb(var(--b-700))}"
                "html.theme-light .text-brand-200,html.theme-light .text-brand-300,html.theme-light .text-brand-400"
                "{color:rgb(var(--b-700))}")
    if dunkel:
        css += ":root:not(.theme-light){" + "".join(dunkel) + "}"
    if hell:
        css += "html.theme-light{" + "".join(hell) + "}"
    if d.get("schrift"):
        css += '@font-face{font-family:"InstSchrift";src:url("' + d["schrift"] + '");font-display:swap;}'
    return css


def index_html(db: Session, roh: str) -> str | None:
    """Einstiegsseite mit dem Auftritt dieses Knotens schon im ersten Frame (03.12.2026, Jan: „man sieht auf den nodes
    1-5 bei reload der seite oft noch kurz ... das pumpfoil.org logo und farben, das sollte garnicht passieren koennen").
    Bisher kam der Auftritt erst clientseitig (ladeAuftritt) — bis dahin zeigte die Seite pumpfoil.org. Jetzt: Design-CSS
    inline, theme-color und Titel ersetzt, Klasse `inst-eigen` am html (versteckt das eingebaute Logo bis React das
    eigene zeigt). Ohne Auftritt (pumpfoil.org) None -> die Datei bleibt unveraendert."""
    design, name = _lesen(db, "design", {}) or {}, _lesen(db, "name", "") or ""
    if not design and not name:
        return None
    import html as _h
    css = design_css(design).replace("</", "<\\/")
    s = roh.replace("<html lang=\"de\">", "<html lang=\"de\" class=\"inst-eigen\">", 1)
    # Der ganze Auftritt als Daten (kein Skript, die CSP bleibt ohne Inline-Skripte): die App liest ihn beim Start und
    # zeigt Logo/Name sofort, ohne auf /api/inst/auftritt zu warten — auch beim allerersten Besuch
    daten = json.dumps(auftritt(db), ensure_ascii=False).replace("</", "<\\/")
    s = s.replace("</head>", f'<style id="inst-auftritt">{css}</style>'
                  f'<script type="application/json" id="inst-auftritt-daten">{daten}</script></head>', 1)
    g = (design.get("grau_dunkel") or {}).get("950")
    if g:
        s = re.sub(r'(<meta name="theme-color" content=")[^"]*(")', lambda m: m.group(1) + _rgb_hex(g, "#020617") + m.group(2), s, count=1)
    if name:
        s = re.sub(r"<title>[^<]*</title>", f"<title>{_h.escape(name)}</title>", s, count=1)
    return s


for _datei, _kante in _ICONS.items():
    datei_router.add_api_route(f"/{_datei}", _icon_route(_datei, _kante), methods=["GET", "HEAD"])
