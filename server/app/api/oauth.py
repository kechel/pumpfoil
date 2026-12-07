"""OAuth2-Login (Google/Apple/Strava/Garmin) — generischer Auth-Code-Flow.

Jeder Provider ist nur aktiv, wenn in der .env client_id+secret gesetzt sind
(OAUTH_<PROVIDER>_CLIENT_ID / _CLIENT_SECRET). Ohne Konfiguration erscheinen die
Buttons nicht und die Endpunkte liefern 404 — bestehender E-Mail-Login bleibt unberührt.

Redirect-URI je Provider (beim Provider registrieren):
    {BASE_URL}/api/auth/oauth/<provider>/callback

Hinweise:
- Google/Apple liefern eine E-Mail (im id_token) -> Login/Registrierung per E-Mail.
- Strava/Garmin liefern keine E-Mail -> Konto wird per stabiler Provider-ID verknüpft
  (synthetische E-Mail <provider>_<id>@oauth.local).
- Garmin: erfordert Teilnahme am Garmin Connect Developer Program. Die hier
  hinterlegten Endpunkte ggf. an die aktuelle Garmin-Doku anpassen. Über dieselbe
  Verknüpfung lassen sich später Aktivitäten/FIT beziehen (Activity API) — separater Schritt.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

import httpx
import jwt as pyjwt
from jwt import PyJWKClient
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..accounts import ist_store_roboter_adresse
from ..db import get_db
from ..schemas import TokenOut
from ..security import create_access_token, hash_password
from .auth import _clean_lang, next_free_display_name

router = APIRouter(prefix="/api/auth/oauth", tags=["oauth"])

# Ruecksprungziel der nativen Apps. FEST verdrahtet, nicht aus dem Request: waere es ein
# Parameter, haetten wir eine offene Weiterleitung, ueber die sich jemand unser frisch
# ausgestelltes Token zuschicken lassen koennte. Beide Apps melden dieses Schema beim
# Betriebssystem an (iOS: CFBundleURLSchemes, Android: intent-filter).
APP_SCHEMA = "pumpfoil://auth"

# Provider-Registry: Endpunkte + Scopes + Feature-Flags.
PROVIDERS: dict[str, dict] = {
    "google": {
        "label": "Google",
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://openidconnect.googleapis.com/v1/userinfo",
        "scope": "openid email profile",
        "pkce": True,
    },
    "apple": {
        "label": "Apple",
        "authorize_url": "https://appleid.apple.com/auth/authorize",
        "token_url": "https://appleid.apple.com/auth/token",
        "userinfo_url": None,  # E-Mail/sub kommen aus dem id_token
        "scope": "name email",
        "pkce": False,
        "response_mode": "form_post",
    },
    # Facebook: Graph API. `pkce` wird unterstuetzt. Der Nutzer kann die E-Mail-Freigabe
    # ABWAEHLEN, und Konten, die nur mit Telefonnummer angelegt wurden, haben gar keine —
    # dann greift der Rueckfall auf die synthetische Adresse (s. `_login_or_create`).
    "facebook": {
        "label": "Facebook",
        "authorize_url": "https://www.facebook.com/v26.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v26.0/oauth/access_token",
        "userinfo_url": "https://graph.facebook.com/v26.0/me?fields=id,first_name,email",
        "scope": "public_profile,email",
        "pkce": True,
    },
    "strava": {
        "label": "Strava",
        "authorize_url": "https://www.strava.com/oauth/authorize",
        "token_url": "https://www.strava.com/oauth/token",
        "userinfo_url": None,  # token-Response enthält athlete{}
        "scope": "read",
        "pkce": False,
    },
    "garmin": {
        "label": "Garmin",
        "authorize_url": "https://connect.garmin.com/oauth2Confirm",
        "token_url": "https://diauth.garmin.com/di-oauth2-service/oauth/token",
        "userinfo_url": "https://apis.garmin.com/wellness-api/rest/user/id",
        "scope": "",
        "pkce": True,
    },
}


# ---- Apple: client_secret wird aus dem .p8-Key signiert (kein statisches Secret) ----
# Apple verlangt als Web-client_secret ein ES256-JWT, das max. 6 Monate gültig ist.
# Wir erzeugen es aus den Apple-Schlüsseln und erneuern es automatisch -> kein
# manuelles Nachpflegen. Benötigte Env: OAUTH_APPLE_CLIENT_ID (= Services ID),
# OAUTH_APPLE_TEAM_ID, OAUTH_APPLE_KEY_ID und der Key als OAUTH_APPLE_PRIVATE_KEY
# (.p8-Inhalt) ODER OAUTH_APPLE_KEY_FILE (Pfad zur .p8-Datei).
_apple_secret_cache: dict = {"jwt": None, "exp": 0}


def _apple_private_key() -> str | None:
    raw = os.environ.get("OAUTH_APPLE_PRIVATE_KEY")
    if raw:
        return raw.replace("\\n", "\n")  # .env speichert Zeilenumbrüche oft als \n
    path = os.environ.get("OAUTH_APPLE_KEY_FILE")
    if path and os.path.isfile(path):
        with open(path) as fh:
            return fh.read()
    return None


def _apple_configured() -> bool:
    return bool(
        get_settings().oauth.get("apple", {}).get("client_id")
        and os.environ.get("OAUTH_APPLE_TEAM_ID")
        and os.environ.get("OAUTH_APPLE_KEY_ID")
        and _apple_private_key()
    )


def apple_client_secret() -> str:
    """Signiertes, gecachtes ES256-JWT als Apple-Web-client_secret (auto-erneuert)."""
    now = int(time.time())
    if _apple_secret_cache["jwt"] and _apple_secret_cache["exp"] - now > 3600:
        return _apple_secret_cache["jwt"]
    team = os.environ["OAUTH_APPLE_TEAM_ID"]
    kid = os.environ["OAUTH_APPLE_KEY_ID"]
    client_id = get_settings().oauth["apple"]["client_id"]  # Services ID
    exp = now + 150 * 24 * 3600  # < 6 Monate (Apple-Maximum)
    token = pyjwt.encode(
        {"iss": team, "iat": now, "exp": exp, "aud": "https://appleid.apple.com", "sub": client_id},
        _apple_private_key(),
        algorithm="ES256",
        headers={"kid": kid},
    )
    _apple_secret_cache.update(jwt=token, exp=exp)
    return token


def _creds(provider: str) -> dict:
    """client_id/client_secret des Providers; bei Apple wird das Secret signiert,
    falls kein statisches gesetzt ist (key-basierte Konfiguration)."""
    creds = dict(get_settings().oauth.get(provider, {}))
    if provider == "apple" and not creds.get("client_secret") and _apple_configured():
        creds["client_secret"] = apple_client_secret()
    return creds


def _enabled(provider: str) -> dict:
    cfg = PROVIDERS.get(provider)
    if cfg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown provider")
    creds = _creds(provider)
    if not creds.get("client_id") or not creds.get("client_secret"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not configured")
    return {**cfg, **creds}


def _redirect_uri(provider: str) -> str:
    return f"{get_settings().base_url}/api/auth/oauth/{provider}/callback"


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _versteckt(provider: str) -> bool:
    """Anbieter ist eingerichtet, soll aber (noch) NICHT als Knopf erscheinen.

    Gedacht fuer die Phase zwischen „eingerichtet" und „vom Anbieter freigegeben": Facebook
    liefert `public_profile`/`email` zunaechst nur an Konten mit einer Rolle in der App
    (Standard Access). Ein oeffentlicher Knopf wuerde also fuer JEDEN ANDEREN in einer
    Fehlermeldung enden. Mit `OAUTH_<P>_HIDDEN=1` bleibt der Anbieter voll funktionsfaehig —
    `/start` und `/callback` arbeiten normal, man kommt ueber die URL hinein und kann testen —,
    nur die Knopfleiste zeigt ihn nicht. Zum Freischalten die Zeile aus der .env nehmen.
    """
    return os.environ.get(f"OAUTH_{provider.upper()}_HIDDEN", "").strip() in ("1", "true", "yes")


def _hinweis(provider: str) -> str:
    """Zusatz am Knopf-Text, aus `OAUTH_<P>_NOTE`. Fuer befristete Zustaende gedacht — etwa einen
    Anbieter, der zwar sichtbar sein soll (Aufnahme fuers App-Review), aber noch nicht fuer alle
    funktioniert. Leer = kein Zusatz. Kein Rebuild noetig, die Login-Seite zeigt `label` an."""
    return os.environ.get(f"OAUTH_{provider.upper()}_NOTE", "").strip()


@router.get("/providers")
def providers(show: str | None = None) -> list[dict]:
    """Liste der aktivierten Provider (für die Login-Buttons).

    `show=<anbieter>` blendet EINEN versteckten Anbieter wieder ein (s. `_versteckt`). Gebaut
    fuer das App-Review von Meta (15.09.2026): der Pruefer muss den Facebook-Knopf sehen und
    anklicken koennen, waehrend er fuer alle anderen noch aus ist. Die Login-Seite reicht den
    Parameter aus ihrer eigenen URL durch, der Pruefer bekommt also einen Link wie
    `https://pumpfoil.org/login?show=facebook`.

    Kein Geheimnis und kein Risiko: der Anmeldeweg selbst (`/start`, `/callback`) war nie
    gesperrt — man kam schon immer ueber die URL hinein. Der Parameter macht nur den KNOPF
    sichtbar und erspart es, einen halbfertigen Anbieter fuer alle freizuschalten.
    """
    out = []
    for p, cfg in PROVIDERS.items():
        creds = _creds(p)
        if creds.get("client_id") and creds.get("client_secret") and (not _versteckt(p) or p == show):
            eintrag = {"id": p, "label": cfg["label"]}
            # Hinweis als EIGENES Feld, nicht an den Namen gehaengt: die Login-Seite setzt ihn
            # als Zeile ueber den Knopf, damit „Weiter mit Facebook" sauber lesbar bleibt.
            zusatz = _hinweis(p)
            if zusatz:
                eintrag["note"] = zusatz
            out.append(eintrag)
    return out


@router.get("/{provider}/start")
def start(provider: str, lang: str | None = None, app: int | None = None):
    """Startet den Login: leitet zum Provider-Consent weiter (state+PKCE im Cookie).

    `lang` = aktuell gewählte UI-Sprache der öffentlichen Seite; wird über ein Cookie
    durch den Redirect-Roundtrip getragen und bei NEUEN Konten als Profilsprache gesetzt.

    `app=1` = der Aufruf kommt aus einer NATIVEN APP, die den Systembrowser geöffnet hat
    (iOS `ASWebAuthenticationSession`, Android Custom Tabs). Dann endet der Callback nicht
    auf der Website, sondern auf `APP_SCHEMA` — daran erkennt das Betriebssystem, dass es
    zurück in die App gehört. Bewusst ein FESTES Ziel und kein Parameter: ein frei
    wählbares Rücksprungziel wäre eine offene Weiterleitung, über die sich ein fremder
    Anbieter unser frisches Token schicken lassen könnte."""
    cfg = _enabled(provider)
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": _redirect_uri(provider),
        "response_type": "code",
        "scope": cfg["scope"],
        "state": state,
    }
    if cfg.get("response_mode"):
        params["response_mode"] = cfg["response_mode"]
    verifier = ""
    if cfg.get("pkce"):
        verifier = secrets.token_urlsafe(48)
        challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
        params["code_challenge"] = challenge
        params["code_challenge_method"] = "S256"
    from urllib.parse import urlencode

    resp = RedirectResponse(f"{cfg['authorize_url']}?{urlencode(params)}")
    secure = get_settings().base_url.startswith("https")
    # Apple antwortet per response_mode=form_post -> ein CROSS-SITE-POST auf den Callback.
    # Bei SameSite=Lax würde der Browser die Cookies dabei NICHT mitschicken (-> "Invalid
    # OAuth state"). Daher für form_post-Provider SameSite=None (erfordert Secure).
    samesite = "none" if cfg.get("response_mode") == "form_post" else "lax"
    if samesite == "none":
        secure = True
    resp.set_cookie("oauth_state", state, max_age=600, httponly=True, secure=secure, samesite=samesite)
    if verifier:
        resp.set_cookie("oauth_pkce", verifier, max_age=600, httponly=True, secure=secure, samesite=samesite)
    if lang:
        resp.set_cookie("oauth_lang", _clean_lang(lang), max_age=600, httponly=True, secure=secure, samesite=samesite)
    if app:
        resp.set_cookie("oauth_app", "1", max_age=600, httponly=True, secure=secure, samesite=samesite)
    return resp


def _decode_id_token(id_token: str) -> dict:
    """JWT-Payload ohne Signaturprüfung lesen (kam direkt vom Token-Endpoint über TLS)."""
    try:
        payload = id_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:  # noqa: BLE001
        return {}


def _email_bestaetigt(claims: dict) -> bool:
    """Hat der Anbieter die E-Mail im id_token bestaetigt? Apple schickt den Wert als Text „true"."""
    return claims.get("email_verified") in (True, "true", "True")


