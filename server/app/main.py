"""FastAPI-App. Liefert /api/* und (falls gebaut) die SPA aus web/dist."""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse,
                               Response)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .api import kunst as kunst_api
from .api import mixe as mixe_api
from .api import kunstvorlagen as kunstvorlagen_api
from .api import tempo as tempo_api
from .api import mitfahrer as mitfahrer_api
from .api import admin, appmeta, auth, ausruestung, boards, chat, community, coros, coros_mcp, devices, feedback, foils, friends, garmin, health as health_api, ingest, layouts, mcp, mcp_dateien, mcp_oauth, ml, oauth, polar, push, sessions, settings as settings_api, social, spotnotes, stabs, strava, suunto, transfers
from . import landing
from .api.deps import require_social
from .api import tanz as tanz_api
from .api import bewertung as bewertung_api
from .api import protokoll as protokoll_api
from .api import supporter as supporter_api
from .api import medienmeldung as medienmeldung_api
from .api import teams as teams_api
from .config import get_settings
from .db import SessionLocal, init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Eigene Log-Meldungen sichtbar machen. uvicorn richtet nur SEINE Logger ein; der
    # Wurzel-Logger bleibt ohne Handler, und damit verschwindet jedes `log.info(...)` aus
    # unserem Code spurlos — nur `warning` und schlimmer kommen durch, weil Python dafuer
    # einen Notfall-Handler hat. Aufgefallen am 07.09.2026: eine neu eingebaute Diagnosezeile
    # tauchte nicht auf, und beim Nachsehen war KEINE einzige app-INFO-Zeile des ganzen Tages
    # im Journal — Import-Gruende, Kontingent-Hinweise, „Datei nur teilweise lesbar": alles
    # geschrieben, nie gelesen.
    #
    # Nur unser eigenes Paket wird hochgedreht, nicht der Wurzel-Logger: sonst redet auch
    # jede Bibliothek mit.
    import logging

    if not logging.getLogger("app").handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        eigen = logging.getLogger("app")
        eigen.addHandler(h)
        eigen.setLevel(logging.INFO)
        eigen.propagate = False
        # Eine Zeile beim Start, damit im Journal belegt ist, dass unsere Meldungen ankommen.
        # Ohne die sieht man den Unterschied erst, wenn zufaellig etwas passiert.
        eigen.info("Log-Ausgabe fuer app.* aktiv (INFO)")

    # Mit dem eingebauten Platzhalter-Geheimnis koennte jeder gueltige Tokens fuer jedes Konto bauen — dann
    # lieber gar nicht starten (Security-Review 29.10.2026). Nur der Server prueft das, Skripte brauchen es nicht.
    if settings.jwt_secret == "dev-insecure-change-me":
        raise RuntimeError("JWT_SECRET fehlt (server/.env) — Start verweigert.")
    from . import nurlesen
    if nurlesen.AKTIV:
        # Nur-Lese-Modus: keine Migrationen, keine nachgeholten Auswertungen — die Datenbank ist eine Kopie.
        yield
        return
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    # Auswertungen nachholen, die der letzte Neustart abgebrochen hat (s. app/nach_neustart.py).
    from .nach_neustart import starten as nach_neustart_starten
    nach_neustart_starten()
    yield


# API-Doku nur lokal auf Wunsch (FOIL_API_DOCS=1). Security-Review 29.10.2026: oeffentlich lieferte sie jedem die
# vollstaendige Routenliste — der Code ist zwar offen, aber die Liste erleichtert automatisierte Angriffe.
_API_DOCS = os.environ.get("FOIL_API_DOCS") == "1"
app = FastAPI(
    title="Pump-Foil-Tracker API",
    version="0.1.0",
    docs_url="/api/docs" if _API_DOCS else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if _API_DOCS else None,
    lifespan=lifespan,
)

# JSON-Antworten (Feed/Verlauf/Listen) komprimieren — spart Transfer übers Netz.
app.add_middleware(GZipMiddleware, minimum_size=500)
# Ansicht „Freunde" (?friends=1) fuer alle /api/community-Abfragen, s. app/freunde.py.
from .freunde import FreundeFilter  # noqa: E402
app.add_middleware(FreundeFilter)
from .medienfreigabe import BetrachterKontext  # noqa: E402
app.add_middleware(BetrachterKontext)   # wer schaut: Medien neuer Konten nur fuer den Uploader (12.11.2026)


def _nurlesen_csp() -> str:
    from .nurlesen import csp_herkuenfte
    return csp_herkuenfte()


@app.get("/api/ersatz-lesen")
def ersatz_lesen() -> dict:
    """Adressen lesender Kopien (app/nurlesen.py) — Web und Apps merken sie sich fuer den Fall, dass dieser Server
    nicht erreichbar ist. Ohne Erweiterung leer."""
    from .nurlesen import lesende_kopien
    return {"lesen": lesende_kopien()}


