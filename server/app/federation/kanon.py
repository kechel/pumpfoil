"""Kanonische JSON-Bytes fuer Signaturen nach RFC 8785 (JSON Canonicalization Scheme, JCS) — 12.11.2026.

Anlass (Jans Auftrag Konformitaetspruefung, Punkt 1): sobald fremde Implementierungen signieren,
muessen zwei Knoten aus demselben Inhalt exakt dieselben Bytes bilden. Pythons json.dumps(sort_keys=True) weicht von
JavaScript/RFC 8785 ab: 410.0 statt 410, 1e-07 statt 1e-7, Schluessel nach Codepunkt statt UTF-16-Einheiten.

Regeln (RFC 8785): keine Leerzeichen; Objektschluessel nach UTF-16-Codeeinheiten sortiert; Strings mit minimalem Escape
(\\" \\\\ \\b \\f \\n \\r \\t, sonst \\u00XX nur fuer Steuerzeichen < 0x20), sonst UTF-8; Zahlen wie ECMAScript
Number.prototype.toString (IEEE-754-Double, kuerzeste Darstellung); NaN/Unendlich sind unzulaessig.
Signierte Inhalte tragen `"kanon": "jcs1"`; dann MUSS der signierte String genau jcs(json.loads(string)) sein.
"""
from __future__ import annotations

import json
import math
from decimal import Decimal

MARKE = "jcs1"


def _zahl(x) -> str:
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, int):
        if abs(x) > 2 ** 53:
            raise ValueError("Ganzzahl ausserhalb des sicheren Bereichs (2^53)")
        return str(x)
    f = float(x)
    if math.isnan(f) or math.isinf(f):
        raise ValueError("NaN/Unendlich nicht erlaubt")
    if f == 0:
        return "0"
    # repr() liefert wie ECMAScript die kuerzeste Rundlauf-Ziffernfolge; nur das Format unterscheidet sich.
    vz, dig, ex = Decimal(repr(f)).as_tuple()
    ziffern = "".join(map(str, dig)).lstrip("0")
    stumm = len(ziffern) - len(ziffern.rstrip("0"))
    ziffern = ziffern.rstrip("0")
    k = len(ziffern)
    n = k + ex + stumm                              # Wert = 0.ziffern * 10^n
    neg = bool(vz)
    if k <= n <= 21:
        s = ziffern + "0" * (n - k)
    elif 0 < n <= 21:
        s = ziffern[:n] + "." + ziffern[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + ziffern
    else:
        ex = n - 1
        s = (ziffern[0] + ("." + ziffern[1:] if k > 1 else "")) + "e" + ("+" if ex >= 0 else "-") + str(abs(ex))
    return ("-" if neg else "") + s


_ESC = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def _text(s: str) -> str:
    out = []
    for ch in s:
        if ch in _ESC:
            out.append(_ESC[ch])
        elif ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _utf16(k: str) -> list[int]:
    b = k.encode("utf-16-be")
    return [int.from_bytes(b[i:i + 2], "big") for i in range(0, len(b), 2)]


def jcs(x) -> str:
    if x is None:
        return "null"
    if isinstance(x, (bool, int, float)):
        return _zahl(x)
    if isinstance(x, str):
        return _text(x)
    if isinstance(x, (list, tuple)):
        return "[" + ",".join(jcs(v) for v in x) + "]"
    if isinstance(x, dict):
        teile = sorted(((str(k), v) for k, v in x.items()), key=lambda kv: _utf16(kv[0]))
        return "{" + ",".join(_text(k) + ":" + jcs(v) for k, v in teile) + "}"
    raise TypeError(f"nicht serialisierbar: {type(x).__name__}")


def jcs_bytes(x) -> bytes:
    return jcs(x).encode("utf-8")


def ist_kanonisch(inhalt: str) -> bool:
    """Ist ein signierter String genau die kanonische Form seines Inhalts? (nur fuer Inhalte mit kanon=jcs1 Pflicht)"""
    try:
        return jcs(json.loads(inhalt, parse_constant=_kein_nan)) == inhalt
    except (ValueError, TypeError):
        return False


def _kein_nan(c):
    raise ValueError(f"{c} nicht erlaubt")


def pruef_marke(inhalt: str) -> bool:
    """True, wenn der Inhalt gueltig ist: ohne Marke (aeltere Fassung) immer, mit Marke nur in kanonischer Form."""
    try:
        d = json.loads(inhalt, parse_constant=_kein_nan)
    except ValueError:
        return False
    if isinstance(d, dict) and d.get("kanon") == MARKE:
        return jcs(d) == inhalt
    return True


def text(d: dict) -> str:
    """Signier-Text fuer einen Inhalt: Marke dazu, Nicht-JSON-Typen (datetime, Decimal …) als String, dann JCS."""
    return jcs(json.loads(json.dumps({**d, "kanon": MARKE}, default=str)))