def _identity(provider: str, cfg: dict, token: dict) -> tuple[str, str | None, str | None, bool]:
    """(subject, email, name, email_bestaetigt) aus Token-/Userinfo-Antwort des Providers ziehen."""
    if provider in ("google", "apple"):
        claims = _decode_id_token(token.get("id_token", ""))
        sub = claims.get("sub") or ""
        # Nur VORNAME als Anzeigename — kein Nachname (Datenschutz).
        name = claims.get("given_name") or (claims.get("name") or "").split(" ")[0].strip() or None
        return sub, claims.get("email"), name, _email_bestaetigt(claims)
    if provider == "facebook":
        # Graph API: Felder stehen schon in der `userinfo_url`. Nur VORNAME als Anzeigename
        # (kein Nachname) — dieselbe Regel wie bei Google/Apple.
        try:
            r = httpx.get(cfg["userinfo_url"],
                          headers={"Authorization": f"Bearer {token.get('access_token', '')}"},
                          timeout=15)
            data = r.json() if r.status_code == 200 else {}
        except Exception:  # noqa: BLE001
            data = {}
        sub = str(data.get("id") or "")
        name = (data.get("first_name") or "").strip() or None
        # Facebook gibt `email` nur heraus, wenn sie dort bestaetigt ist.
        return sub, (data.get("email") or None), name, bool(data.get("email"))
    if provider == "strava":
        ath = token.get("athlete") or {}
        sub = str(ath.get("id") or "")
        name = (ath.get("firstname") or "").strip() or None  # nur Vorname, kein Nachname
        return sub, None, name, False
    # garmin (+ generischer Fallback): User-ID separat abrufen
    access = token.get("access_token", "")
    sub = ""
    if cfg.get("userinfo_url"):
        try:
            r = httpx.get(cfg["userinfo_url"], headers={"Authorization": f"Bearer {access}"}, timeout=15)
            if r.status_code == 200:
                data = r.json()
                sub = str(data.get("userId") or data.get("sub") or data.get("id") or "")
        except Exception:  # noqa: BLE001
            sub = ""
    return sub, None, None, False


