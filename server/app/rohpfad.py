"""Pfad in einen Session-Ordner, der auch in dessen Rohdaten-Paket (`roh.zip`) sieht — docs/ROHDATEN-PAKETE.md (22.12.2026).

`storage.session_dir()` liefert so einen Pfad. Alles, was Rohdaten liest (Auswertung, Export, Federation, Skripte), arbeitet damit
unveraendert weiter, egal ob die Bloecke einzeln liegen oder gepackt sind. Regeln:
  * eine einzelne Datei hat Vorrang vor dem Eintrag im Paket (nachgereichte/korrigierte Bloecke),
  * geschrieben wird immer einzeln,
  * gelistet wird erst die Platte, dann das Paket: loescht der Packlauf gerade, fehlt trotzdem nie etwas.
"""
from __future__ import annotations

import fnmatch
import io
import os
import re
import stat
import struct
import threading
import zipfile
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

ARTEN = ("gps", "accel", "gyro", "mag", "hr")
PAKET = "roh.zip"
_NUR_PAKET: ContextVar[bool] = ContextVar("nur_paket", default=False)     # Pruefung im Packlauf: Einzeldateien ausblenden
_NIE_PAKET: ContextVar[bool] = ContextVar("nie_paket", default=False)     # dito: Paket ausblenden


@contextmanager
def nur_paket():
    t = _NUR_PAKET.set(True)
    try:
        yield
    finally:
        _NUR_PAKET.reset(t)


@contextmanager
def nie_paket():
    t = _NIE_PAKET.set(True)
    try:
        yield
    finally:
        _NIE_PAKET.reset(t)


def zeit_aus_extra(z: zipfile.ZipInfo) -> int:
    """Aenderungszeit (Unix-Sekunden) aus dem ZIP-Zusatzfeld „UT" (0x5455)."""
    x = z.extra
    while len(x) >= 4:
        art, n = struct.unpack("<HH", x[:4])
        if art == 0x5455 and n >= 5:
            return struct.unpack("<i", x[5:9])[0]
        x = x[4 + n:]
    return 0


class Paket:
    """Geoeffnetes roh.zip mit Verzeichnis je Art. Lesen prueft die CRC32 (zipfile)."""

    def __init__(self, pfad: str):
        self.zf = zipfile.ZipFile(pfad)
        self.arten: dict[str, dict[str, zipfile.ZipInfo]] = {}
        for z in self.zf.infolist():
            art, _, name = z.filename.partition("/")
            if name and art in ARTEN:
                self.arten.setdefault(art, {})[name] = z

    def info(self, art: str, name: str) -> zipfile.ZipInfo | None:
        return self.arten.get(art, {}).get(name)

    def lesen(self, art: str, name: str) -> bytes:
        return self.zf.read(self.arten[art][name])


_OFFEN: OrderedDict[str, tuple[tuple, Paket]] = OrderedDict()
_SPERRE = threading.Lock()
_BEHALTEN = 6


def paket(wurzel: str) -> Paket | None:
    """Paket der Session, None = keins. Die letzten paar bleiben offen (Erkennung an Inode/Groesse/Zeit)."""
    if _NIE_PAKET.get():
        return None
    p = wurzel + "/" + PAKET
    try:
        s = os.stat(p)
    except OSError:
        return None
    marke = (s.st_ino, s.st_size, s.st_mtime_ns)
    with _SPERRE:
        e = _OFFEN.get(p)
        if e and e[0] == marke:
            _OFFEN.move_to_end(p)
            return e[1]
    neu = Paket(p)                      # kaputtes Paket: Ausnahme, nie still „keine Daten"
    with _SPERRE:
        _OFFEN[p] = (marke, neu)
        while len(_OFFEN) > _BEHALTEN:
            _OFFEN.popitem(last=False)  # schliesst sich selbst, sobald niemand mehr liest
    return neu


def _muster_regex(muster: str) -> re.Pattern:
    """Suchmuster mit Ordnern (`accel/*.bin`, `**/*.json`) — PurePath.full_match gibt es erst ab Python 3.13."""
    out = []
    teile = [t for t in muster.split("/") if t]
    for i, t in enumerate(teile):
        letzter = i == len(teile) - 1
        if t == "**":
            out.append(".*" if letzter else "(?:[^/]+/)*")
        else:
            out.append(re.sub(r"(?<!\\)\.\*", "[^/]*", fnmatch.translate(t).removeprefix("(?s:").removesuffix(")\\Z").removesuffix(")\\z")) + ("" if letzter else "/"))
    return re.compile("".join(out), re.S)