# Standard-Sicherheits-Header auf alle Antworten.
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("X-Frame-Options", "SAMEORIGIN")
    # microphone=(self): fürs Diktat (Web Speech API / getUserMedia) auf der eigenen Origin
    # nötig — microphone=() (leer) sperrt es sonst komplett, auch für uns selbst.
    h.setdefault("Permissions-Policy", "microphone=(self), camera=(), payment=()")
    h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    # CSP erzwingend (nach Report-Only-Verifikation der Kern-Flows, Konsole sauber, 2026-07-08).
    # connect-src um lesende Kopien erweitert (app/nurlesen.py): der Service Worker holt dort, wenn der Hauptserver
    # nicht erreichbar ist — fuer seine Abrufe gilt die CSP, mit der sw.js ausgeliefert wurde.
    _extra = _nurlesen_csp()
    h.setdefault("Content-Security-Policy", _CSP.replace("connect-src 'self';", f"connect-src 'self' {_extra};") if _extra else _CSP)
    # Medien (Fotos/Avatare) sind inhalts-eindeutig (neuer Upload = neue Datei) -> lange cachebar.
    # Apps/Browser laden ein Bild dann nur einmal (Client-Disk-Cache), nicht bei jedem Anzeigen.
    if request.url.path.startswith("/media/"):
        h["Cache-Control"] = "public, max-age=7776000, immutable"   # 90 Tage
    return resp


# Extern geladen wird clientseitig nur: OSM-Kacheln (img) und der YouTube-Embed (frame,
# Click-to-Load). Alles andere von der eigenen Origin.
# NUR `youtube-nocookie.com`: der volle Player stand am 30.08. kurz drin (Versuch, aus dem Feed
# heraus liken zu koennen) — er brachte nichts, weil der Like-Knopf ohnehin nur bei angemeldeten
# Nutzern mit erlaubten Dritt-Cookies erscheint. Zurueckgebaut, damit die Datensparsamkeit steht.
# Vorschaubilder kommen ueber den EIGENEN Server (/api/public/video-thumb) — deshalb braucht
# img-src keinen Google-Host mehr.
# Das galt seit dem 30.08. aber nur fuer den Social-Feed: die oeffentliche Startseite und die
# Session-Detailseite haben bis zum 31.08. weiter direkt bei img.youtube.com geladen, und der
# Host stand deshalb hier drin — auf der Startseite ging damit die IP jedes Besuchers an Google,
# bevor irgendjemand auf ein Video getippt hatte. Beide Stellen sind umgestellt, der Host ist raus.
# Strudel-Seite der Media-Ansicht (web/public/strudel-host.html, docs/MEDIA.md, 24.11.2026). Strudel ist ein
# Live-Coding-Werkzeug: es wertet den Musik-Code zur Laufzeit als JavaScript aus — das braucht 'unsafe-eval', das die
# App selbst NICHT bekommt. Deshalb laeuft Strudel allein auf dieser Seite, eingebettet als iframe mit
# sandbox="allow-scripts" (ohne allow-same-origin): undurchsichtige Herkunft, kein Zugriff auf die App, ihre Cookies
# oder den Login. Ausgewertet wird nur Code, den die Media-Ansicht aus Zahlen erzeugt. Im Sandbox-Dokument passt
# 'self' auf nichts — die eigene Herkunft steht deshalb ausgeschrieben drin. blob:/data:: Strudels Audio-Worklets.
def _csp_strudel(request: Request) -> str:
    # Hinter dem Proxy kommt die Anfrage evtl. als http an, der Browser sieht https — beide Schemata zulassen.
    host = request.headers.get("host") or request.url.netloc
    herkunft = f"https://{host} http://{host}"
    return ("default-src 'none'; "
            f"script-src {herkunft} 'unsafe-eval' blob: data:; "
            f"worker-src {herkunft} blob: data:; "
            f"connect-src {herkunft}; "   # Instrument-Toene aus /klaenge/
            "style-src 'unsafe-inline'; "  # Knopf „Musik einschalten" (Safari braucht den Klick IM iframe)
            "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")


# style 'unsafe-inline' nötig (React-Inline-Styles + Leaflet) — harmlos vs. Skript.
_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    # arcgisonline: Luftbild-Kacheln (Esri World Imagery) — laden NUR, wenn jemand in der Karte
    # auf „Satellit" umschaltet. OpenStreetMap liefert keine Luftbilder, deshalb ein zweiter
    # Anbieter (Nutzerwunsch 26.08.). Beides steht in der Datenschutzerklaerung (imp.map*).
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org "
    "https://server.arcgisonline.com; "
    # 'self': die Strudel-Seite der Media-Ansicht laeuft als abgeschotteter iframe (s. _CSP_STRUDEL, 24.11.2026).
    "frame-src 'self' https://www.youtube-nocookie.com; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "manifest-src 'self'; "
    "frame-ancestors 'self'; "
    "base-uri 'self'; "
    "object-src 'none'"
)

# Nur-Lese-Modus (app/nurlesen.py): als aeusserste Schicht — sperrt Schreibendes, setzt X-Nur-Lesen und CORS.
from . import nurlesen as _nurlesen  # noqa: E402
if _nurlesen.AKTIV:
    app.middleware("http")(_nurlesen.middleware)

# Alte Domain (und www) dauerhaft auf die kanonische Domain (base_url) umleiten.
# WICHTIG: /api ausnehmen — die Uhr postet noch auf die alte Domain (.../api/ingest),
# ein 301 würde POST-Uploads brechen. /media (Bilder, GET) wird mit umgeleitet.
_CANON_HOST = settings.base_url.split("://", 1)[-1].rstrip("/")
# Alt-Domains aus der .env (REDIRECT_HOSTS) + www der kanonischen Domain.
_REDIRECT_HOSTS = set(settings.redirect_hosts) | {f"www.{_CANON_HOST}"}