def _fallback_display_name(db: Session) -> str:
    """Eindeutiger Default-Anzeigename (Foiler / Foiler2 / …), wenn der Provider keinen
    Namen liefert (z. B. Apple ab dem 2. Login)."""
    base = "Foiler"
    name, i = base, 1
    while db.query(models.User).filter(func.lower(models.User.display_name) == name.lower()).first():
        i += 1
        name = f"{base}{i}"
        if i > 99999:
            break
    return name


@router.api_route("/{provider}/callback", methods=["GET", "POST"])
async def callback(
    provider: str,
    request: Request,
    db: Session = Depends(get_db),
    oauth_state: str | None = Cookie(None),
    oauth_pkce: str | None = Cookie(None),
    oauth_lang: str | None = Cookie(None),
    oauth_app: str | None = Cookie(None),
):
    """Tauscht den Code gegen ein Token, ermittelt die Identität, loggt ein/registriert
    und leitet mit unserem JWT zurück ins Frontend (#token=...)."""
    cfg = _enabled(provider)
    # Code/State aus Query (GET) oder Form (Apple form_post).
    params = dict(request.query_params)
    if request.method == "POST":
        params.update({k: v for k, v in (await request.form()).items()})
    code, state = params.get("code"), params.get("state")
    if not code or not state or state != oauth_state:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid OAuth state")

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": _redirect_uri(provider),
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
    }
    if cfg.get("pkce") and oauth_pkce:
        data["code_verifier"] = oauth_pkce
    try:
        tr = httpx.post(cfg["token_url"], data=data,
                        headers={"Accept": "application/json"}, timeout=20)
        token = tr.json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Token exchange failed") from exc
    if "access_token" not in token and "id_token" not in token:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "No token from provider")

    subject, email, name, bestaetigt = _identity(provider, cfg, token)
    if not subject:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "No identity from provider")

    user = _login_or_create(db, provider, subject, email, name, language=oauth_lang, email_bestaetigt=bestaetigt)
    jwt = create_access_token(user.id)
    # 303 (See Other): erzwingt GET auf das Frontend. Wichtig bei Apple, dessen Callback
    # ein POST ist — ein 307 würde die Methode beibehalten -> POST auf "/" -> 405.
    ziel = (f"{APP_SCHEMA}#token={jwt}" if oauth_app == "1"
            else f"{get_settings().base_url}/#token={jwt}")
    resp = RedirectResponse(ziel, status_code=303)
    resp.delete_cookie("oauth_state")
    resp.delete_cookie("oauth_pkce")
    resp.delete_cookie("oauth_lang")
    resp.delete_cookie("oauth_app")
    return resp