class RohPfad(type(Path())):
    """Path mit Blick ins Paket. `_wurzel` = Session-Ordner; ohne sie ein ganz normaler Pfad."""

    _wurzel: str | None = None

    @classmethod
    def fuer(cls, ordner: Path) -> "RohPfad":
        p = cls(ordner)
        p._wurzel = os.fspath(p)
        return p

    def with_segments(self, *teile):
        n = type(self)(*teile)
        n._wurzel = self._wurzel
        return n

    # ------------------------------------------------------------ Lage
    def _lage(self) -> tuple[str | None, str | None] | None:
        """(None, None) = Session-Ordner, (art, None) = Block-Ordner, (art, name) = Block; None = alles andere."""
        w = self._wurzel
        if w is None:
            return None
        s = os.fspath(self)
        if s == w:
            return None, None
        if not s.startswith(w + "/"):
            return None
        t = s[len(w) + 1:].split("/")
        if t[0] not in ARTEN or len(t) > 2:
            return None
        return t[0], (t[1] if len(t) == 2 else None)

    def _im_paket(self):
        """(Paket, art, name) wenn dieser Block bzw. Block-Ordner im Paket steckt, sonst None."""
        l = self._lage()
        if not l or l[0] is None:
            return None
        p = paket(self._wurzel)
        if p is None or l[0] not in p.arten or (l[1] is not None and l[1] not in p.arten[l[0]]):
            return None
        return p, l[0], l[1]

    def _einzeln_sichtbar(self) -> bool:
        if not _NUR_PAKET.get():
            return True
        l = self._lage()
        return not l or l[0] is None

    def _ist(self, art, follow_symlinks: bool) -> bool:
        # selbst gefragt statt super().is_dir(follow_symlinks=…): das Argument kennt pathlib erst ab Python 3.13
        try:
            return art(os.stat(os.fspath(self), follow_symlinks=follow_symlinks).st_mode)
        except OSError:
            return False

    # ------------------------------------------------------------ Fragen
    def exists(self, *, follow_symlinks=True) -> bool:
        return (self._einzeln_sichtbar() and (os.path.exists if follow_symlinks else os.path.lexists)(os.fspath(self))) or self._im_paket() is not None

    def is_file(self, *, follow_symlinks=True) -> bool:
        if self._einzeln_sichtbar() and self._ist(stat.S_ISREG, follow_symlinks):
            return True
        t = self._im_paket()
        return t is not None and t[2] is not None

    def is_dir(self, *, follow_symlinks=True) -> bool:
        if self._einzeln_sichtbar() and self._ist(stat.S_ISDIR, follow_symlinks):
            return True
        t = self._im_paket()
        return t is not None and t[2] is None

    def stat(self, *, follow_symlinks=True):
        if self._einzeln_sichtbar():
            try:
                return super().stat(follow_symlinks=follow_symlinks)
            except FileNotFoundError:
                pass
        t = self._im_paket()
        if t is None:
            raise FileNotFoundError(2, "No such file or directory", os.fspath(self))
        if t[2] is None:
            return os.stat_result((0o040755, 0, 0, 2, 0, 0, 0, 0, 0, 0))
        z = t[0].info(t[1], t[2])
        zeit = zeit_aus_extra(z)
        return os.stat_result((0o100644, 0, 0, 1, 0, 0, z.file_size, zeit, zeit, zeit))

    # ------------------------------------------------------------ Listen
    def iterdir(self):
        l = self._lage()
        if l is None or l[1] is not None:
            yield from super().iterdir()
            return
        namen: set[str] = set()
        da = False
        if self._einzeln_sichtbar():
            try:
                namen = set(os.listdir(self))
                da = True
            except FileNotFoundError:
                pass
        if l[0] is None:
            namen = {n for n in namen if not n.startswith(PAKET)}
            if _NUR_PAKET.get():
                namen -= set(ARTEN)
        p = paket(self._wurzel)                     # NACH der Platte (Packlauf loescht erst, wenn das Paket liegt)
        if p is not None:
            namen |= set(p.arten) if l[0] is None else set(p.arten.get(l[0], ()))
        if not da and not namen:
            raise FileNotFoundError(2, "No such file or directory", os.fspath(self))
        for n in namen:
            yield self / n

    def _alle(self, vor: str = ""):
        for x in self.iterdir():
            rel = vor + x.name
            yield rel, x
            if x.is_dir() and not x.is_symlink():
                if isinstance(x, RohPfad):
                    yield from x._alle(rel + "/")

    def _muster(self, pattern: str, rekursiv: bool):
        if not rekursiv and "/" not in pattern and "**" not in pattern:
            try:
                yield from (x for x in self.iterdir() if fnmatch.fnmatchcase(x.name, pattern))
            except (FileNotFoundError, NotADirectoryError):
                pass
            return
        m = _muster_regex("**/" + pattern if rekursiv else pattern)
        try:
            for rel, x in self._alle():
                if m.fullmatch(rel):
                    yield x
        except (FileNotFoundError, NotADirectoryError):
            pass

    def glob(self, pattern, **kw):
        if self._lage() is None:
            return super().glob(pattern, **kw)
        return self._muster(os.fspath(pattern), False)

    def rglob(self, pattern, **kw):
        if self._lage() is None:
            return super().rglob(pattern, **kw)
        return self._muster(os.fspath(pattern), True)

    # ------------------------------------------------------------ Lesen und Schreiben
    def read_bytes(self) -> bytes:
        if self._einzeln_sichtbar():
            try:
                with open(os.fspath(self), "rb") as f:
                    return f.read()
            except FileNotFoundError:
                pass
        t = self._im_paket()
        if t is None or t[2] is None:
            raise FileNotFoundError(2, "No such file or directory", os.fspath(self))
        return t[0].lesen(t[1], t[2])

    def read_text(self, encoding=None, errors=None, newline=None) -> str:
        return io.TextIOWrapper(io.BytesIO(self.read_bytes()), encoding=encoding or "utf-8", errors=errors, newline=newline).read()

    def open(self, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
        if any(c in mode for c in "wxa+"):
            l = self._lage()
            if l and l[1] is not None:
                if "a" in mode or "+" in mode or "x" in mode:
                    entpacken(self._wurzel)         # Anhaengen/Aendern an Ort und Stelle: braucht die echte Datei
                os.makedirs(os.path.dirname(os.fspath(self)), exist_ok=True)      # leere Block-Ordner raeumt der Packlauf weg
            return super().open(mode, buffering, encoding, errors, newline)
        if self._einzeln_sichtbar():
            try:
                return super().open(mode, buffering, encoding, errors, newline)
            except FileNotFoundError:
                pass
        b = io.BytesIO(self.read_bytes())
        return b if "b" in mode else io.TextIOWrapper(b, encoding=encoding or "utf-8", errors=errors, newline=newline)

    # ------------------------------------------------------------ Verschieben/Loeschen: erst auspacken, sonst taucht es wieder auf
    def unlink(self, missing_ok=False):
        if self._im_paket() is not None:
            entpacken(self._wurzel)
        return super().unlink(missing_ok)

    def rename(self, target):
        if self._im_paket() is not None:
            entpacken(self._wurzel)
        return super().rename(target)

    def replace(self, target):
        if self._im_paket() is not None:
            entpacken(self._wurzel)
        return super().replace(target)


def entpacken(wurzel: str | os.PathLike) -> int:
    """Paket wieder in einzelne Dateien aufloesen (vorhandene einzelne gelten weiter). -> Zahl der geschriebenen Dateien."""
    w = os.fspath(wurzel)
    p = paket(w)
    if p is None:
        return 0
    n = 0
    for art, eintraege in p.arten.items():
        os.makedirs(f"{w}/{art}", exist_ok=True)
        for name, z in eintraege.items():
            ziel = f"{w}/{art}/{name}"
            if os.path.exists(ziel):
                continue
            with open(ziel + ".neu", "wb") as f:
                f.write(p.lesen(art, name))
            zeit = zeit_aus_extra(z)
            if zeit:
                os.utime(ziel + ".neu", (zeit, zeit))
            os.replace(ziel + ".neu", ziel)
            n += 1
    os.unlink(w + "/" + PAKET)
    return n