# Grenze fuer Aufnahme-Uploads (S-026, 29.10.2026): ohne sie las der Server jede noch so grosse
# Anfrage ganz in den Speicher. Echte Bloecke von Uhren und Handys sind hoechstens ~1,5 MB (gemessen
# am Bestand, 29.10.), ein Sammel-Upload ein Vielfaches davon — 32 MB laesst reichlich Luft. Die
# Grenze je Block steht in schemas.ChunkIn. Ohne Content-Length (chunked) greift die Proxy-Grenze.
INGEST_MAX_BYTES = 32 * 1024 * 1024


@app.middleware("http")
async def ingest_groesse(request: Request, call_next):
    if request.url.path.startswith("/api/ingest/"):
        try:
            laenge = int(request.headers.get("content-length") or 0)
        except ValueError:
            laenge = 0
        if laenge > INGEST_MAX_BYTES:
            return JSONResponse({"detail": "Upload zu gross"}, status_code=413)
    return await call_next(request)


@app.middleware("http")
async def canonical_domain(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if host in _REDIRECT_HOSTS and host != _CANON_HOST and not request.url.path.startswith("/api"):
        target = f"{settings.base_url}{request.url.path}"
        if request.url.query:
            target += f"?{request.url.query}"
        return RedirectResponse(target, status_code=301)
    return await call_next(request)


# --- Zusatz-Domains: eigene Landingpage statt blosser Weiterleitung. ---
# foilers.org & Co. zeigten bis 13.09.2026 nur einen 301 auf pumpfoil.org (Apache auf lb1) und
# tauchten dadurch in keiner Suche auf. Jetzt bekommt jede eine eigene kurze Seite; ALLES
# andere unter diesen Hosts geht weiter nach pumpfoil.org. Details: app/landing.py.
#
# WICHTIG fuer lb1: damit `certbot --apache renew` weiter funktioniert, muss die
# ACME-Ausnahme im vhost bleiben (LocationMatch wie bei pumpfoil.org) — hier kommt
# /.well-known/ bewusst als 404 heraus und nicht als Umleitung, damit eine fehlende
# Ausnahme sofort auffaellt statt still eine falsche Datei auszuliefern.
@app.middleware("http")
async def landing_domains(request: Request, call_next):
    fall = landing.fuer_host(request.headers.get("host") or "")
    if fall is None:
        return await call_next(request)

    art, wert = fall
    pfad = request.url.path
    anhang = f"?{request.url.query}" if request.url.query else ""
    if art == "umleiten":
        return RedirectResponse(f"{wert}{pfad}{anhang}", status_code=301)

    seite = wert
    if pfad == "/":
        # Kurz cachebar: der Text aendert sich selten, aber ein Tippfehler soll nicht tagelang
        # in Proxys haengen.
        return HTMLResponse(landing.html(seite), headers={"Cache-Control": "public, max-age=600"})
    if pfad == "/robots.txt":
        return PlainTextResponse(landing.robots(seite.host))
    if pfad == "/sitemap.xml":
        return Response(landing.sitemap(seite.host), media_type="application/xml")
    if pfad.startswith("/.well-known/"):
        return Response(status_code=404)

    name = pfad.lstrip("/")
    if name in landing.ASSETS and (settings.web_dist / name).is_file():
        return FileResponse(settings.web_dist / name,
                            headers={"Cache-Control": "public, max-age=86400"})

    # Jeder andere Pfad gehoert der App — und die wohnt auf pumpfoil.org.
    return RedirectResponse(f"{landing.ZIEL}{pfad}{anhang}", status_code=301)


# --- Vorschau der Landingpages UNTER pumpfoil.org. ---
# Solange der Proxy auf lb1 die Zusatz-Domains noch umleitet, kaeme man an die neuen Seiten
# sonst gar nicht heran (diese VM erreicht die eigenen Domains von aussen nicht). Hier laeuft
# derselbe Code wie spaeter auf foilers.org — nur der Host ist ein anderer.
# `noindex`, damit die Vorschau nicht doppelt im Suchindex landet. Kann weg, sobald alle
# Domains wirklich durchgereicht werden.
@app.get("/landing-vorschau/{host}")
def landing_vorschau(host: str) -> Response:
    kopf = {"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-cache"}
    seite = landing.KANONISCH.get(host.lower())
    if seite is None:
        liste = "".join(
            f'<li><a href="/landing-vorschau/{s.host}">{s.host}</a> — {s.h1}</li>'
            for s in landing.SEITEN)
        return HTMLResponse(
            f"<!doctype html><meta charset=utf-8><title>Landing-Vorschau</title>"
            f"<body style='font:16px system-ui;background:#020617;color:#f8fafc;padding:2rem'>"
            f"<h1>Landing-Vorschau</h1><ul style='line-height:2'>{liste}</ul>",
            status_code=(200 if not host else 404), headers=kopf)
    return HTMLResponse(landing.html(seite), headers=kopf)


@app.get("/landing-vorschau")
def landing_vorschau_index() -> Response:
    return landing_vorschau("")


@app.get("/api/health")
def health(response: Response, db: int = 0) -> dict:
    """Ohne Parameter immer 200 (Loadbalancer, alte Apps). `?db=1` prueft die Datenbank mit und antwortet 503, wenn sie
    weg ist: Gegenprobe der Apps, bevor sie auf die lesende Kopie gehen (docs/ERSATZ-SERVER.md)."""
    if db:
        try:
            with SessionLocal() as s:
                s.execute(text("SELECT 1"))
        except Exception:  # jede Ursache heisst hier dasselbe: Datenbank nicht nutzbar
            response.status_code = 503
            return {"status": "db"}
    return {"status": "ok"}


def _device_catalog() -> list[dict]:
    import json

    cat = settings.app_builds_dir / "catalog.json"
    return json.loads(cat.read_text()) if cat.exists() else []


@app.get("/api/app/devices")
def app_devices() -> list[dict]:
    """Liste aller gebauten Geräte-Builds (für die Download-Auswahl mit Suche)."""
    return _device_catalog()


@app.get("/api/app/download")
def download_app() -> FileResponse:
    """Default-Build (fēnix 7X Pro) — Rückwärtskompatibilität."""
    p = settings.app_prg
    if not p.exists():
        from fastapi import HTTPException

        raise HTTPException(404, "App-Build nicht verfügbar")
    # Stabiler Dateiname (ohne Version): beim Sideload überschreibt die neue .prg die
    # alte automatisch (eine Datei pro App-ID). Die Version sieht man in der App selbst.
    return FileResponse(
        p, filename="Pumpfoil-fenix7xpro.prg", media_type="application/octet-stream"
    )


@app.get("/api/app/download/{device_id}")
def download_app_device(device_id: str) -> FileResponse:
    """Gebaute .prg für ein bestimmtes Gerät (gegen Katalog validiert -> kein Path-Traversal)."""
    from fastapi import HTTPException

    ids = {d["id"] for d in _device_catalog()}
    if device_id not in ids:
        raise HTTPException(404, "Unbekanntes Gerät")
    p = settings.app_builds_dir / f"foil-{device_id}.prg"
    if not p.exists():
        raise HTTPException(404, "App-Build nicht verfügbar")
    # Stabiler Dateiname -> neuer Sideload überschreibt die alte Datei.
    return FileResponse(
        p, filename=f"Pumpfoil-{device_id}.prg", media_type="application/octet-stream"
    )


def _oauth_bridge(platform: str, api_path: str, code: str):
    """OAuth-Redirect-Brücke für Jans lokales Shorts-Studio: TikTok und Meta
    verlangen eine HTTPS-Redirect-URI, das Studio läuft aber auf localhost.
    Zeigt den Code an und reicht ihn per JS ans Studio weiter. Bewusst nicht
    verlinkt; ohne Code-Parameter harmlos."""
    from fastapi.responses import HTMLResponse

    safe = "".join(ch for ch in code if ch.isalnum() or ch in "._-*!#")
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8">
<title>{platform}-Login</title></head>
<body style="font-family:sans-serif;padding:40px;max-width:640px">
<h2>{platform}-Login {"erfolgreich" if safe else "— kein Code"}</h2>
<p>Falls sich das Shorts-Studio nicht von selbst meldet: diesen Code (oder die
komplette Adresszeile) im Studio unter „{platform}-Verbindung" einfügen.</p>
<p><code style="word-break:break-all">{safe or "—"}</code></p>
<script>
  var c = {safe!r};
  if (c) fetch("http://localhost:8765{api_path}", {{
    method: "POST", headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{code: c}})
  }}).then(function (r) {{ if (r.ok) document.querySelector("p").textContent =
    "✅ automatisch ans Studio übergeben — dieses Fenster kann zu."; }})
    .catch(function () {{}});