# ---------------------------------------------------------------- Find-or-create ----
def _login_or_create(db: Session, provider: str, subject: str, email: str | None, name: str | None,
                     language: str | None = None, email_bestaetigt: bool = False) -> models.User:
    """Verknüpfte Identität finden oder Konto anlegen (E-Mail-Merge). Shared von
    Web-Redirect-Callback UND nativen Sign-in-Endpoints. `language` = gewünschte
    Profilsprache (UI-Sprache bei der Registrierung); greift NUR bei NEUEN Konten.

    E-MAIL-MERGE (Security-Review 29.10.2026): Die Registrierung mit Passwort bestaetigt E-Mails nicht.
    Wer fremd@… vorab mit eigenem Passwort registrierte, bekam frueher das Konto des echten Besitzers,
    sobald der sich erstmals per Google/Apple anmeldete — mit Passwort des Angreifers, und alle
    weiteren Aufnahmen des Opfers landeten dort. Jetzt:
      * zusammengefuehrt wird nur, wenn der Anbieter die E-Mail BESTAETIGT hat (sonst fehlt der
        Nachweis, dass sie dem Anmeldenden gehoert -> eigenes neues Konto);
      * traegt das Konto noch KEINE Anbieter-Anmeldung, stammt sein Passwort aus der Zeit vor diesem
        Nachweis. Es wird verworfen, alle Sitzungen enden, und der Besitzer bekommt eine Mail (wer
        das Passwort selbst gesetzt hatte, setzt es per „Passwort vergessen" neu).
    """
    ident = db.query(models.OAuthIdentity).filter_by(provider=provider, subject=subject).first()
    if ident:
        user = db.get(models.User, ident.user_id)
    else:
        user = None
        if email and email_bestaetigt:
            user = db.query(models.User).filter(func.lower(models.User.email) == email.lower()).first()
            if user is not None and not user.blocked and db.query(models.OAuthIdentity).filter_by(
                    user_id=user.id).first() is None:
                _passwort_vor_nachweis_verwerfen(db, user, provider)
        if user is None and email and db.query(models.User).filter(
                func.lower(models.User.email) == email.lower()).first() is not None:
            # E-Mail vergeben, aber unbestaetigt -> eigenes Konto mit Ersatzadresse (eindeutige Spalte).
            email = None
        if user is None:  # neues Konto
            from ..federation.auftritt import registrierung_offen   # Federation: neue Konten abgeschaltet?
            if not registrierung_offen(db):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is closed on this server")
            login_email = (email or f"{provider}_{subject}@oauth.local").lower()
            # Echten (Vor-)Namen übernehmen; bei Kollision automatisch durchnummerieren
            # (Jan -> Jan2). Apple/Google liefern oft keinen Namen -> Fallback "FoilerN".
            cleaned = (name or "").strip()
            display = (next_free_display_name(db, cleaned)
                       if 2 <= len(cleaned) <= 40 else _fallback_display_name(db))
            user = models.User(
                email=login_email,
                password_hash=hash_password(secrets.token_urlsafe(24)),
                display_name=display,
                language=_clean_lang(language),
                # Automatische Store-Pruefkonten gar nicht erst sichtbar werden lassen
                # (s. accounts.ist_store_roboter_adresse).
                hidden=ist_store_roboter_adresse(login_email) or None,
            )
            db.add(user)
            db.flush()
        db.add(models.OAuthIdentity(user_id=user.id, provider=provider, subject=subject))
    if user is None or user.blocked:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account unavailable")
    db.commit()
    return user


def _passwort_vor_nachweis_verwerfen(db: Session, user: models.User, provider: str) -> None:
    """S. `_login_or_create`: Passwort ungueltig machen, alle Sitzungen beenden, Besitzer informieren."""
    from .. import sitzungen
    from ..mailer import send_email
    user.password_hash = hash_password(secrets.token_urlsafe(24))
    sitzungen.alle_beenden(db, user)
    anbieter = {"google": "Google", "apple": "Apple", "facebook": "Facebook"}.get(provider, provider)
    try:
        send_email(
            user.email, "Pumpfoil: Anmeldung verknüpft / sign-in linked",
            f"Hallo,\n\ndein Pumpfoil-Konto ist jetzt mit deiner {anbieter}-Anmeldung verknüpft. Zur Sicherheit "
            "wurde das bisherige Passwort deaktiviert und alle Geräte wurden abgemeldet. Du kannst dich weiter "
            f"mit {anbieter} anmelden oder unter „Passwort vergessen“ ein neues Passwort setzen.\n\n"
            f"Hi,\n\nyour Pumpfoil account is now linked to your {anbieter} sign-in. For your security the "
            "previous password was deactivated and all devices were signed out. Keep signing in with "
            f"{anbieter}, or set a new password via “Forgot password”.\n")
    except Exception:  # noqa: BLE001 — die Anmeldung haengt nicht an der Mail
        import logging
        logging.getLogger(__name__).exception("Mail nach Konto-Verknuepfung fehlgeschlagen (u%s)", user.id)