</script>
</body></html>""")


@app.get("/tiktok-oauth")
def tiktok_oauth(code: str = "", state: str = ""):
    return _oauth_bridge("TikTok", "/api/tiktok/code", code)


@app.get("/meta-oauth")
def meta_oauth(code: str = "", state: str = ""):
    return _oauth_bridge("Instagram", "/api/meta/code", code)


# Erlaubte Dateitypen mit ihrem Content-Type. Bewusst eine feste Liste und kein `mimetypes`:
# was hier ausgeliefert wird, soll im Browser ANGEZEIGT werden (Bild/Video), nicht irgendetwas
# sein, das jemand spaeter versehentlich in den Ordner legt.
PROMO_TYPEN = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml",
    ".mp4": "video/mp4", ".webm": "video/webm",
}


@app.get("/promo/{name}")
def promo_datei(name: str) -> FileResponse:
    """Oeffentliche Werbe-Grafiken und -Clips (u. a. die Endcards aus dem Shorts-Studio) unter
    einer kurzen, teilbaren Adresse: `https://pumpfoil.org/promo/<datei>`.

    Gedacht zum Verlinken in Foren — deshalb ohne Login und ohne Verweis irgendwo auf der Seite.
    Was in `server/media/promo/` liegt, ist damit fuer jeden erreichbar, der die Adresse kennt;
    der Ordner ist KEIN Ablageort fuer irgendetwas anderes.

    Warum eine eigene Route und nicht einfach der `/media`-Mount: der setzt fuer alles unter
    `/media/` ein `immutable`-Caching ueber 90 Tage (Fotos sind dort inhalts-eindeutig). Eine
    Endcard, die unter demselben Namen ersetzt wird, bliebe damit in Browsern und Foren drei
    Monate lang die alte. Hier steht ein Tag — lange genug, um billig zu sein, kurz genug, um
    eine Korrektur ankommen zu lassen.
    """
    from fastapi import HTTPException

    # Kein Pfad, kein Verzeichniswechsel: nur ein einfacher Dateiname.
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", name) or name.startswith("."):
        raise HTTPException(404, "nicht gefunden")
    ordner = (settings.media_dir / "promo").resolve()
    ziel = (ordner / name).resolve()
    # Doppelt gesichert: auch ein durchgerutschter Name darf den Ordner nicht verlassen.
    if ordner not in ziel.parents or not ziel.is_file():
        raise HTTPException(404, "nicht gefunden")
    typ = PROMO_TYPEN.get(ziel.suffix.lower())
    if not typ:
        raise HTTPException(404, "nicht gefunden")
    return FileResponse(ziel, media_type=typ,
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/demo/wear-fgs.webm")
def wear_fgs_demo() -> FileResponse:
    """Öffentliches Demo-Video (Wear-Aufnahme: Start/Aufzeichnung/Stopp) als Beleg für die
    Play-Foreground-Service-Deklaration. Bewusst NICHT in der App/Website verlinkt — nur eine
    stabile, öffentlich erreichbare URL für die Play Console."""
    from fastapi import HTTPException

    d = Path(__file__).resolve().parents[2] / "screenshots" / "watch" / "wear"
    vids = sorted(d.glob("*.webm"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not vids:
        raise HTTPException(404, "kein Demo-Video")
    return FileResponse(vids[0], media_type="video/webm", filename="pumpfoil-wear-fgs.webm")


@app.get("/demo/stop-screen.mp4")
def stop_screen_demo() -> FileResponse:
    """Screen-Recording des neuen Garmin-Stop-Menüs (Speichern/Pausieren/Verwerfen) für die
    Feedback-Seite /current-feedback-request."""
    from fastapi import HTTPException

    p = Path(__file__).resolve().parents[2] / "screenshots" / "watch" / "stop-screen-v1063.mp4"
    if not p.exists():
        raise HTTPException(404, "kein Video")
    return FileResponse(p, media_type="video/mp4")


# --- Öffentliche Promo-Videos vom YouTube-Kanal (@pumpfoil-org), gecacht. ---
# Quelle: Kanal-RSS-Feed (kein API-Key, keine Quota). Selbst-aktualisierend, sobald Jan
# neue Videos postet. Wird auf der öffentlichen Startseite (Landing) eingebunden.
_YT_CHANNEL_ID = "UCb_1b-TkdGE4kZWX17HDH9g"
_YT_FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={_YT_CHANNEL_ID}"
_YT_TTL_S = 3600.0
# Wartezeit nach einem FEHLGESCHLAGENEN Abruf. Ohne die wurde bei leerem Cache die TTL gar nicht
# beachtet (`and _yt_cache["videos"]`) und JEDER Aufruf der oeffentlichen Startseite ging erneut
# zu YouTube — je oefter der Feed scheitert, desto haerter fragen wir nach. Genau diese
# Rueckkopplung hat Jan am 18.09.2026 vermutet („vielleicht ist es ein rate-limit, und wir rufen
# yt noch irgendwie selber auf staendig"). Ein Rate-Limit war es nicht (der Feed antwortet auch
# aus Jans Netz mit 404, und es sind nur ~54 Aufrufe am Tag) — der Fehler bleibt trotzdem einer.
_YT_FEHL_TTL_S = 600.0
_yt_cache: dict = {"at": 0.0, "videos": [], "fehl_at": 0.0}


@app.get("/api/public/videos")
def public_videos() -> dict:
    """Neueste Videos des YouTube-Kanals als [{id,title,published}] (1h gecacht)."""
    import time
    import httpx
    from xml.etree import ElementTree as ET

    now = time.time()
    # Frische Daten -> ausliefern.
    if now - _yt_cache["at"] < _YT_TTL_S and _yt_cache["videos"]:
        return {"videos": _yt_cache["videos"], "channel": "https://www.youtube.com/@pumpfoil-org"}
    # Der letzte Versuch ist gescheitert und liegt noch nicht lange zurueck -> NICHT erneut
    # fragen, sondern das ausliefern, was wir haben (auch wenn es alt ist). Sonst fragt jeder
    # Seitenaufruf nach, solange der Feed kaputt ist.
    if now - _yt_cache["fehl_at"] < _YT_FEHL_TTL_S:
        return {"videos": _yt_cache["videos"], "channel": "https://www.youtube.com/@pumpfoil-org"}
    try:
        r = httpx.get(_YT_FEED, timeout=10)
        if r.status_code == 200:
            ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
            root = ET.fromstring(r.text)
            vids = []
            for e in root.findall("a:entry", ns):
                vid = e.findtext("yt:videoId", default="", namespaces=ns)
                title = e.findtext("a:title", default="", namespaces=ns)
                pub = e.findtext("a:published", default="", namespaces=ns)
                if vid:
                    vids.append({"id": vid, "title": title, "published": pub})
            if vids:
                _yt_cache.update(at=now, videos=vids[:12], fehl_at=0.0)
            else:
                _yt_cache["fehl_at"] = now
        else:
            _yt_cache["fehl_at"] = now
    except Exception:  # noqa: BLE001 — Feed-Ausfall darf die Startseite nicht stören
        _yt_cache["fehl_at"] = now
    return {"videos": _yt_cache["videos"], "channel": "https://www.youtube.com/@pumpfoil-org"}


@app.get("/api/public/video-thumb/{vid}")
def public_video_thumb(vid: str):
    """YouTube-Vorschaubild über UNSEREN Server ausliefern (gecacht), statt es direkt von
    i.ytimg.com zu laden. So entsteht beim Seitenaufbau KEIN Drittkontakt zu Google vor dem
    Klick aufs Video -> kein Cookie-Banner nötig (Click-to-Load bleibt einwilligungsfrei)."""
    import re
    import httpx
    from fastapi import Response, HTTPException

    if not re.fullmatch(r"[A-Za-z0-9_-]{6,16}", vid):
        raise HTTPException(400, "bad id")
    cached = _yt_thumb_cache.get(vid)
    if cached is None:
        data = b""
        for q in ("hqdefault", "mqdefault"):
            try:
                r = httpx.get(f"https://i.ytimg.com/vi/{vid}/{q}.jpg", timeout=10)
                if r.status_code == 200 and r.content:
                    data = r.content
                    break
            except Exception:  # noqa: BLE001
                pass
        if not data:
            raise HTTPException(404, "no thumb")
        if len(_yt_thumb_cache) < 64:
            _yt_thumb_cache[vid] = data
        cached = data
    return Response(content=cached, media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=86400"})


_yt_thumb_cache: dict = {}


app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(ingest.router)
app.include_router(sessions.router)
# Media-Overlay: Mitfahrer suchen (docs/MEDIA.md Schritt 6)
app.include_router(mitfahrer_api.router)
# Öffentlicher Teilen-Link (read-only Session ohne Login) — bewusst KEIN Auth-Dependency.
app.include_router(sessions.public_router)
app.include_router(kunst_api.router)
app.include_router(ml.router)
app.include_router(settings_api.router)
# Age-Gate (unter 13) sperrt nur Chat/Übertragungen + das Schreiben (Like/Vote, per require_social an
# den einzelnen POST-Endpunkten). Community-INHALTE ansehen (Feed/Rekorde/Bestenlisten/Spots/Fotos)
# ist erlaubt -> Router ohne router-weites require_social.
app.include_router(community.router)
app.include_router(community.spot_router)
app.include_router(spotnotes.router)
app.include_router(admin.router)
app.include_router(health_api.router)
app.include_router(feedback.router)
app.include_router(protokoll_api.router)   # Protokoll der HUAWEI-Strecke (23.12.2026)
app.include_router(social.router)
app.include_router(social.admin_router)
app.include_router(oauth.router)
app.include_router(polar.router)
app.include_router(coros.router)
# Garmin Connect (Starter Access, 05.11.2026): Konto verknuepfen + Aktivitaeten per Push (app/api/garmin.py).
app.include_router(garmin.router)
# COROS ueber den MCP-Server — der Weg ohne Partner-Vertrag (s. app/api/coros_mcp.py).
app.include_router(coros_mcp.router)
# Unser EIGENER MCP-Zugang: Autorisierungsserver + der MCP-Endpunkt selbst. Beide Router haben
# keinen Praefix — die well-known-Dokumente muessen an der Wurzel liegen (RFC 8414/9728). Sie
# stehen VOR dem SPA-Auffangpfad ganz unten, sonst bekaeme ein Client die App-Huelle statt JSON.
app.include_router(mcp_oauth.router)
app.include_router(mcp.router)
app.include_router(mcp_dateien.router)
app.include_router(suunto.router)
app.include_router(strava.router)
app.include_router(push.router)
app.include_router(foils.router)
app.include_router(stabs.router)
app.include_router(boards.router)
app.include_router(ausruestung.router)
app.include_router(layouts.router)
app.include_router(mixe_api.router)   # Musik-Mixe der Media-Ansicht (24.11.2026)
app.include_router(kunstvorlagen_api.router)   # Kunst-Vorlagen der Media-Ansicht (29.11.2026)
app.include_router(tempo_api.router)  # Tempo-Verteilung (24.11.2026, docs/TEMPO-VERTEILUNG.md)
app.include_router(tanz_api.router)   # Tanz-App, nur sport == "dance" (21.10.2026)
app.include_router(bewertung_api.router)   # „Rate this analysis" (22.10.2026), nur Besitzer + Admin
app.include_router(supporter_api.router)   # Supporter-Beitraege (23.10.2026), Admin
app.include_router(medienmeldung_api.router)   # Medien melden (12.11.2026); Melden selbst mit require_social
app.include_router(chat.router, dependencies=[Depends(require_social)])
app.include_router(transfers.router, dependencies=[Depends(require_social)])
app.include_router(friends.router, dependencies=[Depends(require_social)])
# Teams (31.10.2026, docs/TEAMS.md): angemeldet hinter dem Social-Gate; die oeffentliche Bestenliste ohne Login.
app.include_router(teams_api.router, dependencies=[Depends(require_social)])
app.include_router(teams_api.public_router)
app.include_router(teams_api.ics_router)   # Kalender-Abo globale Events (09.11.2026), ohne Login
app.include_router(teams_api.admin_router)
app.include_router(appmeta.router)

# --- Federation (aus, solange FED_INSTANZ leer ist) ---
from .federation import api as _fed_api  # noqa: E402
app.include_router(_fed_api.fed_router)
app.include_router(_fed_api.router)
app.add_middleware(_fed_api.GastSperre)
app.add_middleware(_fed_api.FedInteraktion)   # DMs/Freundschaften ueber Servergrenzen nur mit Ja (01.12.2026)
app.add_middleware(_fed_api.FedVolumen)   # Datenvolumen je /fed/v1-Schnittstelle
app.add_middleware(_fed_api.DmSofort)   # DMs an andere Instanzen sofort weitergeben
app.add_middleware(_fed_api.HeimatFilter)   # Instanz der Fahrer nur fuer Admins
app.add_middleware(_fed_api.Kopflos)   # FED_HEADLESS=1: nur Federation + REST-API (19.11.2026)
if _nurlesen.AKTIV:
    app.add_middleware(_nurlesen.OhneVorsatz)     # zuletzt = aeusserste Schicht
from .federation import lesende_kopie as _lesende_kopie  # noqa: E402  /ersatz-lesen am Hot-Swap-Ersatz (NUR privat)
app.include_router(_lesende_kopie.router)
from .federation import auftritt as _auftritt  # noqa: E402  Instanz-Auftritt
app.include_router(_auftritt.router)
app.include_router(_auftritt.datei_router)   # PWA-Manifest + App-Icons je Instanz

# --- Öffentliche Medien (Fotos, Profilbilder). Unraffbare UUID-Dateinamen. ---
settings.media_dir.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")


# --- SPA-Auslieferung (Prod). Im Dev läuft das Frontend über den Vite-Dev-Server. ---
if settings.web_dist.exists():
    _ASSETS = settings.web_dist / "assets"
    # Archiv der gehashten Dateien frueherer Builds (web/scripts/assets-archiv.mjs, 30 Tage). Vite leert bei
    # jedem Build den Ausgabeordner; eine noch offene alte Seite (oder eine alte Huelle im PWA-Cache) fand
    # ihre Dateien danach nicht mehr -> weisse Seite (Jans PWA, 24.10.2026).
    _ARCHIV = settings.web_dist.parent / "assets-archiv"
    _ASSET_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
    _UNVERAENDERLICH = {"Cache-Control": "public, max-age=31536000, immutable"}
    _NIE_CACHEN = {"Cache-Control": "no-store"}
    # Fehlt eine alte Seiten-/Sprachdatei, passt keine neue an ihre Stelle (andere Namen der geteilten
    # Teile). Dann dieses Skript: Service Worker + Caches weg, neu laden — hoechstens 2x in 5 min,
    # derselbe Zaehler wie public/app-watchdog.js. `export default` haelt React.lazy bis dahin ruhig.
    _RETTUNG = (
        'try{var k="pf_neustart_ts",n=Date.now(),v=(JSON.parse(localStorage.getItem(k)||"[]")||[])'
        '.filter(function(t){return n-t<300000});if(v.length<2&&navigator.onLine!==false){v.push(n);'
        'localStorage.setItem(k,JSON.stringify(v));Promise.all([navigator.serviceWorker?navigator.serviceWorker'
        '.getRegistrations().then(function(r){return Promise.all(r.map(function(x){return x.unregister()}))}):0,'
        'self.caches?caches.keys().then(function(c){return Promise.all(c.map(function(x){return caches.delete(x)}))'
        '}):0]).then(function(){location.reload()},function(){location.reload()})}}catch(e){}\n'
        "export default function(){return null}\n"
    )

    def _aktueller_einstieg(endung: str) -> Path | None:
        """Die Einstiegsdatei (index-*.js/.css), auf die die aktuelle index.html zeigt."""
        try:
            html = (settings.web_dist / "index.html").read_text()
        except OSError:
            return None
        m = re.search(r'/assets/(index-[A-Za-z0-9_-]+\.' + endung + ')"', html)
        return (_ASSETS / m.group(1)) if m and (_ASSETS / m.group(1)).is_file() else None

    @app.get("/assets/{name}")
    def asset(name: str):  # noqa: ANN202
        if not _ASSET_NAME.match(name):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        for ordner in (_ASSETS, _ARCHIV):
            f = ordner / name
            if f.is_file():
                # .mjs = Strudel-Buendel der Media-Ansicht: der abgeschottete iframe (undurchsichtige Herkunft) laedt es
                # als Modul, das geht nur mit CORS. Die Datei ist ohnehin oeffentlich.
                kopf = {**_UNVERAENDERLICH, "Access-Control-Allow-Origin": "*"} if name.endswith(".mjs") else _UNVERAENDERLICH
                return FileResponse(f, headers=kopf)
        # Alte Einstiegsdatei -> die aktuelle (Jan, 24.10.2026: „die neuen einfach unter den alten Hash-Namen").
        # Sie laedt nur aktuelle Teile nach, passt also zusammen. Nie cachen, sonst klebt das unter dem alten Namen.
        if name.startswith("index-") and name.endswith((".js", ".css")):
            f = _aktueller_einstieg(name.rsplit(".", 1)[1])
            if f is not None:
                return FileResponse(f, headers=_NIE_CACHEN)
        if name.endswith(".js"):
            return Response(_RETTUNG, media_type="text/javascript", headers=_NIE_CACHEN)
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    # Diese Dateien MÜSSEN immer revalidiert werden — sonst hängt die PWA auf einer alten
    # Version fest, weil Browser/Proxy sie cachen und das Service-Worker-Update nie erkannt
    # wird. Die gehashten /assets/* (immutable) bleiben über den StaticFiles-Mount cachebar.
    _NO_CACHE = {"sw.js", "index.html", "version.json", "manifest.webmanifest",
                 "registerSW.js", "push-sw.js", "theme-init.js"}

    # Routen, die nur angemeldeten Nutzern etwas zeigen. Gaesten und Crawlern rendert der Router
    # dort dieselbe Landing-Page — als Suchergebnis ist das wertlos und waere ein Duplikat.
    #
    # Bis 06.09.2026 standen sie in der robots.txt auf `Disallow`. Genau das hat Google als
    # „Indexiert, obwohl durch robots.txt-Datei blockiert" gemeldet, und der Grund ist logisch:
    # eine gesperrte Seite wird nicht GECRAWLT, also sieht Google auch kein `noindex` — kennt
    # Google die Adresse aber aus einem Link (ein geteilter Session-Link genuegt), nimmt es sie
    # trotzdem in den Index auf, nur ohne Inhalt. Sperren ist deshalb das falsche Werkzeug:
    # crawlen ERLAUBEN und `noindex` ausliefern ist der einzige Weg, der wirklich fernhaelt.
    #
    # Als Kopfzeile statt als Meta-Tag, weil die PWA fuer JEDE Route dieselbe `index.html`
    # ausliefert — ein Meta-Tag darin gaelte auch fuer die Startseite. Die Kopfzeile kann pro
    # Pfad gesetzt werden. `follow` bleibt drin: den Links darf Google weiter folgen.
    # „s" = die oeffentliche Teilen-Seite /s/<token>. Sie FEHLTE hier bis zum 25.09.2026, und das
    # war die einzige Route, die ohne Login echte Sessiondaten zeigt: Spot, Track, Uhrzeiten. Die
    # robots.txt erlaubt seit dem 06.09. absichtlich das Crawlen (sonst landen Adressen ohne
    # Inhalt im Index, s. Kommentar dort) — den Ausschluss macht allein dieser Kopf. Ohne ihn
    # genuegte ein einziger Teilen-Link in einem Forum, einer oeffentlichen Gruppe oder einer
    # Vorschau-Abruf-Kette, damit die Session dauerhaft bei Google steht. Der Nutzer hat sie EINER
    # Person geschickt, nicht der Suchmaschine.
    _PRIVAT = ("login", "reset", "home", "community", "chat", "verlauf", "sessions", "import",
               "alle-sessions", "spots", "foils", "foil-stats", "foil-rechner", "account",
               "einstellungen", "konten", "vergleich", "admin", "s", "oauth",
               # Teamseiten (31.10.2026): auch die oeffentliche Bestenliste soll nicht in Suchmaschinen.
               "teams")

    def _privat(pfad: str) -> bool:
        erstes = pfad.strip("/").split("/", 1)[0].lower()
        # Sprachpraefix ueberspringen (/en/community, /fr/spots …): zweistellige Codes.
        if len(erstes) == 2 and erstes.isalpha():
            rest = pfad.strip("/").split("/", 2)
            erstes = rest[1].lower() if len(rest) > 1 else ""
        return erstes in _PRIVAT

    # Auch HEAD (05.11.2026): Garmins Developer-Portal pruefte die Branding-Bild-Adresse (/icon-192.png) per HEAD und
    # meldete „Invalid Branding Image", weil hier nur GET erlaubt war (405). Link-Vorschauen und Pruefdienste fragen oft so.
    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
    def spa(full_path: str, request: Request):  # noqa: ANN202
        # resolve() + Pruefung, dass die Datei IN web/dist liegt: ohne sie las `/..%2F..%2Fserver%2F.env` jede
        # Datei des Servers (gefunden 24.10.2026, bestand seit Anfang an).
        candidate = (settings.web_dist / full_path).resolve()
        if full_path and candidate.is_relative_to(settings.web_dist) and candidate.is_file():
            nc = candidate.name in _NO_CACHE or candidate.name.startswith("workbox-")
            kopf = {"Cache-Control": "no-cache"} if nc else {}
            if candidate.name == "strudel-host.html":
                kopf = {"Cache-Control": "no-cache", "Content-Security-Policy": _csp_strudel(request)}
            elif full_path.startswith("klaenge/"):
                # Instrument-Toene der Media-Musik (scripts/media-klaenge.py): der abgeschottete Strudel-iframe und ein
                # geteilter Link auf strudel.cc laden sie von hier — oeffentlich, deshalb CORS fuer alle. 30 Tage cachen
                # (die Erzeugung hat eine VERSION; aendert sie sich, aendern sich die Dateien).
                kopf = {"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=2592000"}
            if full_path == "sw.js" and _nurlesen_csp():
                # Lesende Kopien (app/nurlesen.py): der Service Worker behaelt die CSP seiner Installation. Aendert sich
                # die Liste der Kopien, muss sich deshalb auch sw.js aendern — sonst installiert der Browser ihn nicht
                # neu und der SW kommt mit connect-src 'self' nie an die Kopie. Kennung der Adressen als Kommentar.
                import hashlib
                kennung = hashlib.sha256(_nurlesen_csp().encode()).hexdigest()[:16]
                return Response(candidate.read_bytes() + f"\n// lesende-kopien:{kennung}\n".encode(),
                                media_type="text/javascript", headers=kopf)
            return FileResponse(candidate, headers=kopf)
        kopf = {"Cache-Control": "no-cache"}
        if _privat(full_path):
            kopf["X-Robots-Tag"] = "noindex, follow"
        # Instanz-Auftritt schon im ersten Frame (03.12.2026): sonst blitzt pumpfoil.org auf
        try:
            from .db import SessionLocal
            from .federation.auftritt import index_html
            with SessionLocal() as _db:
                eigen = index_html(_db, (settings.web_dist / "index.html").read_text())
            if eigen is not None:
                return Response(eigen, media_type="text/html; charset=utf-8", headers=kopf)
        except Exception:  # noqa: BLE001 — im Zweifel die unveraenderte Datei
            pass
        return FileResponse(settings.web_dist / "index.html", headers=kopf)