# ------------------------------------------------------------- Native Sign-in ----
# iOS „Sign in with Apple" / Android „Sign in with Google": die App holt sich vom
# System ein signiertes id_token und schickt es hierher. Wir verifizieren es gegen
# die JWKS des Providers (Signatur + audience), dann find-or-create + unser JWT.
_APPLE_JWKS = "https://appleid.apple.com/auth/keys"
_APPLE_ISS = "https://appleid.apple.com"
_GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
_GOOGLE_ISS = {"https://accounts.google.com", "accounts.google.com"}


class NativeAuthIn(BaseModel):
    id_token: str
    name: str | None = None   # Apple liefert den Namen nur beim 1. Login (über die App)
    language: str | None = None  # App-UI-Sprache -> Profilsprache bei NEUEM Konto


def _csv(*vals: str | None) -> list[str]:
    out: list[str] = []
    for v in vals:
        if v:
            out.extend(a.strip() for a in v.split(",") if a.strip())
    return list(dict.fromkeys(out))  # dedupe, Reihenfolge erhalten


def _apple_audiences() -> list[str]:
    # Native-Token-audience = App-Bundle-ID. Default = iOS-Bundle; per Env erweiterbar.
    return _csv(os.environ.get("OAUTH_APPLE_NATIVE_AUD"), "org.pumpfoil.coolwatch")


def _google_audiences() -> list[str]:
    # audience = Google-OAuth-Client-ID(s) (Android/Web/iOS). Aus Env oder Settings.
    cfg_cid = get_settings().oauth.get("google", {}).get("client_id")
    return _csv(os.environ.get("OAUTH_GOOGLE_NATIVE_AUD"),
                os.environ.get("OAUTH_GOOGLE_CLIENT_ID"), cfg_cid)


def _verify_id_token(id_token: str, jwks_url: str, audiences: list[str]) -> dict:
    try:
        key = PyJWKClient(jwks_url).get_signing_key_from_jwt(id_token)
        return pyjwt.decode(id_token, key.key, algorithms=["RS256"], audience=audiences)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid identity token") from exc


@router.post("/native/apple", response_model=TokenOut)
def native_apple(body: NativeAuthIn, db: Session = Depends(get_db)) -> TokenOut:
    claims = _verify_id_token(body.id_token, _APPLE_JWKS, _apple_audiences())
    if claims.get("iss") != _APPLE_ISS or not claims.get("sub"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Apple token")
    user = _login_or_create(db, "apple", claims["sub"], claims.get("email"), body.name, language=body.language,
                            email_bestaetigt=_email_bestaetigt(claims))
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/native/google", response_model=TokenOut)
def native_google(body: NativeAuthIn, db: Session = Depends(get_db)) -> TokenOut:
    auds = _google_audiences()
    if not auds:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google sign-in not configured")
    claims = _verify_id_token(body.id_token, _GOOGLE_JWKS, auds)
    if claims.get("iss") not in _GOOGLE_ISS or not claims.get("sub"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token")
    user = _login_or_create(db, "google", claims["sub"], claims.get("email"), body.name or claims.get("name"),
                            language=body.language, email_bestaetigt=_email_bestaetigt(claims))
    return TokenOut(access_token=create_access_token(user.id))


# ---------------------------------------------------------------------------
# Facebook: Data Deletion Request Callback
#
# Meta verlangt das, BEVOR eine App live gehen darf: wer bei Facebook die Verbindung zu unserer
# App kappt, loest damit eine Loeschanfrage aus. Facebook schickt einen `signed_request` (mit
# unserem App-Geheimnis signiert) und erwartet JSON mit `url` und `confirmation_code` — HTML
# oder ein fehlendes Feld gilt als Fehlschlag, und ein spaeter still scheiternder Callback kann
# eine bereits freigegebene App einschraenken.
#
# WAS WIR LOESCHEN: die Verknuepfung zu Facebook (`oauth_identities`). Das KONTO bleibt stehen.
# Das ist Absicht und muss so bleiben, solange Jan nichts anderes sagt: an einem Konto haengen
# Aufnahmen, Rekorde und Beitraege anderer Leute, und ein von aussen ausgeloester Webhook ist
# nicht der Ort, an dem so etwas unwiderruflich verschwindet. Die vollstaendige Loeschung gibt es
# weiterhin im Profil (DELETE /api/auth/me) — dort, wo der Mensch sie bewusst ausloest.
_FB_SIGNED_ALG = "HMAC-SHA256"


def _fb_signed_request(roh: str, secret: str) -> dict | None:
    """`signed_request` pruefen und auspacken. None = Signatur falsch oder unlesbar."""
    try:
        sig_b64, payload_b64 = roh.split(".", 1)
    except ValueError:
        return None

    def _b64(teil: str) -> bytes:
        return base64.urlsafe_b64decode(teil + "=" * (-len(teil) % 4))

    try:
        sig = _b64(sig_b64)
        daten = json.loads(_b64(payload_b64))
    except Exception:  # noqa: BLE001
        return None
    if daten.get("algorithm") != _FB_SIGNED_ALG:
        return None
    erwartet = hmac.new(secret.encode(), payload_b64.encode(), hashlib.sha256).digest()
    # Zeitkonstant vergleichen — ein `==` waere hier eine Einladung zum Ausprobieren.
    if not hmac.compare_digest(sig, erwartet):
        return None
    return daten


@router.post("/facebook/data-deletion")
async def facebook_data_deletion(request: Request, db: Session = Depends(get_db)) -> dict:
    """Loeschanfrage aus Facebook. Trennt die Verknuepfung; das Konto bleibt bestehen."""
    creds = _creds("facebook")
    secret = creds.get("client_secret")
    if not secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not configured")
    form = await request.form()
    daten = _fb_signed_request(str(form.get("signed_request") or ""), secret)
    if not daten or not daten.get("user_id"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "bad signed_request")

    subject = str(daten["user_id"])
    (db.query(models.OAuthIdentity)
       .filter(models.OAuthIdentity.provider == "facebook",
               models.OAuthIdentity.subject == subject).delete(synchronize_session=False))
    db.commit()

    # Der Code muss die Anfrage wiederauffindbar machen — ohne die Facebook-ID preiszugeben,
    # denn die Statusseite ist oeffentlich. Ein Hash mit unserem Geheimnis leistet beides.
    code = hmac.new(secret.encode(), f"fbdel:{subject}".encode(), hashlib.sha256).hexdigest()[:16]
    basis = get_settings().base_url.rstrip("/")
    return {"url": f"{basis}/datenloeschung?code={code}", "confirmation_code": code}
