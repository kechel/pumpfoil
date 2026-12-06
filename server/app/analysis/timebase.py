"""Erkennung v2 — Schritt 1: EINE gemessene Zeitachse (docs/detector-v2.md, Abschnitt 1).

Nullpunkt ist der Session-Start; alles hier spricht **Millisekunden seit Session-Start**.
Indizes existieren nur innerhalb dieses Moduls, sie werden nie nach außen als Anker gereicht.

Warum das ein eigenes Modul ist: in v1 wird die Accel-Zeitachse aus einer Rate GESCHÄTZT und
der Zuschnitt an einer anderen Stelle angewandt als der Ausschluss — Segmente tragen dann auf
den Trim re-basierte Zeiten, `excluded_ranges` dagegen Session-Zeiten. Dieselbe Falle hat
zweimal zugeschlagen (Aussortieren in Session A, Accel-Fenster in Session B). Hier gibt es genau eine (Fall 2026-08-01-w)
Achse, genau eine Stelle für Trim/Ausschluss und Session-Koordinaten bis zum Schluss.

Rangfolge für die Accel-Achse (Entwurf, Abschnitt 1):
  1. `t0_ms` je Chunk (`storage.load_accel_t0`) — die Uhr weiß, wann der Chunk begann.
  2. sonst die aus den Daten GEMESSENE Rate (samples / GPS-Dauer).
  3. Die getaggte Rate (`session.accel_hz`) ist NIE Wahrheit, nur Plausibilitätsschranke.
Die Herkunft wird mitgeschrieben (`source`), damit Zahlen von einer unsicheren Achse
gekennzeichnet statt als exakt ausgegeben werden.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# --- Plausibilitätsschranken für die Chunk-Startzeiten ---------------------------------
# Der Ingest-Vertrag hat `t0_ms` als int mit Default 0 (schemas.py) und der Speicher legt die
# Sidecar-Datei an, sobald der Wert nicht None ist (storage.py). Ein Client, der t0_ms gar nicht
# schickt, erzeugt damit für JEDEN Chunk eine "0". Die Sidecars sind also NICHT blind belastbar.
# Deshalb hier drei Prüfungen, bevor die Achse als exakt gilt:
#   (a) jeder Accel-Chunk hat eine Startzeit,
#   (b) die Startzeiten wachsen streng (lauter Nullen fällt damit raus),
#   (c) die daraus folgende Rate ist überhaupt plausibel.
#
# ACHTUNG bei (c) — hier stand bis 2026-08-10 ein Band von (0.5, 2.0) um die GETAGGTE Rate, und
# das hat eine korrekte Achse verworfen: Wear/Apple fordern 25 Hz an und bekommen 50 Hz, also
# 50.19/25 = 2.0076 — 0.4 % über der Schranke. Ergebnis war der Rückfall auf eine einzige
# Durchschnittsrate, deren Zeitversatz auf +171 s wuchs (Session A: mitten im Lauf hörten die (Fall 2026-08-10-af)
# erkannten Pumps auf, weil 124 s daneben gelesen wurde; 10 Sessions betroffen). Die getaggte Rate
# ist laut Docstring oben NIE Wahrheit — sie darf die gemessene Achse also nicht kippen. Was hier
# wirklich abzufangen ist, ist Unsinn, und dafür gibt es die spezifischeren Prüfungen: Default-
# Nullen fallen bei (b) durch, eine fremde Zeitbasis (Uhrzeit statt Laufzeit) an
# T0_OVERRUN_TOLERANCE_MS. Bleibt eine absolute Plausibilität plus ein sehr weites Verhältnis-Band.
#
# Die OBERE Grenze wandert deshalb von 2.0 auf 4.0 — gedeckt durch die Messung: alle Sessions, bei
# denen die Bandprüfung eine brauchbare Achse verworfen hat, liegen beim Verhältnis 2.01…2.54
# (50/25 bzw. 126/50). Die UNTERE bleibt bei 0.5, und das ist Absicht: eine Chunk-Rate weit UNTER
# der getaggten heißt lange Pausen zwischen den Chunks, und dort verteilt `_accel_chunk_axis` die
# Samples eines Chunks über die ganze Lücke bis zum nächsten (Rate = counts/Abstand). Nachgeprüft an
# Session B (5.87 Hz): die exakte Achse liegt dort 203 s neben den Läufen, ist also NICHT besser als die
# Durchschnittsrate. Seit 06.12.2026 wird die Chunk-Dauer bei Sensor-Pausen getrennt geschaetzt (PAUSE_* unten): die
# Bloecke vor einer Pause bekommen die Rate der dichten Bloecke, die Pause bleibt Luecke — damit besteht die Kette die
# Bandpruefung wieder. Ohne erkannte Pause bleibt es bei der Bandpruefung. -> docs/DATA-PIPELINE.md §9.3
T0_RATE_ABS_HZ = (1.0, 400.0)  # absolute Plausibilität der aus t0_ms folgenden Chunk-Rate
T0_RATE_BAND = (0.5, 4.0)      # Chunk-Rate / getaggte Rate; oben gelockert, unten bewusst nicht
# Die Chunk-Kette darf das GPS-Ende nicht deutlich überragen — sonst zeigen die Startzeiten auf
# eine andere Zeitbasis (z. B. Uhrzeit statt Laufzeit) und sind als Session-Offset unbrauchbar.
T0_OVERRUN_TOLERANCE_MS = 60_000


@dataclass
class TimeBase:
    """Eine Session auf EINER Zeitachse. Alle *_ms sind Session-Millisekunden."""

    gps: list                       # [[t_ms, lat, lon, v_mps, hr, hacc], …] im Auswertefenster
    t_gps_ms: np.ndarray            # (Ng,) Session-ms je GPS-Sample
    accel: np.ndarray               # (Na, 3) int16 roh, im Auswertefenster
    t_accel_ms: np.ndarray          # (Na,) Session-ms je Accel-Sample
    accel_scale: int
    source: str                     # exact_chunks | measured_rate | uncertain | none
    accel_hz: float | None          # effektive Rate der Achse (None ohne Accel)
    accel_hz_tagged: float | None
    accel_hz_measured: float | None
    accel_hz_deviation: float | None  # (gemessen − getaggt) / getaggt, relativ
    window_start_ms: int            # Beginn des Auswertefensters (Trim)
    window_end_ms: int              # Ende des Auswertefensters (Trim)
    excluded_ranges: list = field(default_factory=list)   # [(a_ms, b_ms), …], Session-Koordinaten
    notes: list = field(default_factory=list)             # warum die Herkunft so ausfiel
    # Sensor-Pausen (s. PAUSE_*): Zeitfenster [(a_ms, b_ms), …] in Session-ms, in denen es WIRKLICH Messwerte gibt.
    # None = keine Pausen-Achse (der Normalfall: lueckenlos, oder eine andere Achse) — dann gilt alles wie bisher.
    abdeckung: list | None = None

    @property
    def has_accel(self) -> bool:
        return self.accel.shape[0] > 0

    @property
    def duration_ms(self) -> int:
        return max(int(self.window_end_ms - self.window_start_ms), 0)

    def provenance(self) -> dict:
        """Herkunfts-Block für metrics — gehört an jede Zahl, die von der Accel-Achse abhängt."""
        return {
            "time_base": self.source,
            "accel_hz": round(self.accel_hz, 3) if self.accel_hz else None,
            "accel_hz_tagged": self.accel_hz_tagged,
            "accel_hz_measured": round(self.accel_hz_measured, 3) if self.accel_hz_measured else None,
            "accel_hz_deviation": round(self.accel_hz_deviation, 4) if self.accel_hz_deviation is not None else None,
            "time_base_notes": list(self.notes),
        }


# Luecken zwischen den Chunks (Speicher-Sparen der Uhr, Garmin ab 1.0.92): die Uhr speichert nur
# um bewegte Abschnitte herum und beginnt an jeder Luecke einen neuen Chunk. Ohne Sonderregel
# verteilt die Achse die Samples des Chunks VOR der Luecke ueber die ganze Luecke (Rate =
# counts/Abstand) — in der Offline-Pruefung (141 Garmin-Sessions, 09.10.2026) kostete das 2,5 %
# der Pumps und verschob 61 Laeufe.
#
# Woran eine Luecke erkannt wird: die Uhr schickt je Chunk auch sein ENDE (`t1_ms`, Ankunft des
# letzten Pakets). Liegt der naechste Chunk mehr als LUECKE_MS danach, ist dazwischen eine Luecke.
# Erste Fassung (09.10.) riet die Luecke aus der Rate („weit unter den vollen Chunks"). Das scheiterte
# schon am ersten echten Test (#14075, FR55): die FR55 liefert real ~2,5 statt 10 Hz, in Paketen
# alle ~3 s, und mit Sparen ist kaum ein Chunk voll — es gab keine Referenz, und die Bandpruefung
# gegen die getaggte Rate warf die Achse ganz weg. Mit t1 muss nichts geraten werden.
# Die Rate eines Chunks VOR einer Luecke ist die der Chunks ohne Luecke (Median); gibt es keine,
# zaehlt counts/(t1 − t0). Die Bandpruefung gegen die GETAGGTE Rate entfaellt hier: die Uhr meldet,
# was sie anfordert, nicht was sie liefert (FR55: 10 angefordert, 2,5 geliefert), und mit t0+t1 ist
# die Achse gemessen.
#
# NUR fuer Sessions, deren Uhr das ankuendigt (`accel_luecken` in meta.json, s. storage). Auf den
# Bestand angewandt haette eine Lueckenregel die Achse von ~370 der 3284 Sessions verschoben (Wear mit
# schwankender Rate, Pausen alter Garmin-Fassungen, Handys) — ob dort alt oder neu richtiger ist,
# ist NICHT geklaert, also bleibt fuer sie alles beim Alten.
LUECKE_MS = 5000   # naechster Chunk mehr als 5 s nach dem Ende des vorigen -> Luecke


# SENSOR-PAUSEN OHNE ANKUENDIGUNG (06.12.2026, Jans OK): manche Uhren liefern die volle Rate, solange der Sensor laeuft,
# pausieren ihn aber minutenlang (Energiesparen; belegt an einer Wear-OS-Uhr, OnePlus Watch 2: 25-26 Hz je Block,
# dazwischen Pausen von 30 s bis 7 min, im Schnitt ~5 Hz). Die Uhr kuendigt das nicht an (kein `accel_luecken`, kein
# t1), und Wear setzt t0 auf die Messzeit der ERSTEN Probe eines Blocks (android/wear Recorder.addAccel) — die Proben
# eines Blocks liegen also ab t0 dicht hintereinander, die Pause folgt danach. Bisher verteilte die Achse die Proben des
# Blocks VOR einer Pause ueber die ganze Pause (Rate = Werte / Abstand, §9.3 in docs/DATA-PIPELINE.md); lag der Median
# der Blockraten unter der halben getaggten Rate, flog die Achse ganz raus und die Durchschnittsrate verschmierte ALLE
# Proben gleichmaessig ueber die Aufnahme (Pumps an falschen Stellen, Accel fuer die ganze Session unbrauchbar).
#
# Regel: die Rate „wenn der Sensor laeuft" ist das PAUSE_PERZENTIL-Perzentil der Blockraten (wie app/accel_abdeckung.py).
# Sie gilt nur, wenn mindestens PAUSE_MIN_DICHT Bloecke sie bestaetigen (|Rate − Ref| <= PAUSE_KONSENS · Ref) — sonst
# gibt es keine belastbare Referenz und alles bleibt beim Alten. Ein Block gilt als „vor einer Pause", wenn er
# (a) weniger als PAUSE_QUOTE · Ref liefert UND (b) nach seinen Proben (Werte / Ref) noch mehr als PAUSE_MIN_S bis zum
# naechsten Block fehlen. Nur solche Bloecke bekommen die Ref-Rate (Proben ab t0, danach Luecke), alle anderen behalten
# exakt Werte / Abstand. Hat eine Aufnahme keinen solchen Block, ist die Achse BITGLEICH zu vorher.
# Warum (a) UND (b): die Uhr darf die Rate auch wirklich senken (Session A in §9.1: Wear faellt fuer ~380 s von 50 auf
# 25 Hz, Bloecke mit 250 statt 502 Werten je 10 s — Quote 0,498, aber nur 5 s „Loch"); das bleibt gedehnt wie bisher.
# Pausen kuerzer als PAUSE_MIN_S bleiben ebenfalls beim Alten (hoechstens 10 s Versatz innerhalb eines Blocks).
# Was danach mit den Pausen passiert (Laeufe in Pausen nur aus dem GPS, Accel JE LAUF): `abdeckung` + LAUF_ACCEL_MIN.
PAUSE_PERZENTIL = 90
PAUSE_KONSENS = 0.10
PAUSE_MIN_DICHT = 3
PAUSE_QUOTE = 0.5
PAUSE_MIN_S = 10.0
PAUSE_FEST_ANTEIL = 0.25   # so viele Bloecke mit exakt gleicher Groesse -> Bloecke fester Groesse
# Ein Lauf wird nur dann mit der Beschleunigung ausgewertet (Modell-Maske, v3, Pumps, Gleiten), wenn so viel seiner
# Dauer echte Messwerte hat — darunter wie gps_only (Pumps None, nicht 0). Gilt NUR fuer Aufnahmen mit Pausen-Achse
# (`TimeBase.abdeckung`); lueckenlose Aufnahmen rechnen unveraendert (Pumps ab 50 % Abdeckung wie seit 30.09.2026).
LAUF_ACCEL_MIN = 0.8


def _pausen(raten: np.ndarray, counts: np.ndarray, t0: np.ndarray,
            tagged_hz: float | None = None) -> tuple[float, np.ndarray] | None:
    """Bloecke vor einer Sensor-Pause (s. PAUSE_*). Eingang je Block MIT Nachfolger: Rate (Werte / Abstand), Werte,
    Startzeit (inkl. Nachfolger, also eins laenger). -> (Ref-Rate, Maske „vor einer Pause") oder None (keine Pause /
    keine belastbare Referenz)."""
    ok = np.isfinite(raten)
    if ok.sum() < PAUSE_MIN_DICHT + 1:
        return None
    ref = float(np.percentile(raten[ok], PAUSE_PERZENTIL))
    if not (T0_RATE_ABS_HZ[0] <= ref <= T0_RATE_ABS_HZ[1]):
        return None
    # Ref nahe der angeforderten Rate (dasselbe weite Band wie unten fuer die ganze Kette): Bloecke mit Sekunden-Abstand
    # aus einem Nachlade-Schub ergaeben sonst „Raten" von mehreren hundert Hz (gesehen: 331 Hz bei angeforderten 50).
    if tagged_hz and not (T0_RATE_BAND[0] <= ref / float(tagged_hz) <= T0_RATE_BAND[1]):
        return None
    if int((np.abs(raten[ok] - ref) <= PAUSE_KONSENS * ref).sum()) < PAUSE_MIN_DICHT:
        return None
    loch_s = np.diff(t0) / 1000.0 - counts / ref
    pause = ok & (raten < PAUSE_QUOTE * ref) & (loch_s > PAUSE_MIN_S)
    # Bloecke FESTER Groesse (Garmin-App: 1500 Werte, Zusammenfuehren: 500): ein VOLLER Block vor einer Pause sagt nicht,
    # WO in ihm die Pause lag (die Uhr fuellt ihn ueber die Pause hinweg) — er bleibt gedehnt wie bisher. Gemessen an
    # einer Garmin-Aufnahme (1.0.103, ein voller Block ueber 150 s): gedehnt lag die Aktivitaet auf der Fahrt, zusammen-
    # geschoben daneben. Wear schreibt Bloecke nach ZEIT (alle 10 s) — dort endet ein Block an der Pause.
    werte, anzahl = np.unique(counts, return_counts=True)
    if anzahl.max() >= PAUSE_FEST_ANTEIL * counts.size:
        pause &= counts < werte[np.argmax(anzahl)]
    return (ref, pause) if pause.any() else None


def _vereinigung(iv) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def abdeckung_anteil(abdeckung: list | None, a_ms: float, b_ms: float) -> float | None:
    """Anteil von [a_ms, b_ms] (Session-ms) mit echten Messwerten; None ohne Pausen-Achse."""
    if abdeckung is None:
        return None
    if b_ms <= a_ms:
        return 0.0
    s = sum(max(0.0, min(b, b_ms) - max(a, a_ms)) for a, b in abdeckung)
    return s / float(b_ms - a_ms)


def abgedeckt(abdeckung: list | None, t_ms: np.ndarray) -> np.ndarray:
    """Je Zeitpunkt (Session-ms): liegt er in einem Fenster mit Messwerten? Ohne Pausen-Achse ueberall True."""
    t_ms = np.asarray(t_ms, dtype=float)
    if abdeckung is None:
        return np.ones(t_ms.shape, dtype=bool)
    if not abdeckung:
        return np.zeros(t_ms.shape, dtype=bool)
    a = np.array([x[0] for x in abdeckung], dtype=float)
    b = np.array([x[1] for x in abdeckung], dtype=float)
    k = np.searchsorted(a, t_ms, side="right") - 1
    return (k >= 0) & (t_ms <= b[np.clip(k, 0, b.size - 1)])


def _accel_chunk_axis(
    chunk_counts: dict[int, int], t0_by_index: dict[int, int],
    tagged_hz: float | None, gps_end_ms: float, luecken: bool = False,
    t1_by_index: dict[int, int] | None = None, info: dict | None = None,
) -> tuple[np.ndarray | None, float | None, str]:
    """Accel-Zeitachse aus den Chunk-Startzeiten. Gibt (t_ms je Sample, mittlere Rate, Grund)
    zurück; t_ms=None heißt: die Sidecars sind nicht belastbar (Grund erklärt warum).

    `luecken=True`: die Uhr hat absichtlich Luecken gelassen; `t1_by_index` (Chunk-Enden) sagt wo
    (s. LUECKE_MS). Chunks ohne t1 werden wie bisher behandelt.

    Ohne Ankuendigung: Sensor-Pausen (s. PAUSE_*) bleiben als Luecke stehen; `info` (falls uebergeben) bekommt dann
    "pausen" (Anzahl), "ref_hz" und "abdeckung" (Fenster mit Messwerten, Session-ms)."""
    idx = sorted(chunk_counts)
    if not idx:
        return None, None, "keine Accel-Chunks"
    fehlend = [i for i in idx if i not in t0_by_index]
    if fehlend:
        return None, None, f"{len(fehlend)} von {len(idx)} Chunks ohne t0_ms"
    t0 = np.array([float(t0_by_index[i]) for i in idx])
    if len(idx) >= 2 and not np.all(np.diff(t0) > 0):
        # Lauter Nullen (Client sendet t0_ms nicht) oder eine kaputte Reihenfolge.
        return None, None, "t0_ms nicht streng wachsend (Default-Nullen?)"
    counts = np.array([chunk_counts[i] for i in idx], dtype=float)
    # Rate je Chunk aus dem Abstand zum NÄCHSTEN Chunk; der letzte erbt die Rate des vorletzten
    # (er hat keinen Nachfolger, aus dem sich seine Dauer ergäbe).
    raten = np.empty(len(idx))
    for k in range(len(idx) - 1):
        span_s = (t0[k + 1] - t0[k]) / 1000.0
        raten[k] = counts[k] / span_s if span_s > 0 else np.nan
    t1 = t1_by_index or {}
    pause = None
    if luecken and t1:
        luecke = np.zeros(len(idx), dtype=bool)
        eigen = np.full(len(idx), np.nan)          # counts / (t1 - t0), nur wo t1 bekannt
        for k, i in enumerate(idx):
            if i in t1 and t1[i] > t0[k]:
                eigen[k] = counts[k] / max((t1[i] - t0[k]) / 1000.0, 1.0)
                if k < len(idx) - 1 and t0[k + 1] - t1[i] > LUECKE_MS:
                    luecke[k] = True
        ohne = [raten[k] for k in range(len(idx) - 1) if not luecke[k] and np.isfinite(raten[k])]
        if ohne:
            ref = float(np.median(ohne))
        elif np.isfinite(eigen).any():
            ref = float(np.nanmedian(eigen))
        else:
            ref = float(tagged_hz or np.nan)
        raten[:-1] = np.where(luecke[:-1], ref, raten[:-1])
        raten[-1] = ref
    else:
        raten[-1] = raten[-2] if len(idx) >= 2 else (tagged_hz or np.nan)
        pause = _pausen(raten[:-1], counts[:-1], t0, tagged_hz) if len(idx) >= 2 else None
        if pause is not None:
            ref, vor_pause = pause
            raten[:-1] = np.where(vor_pause, ref, raten[:-1])
            if vor_pause[-1]:
                raten[-1] = ref           # der letzte erbt sonst die gedehnte Rate des vorletzten
    if not np.isfinite(raten).all():
        return None, None, "Chunk-Raten nicht berechenbar"
    mittel = float(np.nanmedian(raten))
    if not (T0_RATE_ABS_HZ[0] <= mittel <= T0_RATE_ABS_HZ[1]):
        return None, None, f"Chunk-Rate {mittel:.2f} Hz unplausibel"
    if tagged_hz and not (luecken and t1):
        q = mittel / tagged_hz
        if not (T0_RATE_BAND[0] <= q <= T0_RATE_BAND[1]):
            return None, None, f"Chunk-Rate {mittel:.2f} Hz weit außerhalb des Bandes um {tagged_hz} Hz"
    ende = t0[-1] + counts[-1] / max(raten[-1], 1e-6) * 1000.0
    if gps_end_ms > 0 and ende > gps_end_ms + T0_OVERRUN_TOLERANCE_MS:
        return None, None, "Chunk-Kette reicht über das GPS-Ende hinaus (fremde Zeitbasis?)"
    teile = [t0[k] + np.arange(int(counts[k])) / raten[k] * 1000.0 for k in range(len(idx))]
    grund = "t0_ms je Chunk, mit Luecken" if (luecken and t1) else "t0_ms je Chunk"
    if pause is not None:
        n_p = int(pause[1].sum())
        grund = f"t0_ms je Chunk, {n_p} Sensor-Pausen als Luecke (Rate wenn er laeuft {pause[0]:.2f} Hz)"
        if info is not None:
            info.update(pausen=n_p, ref_hz=float(pause[0]), abdeckung=_vereinigung(
                (float(t0[k]), float(t0[k] + counts[k] / raten[k] * 1000.0)) for k in range(len(idx))))
    return (np.concatenate(teile) if teile else np.empty(0), mittel, grund)


def build_timebase(
    gps: list,
    accel: np.ndarray,
    accel_scale: int,
    tagged_accel_hz: float | None,
    *,
    chunk_counts: dict[int, int] | None = None,
    t0_by_index: dict[int, int] | None = None,
    trim_start_ms: int | None = None,
    trim_end_ms: int | None = None,
    excluded_ranges: list | None = None,
    accel_luecken: bool = False,
    t1_by_index: dict[int, int] | None = None,
    uuid: str | None = None,
) -> TimeBase:
    """Baut die Session-Zeitachse. `gps` sind die ROHEN Samples (Session-ms, ungetrimmt),
    `accel` das rohe (N,3)-int16-Array. Trim und Ausschluss wirken NUR hier."""
    gps = list(gps or [])
    accel = accel if accel is not None else np.empty((0, 3), dtype=np.int16)
    # Einheit fuer die Analyse (app/analysis/skala.py): ohne Schalter ACCEL_NORM die gemeldete, unveraendert.
    # `uuid` bestimmt die Quelle (Weg/Plattform/Modell) und damit die Einheit; ohne uuid schaetzt die Session selbst.
    from .skala import fuer_analyse
    accel_scale = fuer_analyse(accel, accel_scale, tagged_accel_hz, uuid)
    gps_end_ms = float(gps[-1][0]) if gps else 0.0
    notes: list[str] = []

    # --- Accel-Achse bestimmen (Rangfolge aus dem Entwurf) ---
    t_accel = np.empty(0)
    abdeckung_roh = None
    source = "none"
    hz_eff: float | None = None
    hz_measured: float | None = None
    if accel.shape[0] > 0:
        n = int(accel.shape[0])
        if gps_end_ms > 0:
            hz_measured = n / (gps_end_ms / 1000.0)
        info: dict = {}
        t_exact, hz_chunks, grund = _accel_chunk_axis(
            chunk_counts or {}, t0_by_index or {}, tagged_accel_hz, gps_end_ms, accel_luecken,
            t1_by_index, info=info,
        )
        if t_exact is not None and t_exact.size == n:
            t_accel, source, hz_eff = t_exact, "exact_chunks", hz_chunks
            notes.append(grund)
            abdeckung_roh = info.get("abdeckung")
        else:
            if t_exact is not None:
                grund = f"Chunk-Achse deckt {t_exact.size} von {n} Samples ab"
            notes.append(grund)
            # Gemessene Rate NUR, wenn die Spur die Session wirklich abdeckt. Gleiche Prüfung
            # wie v1 (analysis._accel_spans_session) — bewusst kein zweiter Wahrheitsbegriff
            # neben v1, sonst ist der Vergleich der beiden Detektoren nicht mehr sauber.
            from . import _accel_spans_session   # lokal: __init__ importiert dieses Modul mit

            spans = _accel_spans_session(accel, accel_scale) if accel_scale else True
            if hz_measured and spans:
                source, hz_eff = "measured_rate", hz_measured
                notes.append(f"Rate aus den Daten gemessen ({hz_measured:.3f} Hz)")
            else:
                source = "uncertain"
                hz_eff = float(tagged_accel_hz) if tagged_accel_hz else hz_measured
                notes.append(
                    "Accel-Spur deckt die Session nicht ab -> getaggte Rate als Notbehelf"
                    if not spans else "keine belastbare Rate"
                )
            if hz_eff:
                t_accel = np.arange(n) / float(hz_eff) * 1000.0

    hz_dev = None
    if hz_measured and tagged_accel_hz:
        hz_dev = (hz_measured - float(tagged_accel_hz)) / float(tagged_accel_hz)

    # --- Trim + Ausschluss: an GENAU dieser Stelle, auf die Achse, in Session-Koordinaten ---
    lo = int(trim_start_ms) if trim_start_ms is not None else 0
    hi = int(trim_end_ms) if trim_end_ms is not None else int(gps_end_ms)
    wins = _normalize_ranges(excluded_ranges)

    def _keep(t: np.ndarray) -> np.ndarray:
        k = (t >= lo) & (t <= hi)
        for a, b in wins:
            k &= ~((t >= a) & (t <= b))
        return k

    t_gps = np.array([float(s[0]) for s in gps]) if gps else np.empty(0)
    keep_gps = _keep(t_gps) if t_gps.size else np.zeros(0, dtype=bool)
    gps_out = [gps[i] for i in np.where(keep_gps)[0]]
    t_gps_out = t_gps[keep_gps] if t_gps.size else t_gps

    if t_accel.size:
        keep_a = _keep(t_accel)
        accel_out = accel[keep_a]
        t_accel_out = t_accel[keep_a]
    else:
        accel_out = accel[0:0] if accel.shape[0] else accel
        t_accel_out = np.empty(0)

    abdeckung = None
    if abdeckung_roh is not None:
        abdeckung = [(max(a, float(lo)), min(b, float(hi))) for a, b in abdeckung_roh if b > lo and a < hi]

    return TimeBase(
        gps=gps_out, t_gps_ms=t_gps_out, accel=accel_out, t_accel_ms=t_accel_out,
        accel_scale=int(accel_scale or 1), source=source, accel_hz=hz_eff,
        accel_hz_tagged=float(tagged_accel_hz) if tagged_accel_hz else None,
        accel_hz_measured=hz_measured, accel_hz_deviation=hz_dev,
        window_start_ms=lo, window_end_ms=hi, excluded_ranges=wins, notes=notes, abdeckung=abdeckung,
    )


# Garmin-App 1.0.71-1.0.105 stempelte Accel-Chunks beim Rueckruf (Paket = vergangene Sekunde) und in ganzen Sekunden:
# gegen das eigene GPS lag der Accel im Median 1,44 s zu spaet (sd 0,42; 51 Fahrten gegen Garmins FIT derselben Fahrt,
# 28.11.2026). Ab 1.0.106 stempelt die Uhr richtig (meta.json `zeit_v` = 2). Lesende Regression 29.11.2026 (FIT-Paare,
# Brett-Wahrheit, Laufstart, 300 Bestands-Sessions): mit −1450 ms ueberall leicht besser -> mit Jans OK eingebaut.
# NICHT fuer: FR55 (Part B3869, ~3-s-Pakete, nicht gemessen), Garmin-FIT-Importe (`garmin-*`, echte ms-Zeiten),
# Zusammengefuehrte (`merge-*`, keine App-Version), Aufnahmen mit `zeit_v`. Nur Analyse-Leser nutzen das; Rohdaten,
# Sidecars, Teilen/Zusammenfuehren und Downloads bleiben unveraendert, damit nie doppelt verschoben wird.
# Massgeblich ist `zeit_v` aus der meta.json, nicht app_version (03.12.2026): die Uhr schreibt meta beim AUFNEHMEN, app_version
# ist bei Garmin die zuletzt gemeldete Version zur UPLOAD-Zeit — vor einem Update aufgenommen, danach hochgeladen = neue
# Version ohne zeit_v. Darum: meta vorhanden -> nur zeit_v entscheidet (ab 1.0.71); meta fehlt/unlesbar -> Versionsbereich.
# `zeit_v` ist die Aufnahme-Fassung der Uhr und wird bei kuenftigen Aenderungen am Aufnahmeformat hochgezaehlt (>= 2 = ms-Achse).
GARMIN_ACHSE_VERSATZ_MS = -1450
GARMIN_ACHSE_VON, GARMIN_ACHSE_BIS = (1, 0, 71), (1, 0, 105)   # BIS nur noch fuer Aufnahmen ohne lesbare meta.json


def _version(v) -> tuple | None:
    try:
        return tuple(int(x) for x in str(v).split(".")[:3])
    except (ValueError, TypeError):
        return None


def garmin_achse_versatz_ms(session) -> int:
    """Versatz in ms, um den die Accel-Achse dieser Aufnahme zu verschieben ist (0 = keiner)."""
    gecacht = getattr(session, "_garmin_achse_ms", None)
    if gecacht is not None:
        return gecacht
    wert = 0
    try:
        uuid = session.session_uuid or ""
        ver = _version(getattr(session, "app_version", None))
        if (ver and GARMIN_ACHSE_VON <= ver and session.device_id is not None
                and not uuid.startswith(("garmin-", "merge-"))):
            from sqlalchemy.orm import object_session
            from .. import models, storage
            db = object_session(session)
            dev = db.get(models.DeviceToken, session.device_id) if db is not None else None
            teil = f"{getattr(session, 'device_model', None) or ''} {getattr(dev, 'part_number', None) or ''}"
            if dev is not None and dev.platform == "garmin" and "B3869" not in teil:
                import json as _json
                try:
                    meta = _json.loads((storage.session_dir(uuid) / "meta.json").read_text())
                except (OSError, ValueError):
                    meta = None
                if isinstance(meta, dict):
                    alt = not meta.get("zeit_v")             # Aufnahme-Fassung entscheidet, unabhaengig von der Version
                else:
                    alt = ver <= GARMIN_ACHSE_BIS            # keine meta: wie bisher nach Version
                if alt:
                    wert = GARMIN_ACHSE_VERSATZ_MS
    except Exception:  # noqa: BLE001 - im Zweifel unveraendert
        wert = 0
    try:
        session._garmin_achse_ms = wert
    except Exception:  # noqa: BLE001
        pass
    return wert


def accel_t0(session) -> dict[int, int]:
    """Chunk-Startzeiten fuer die ANALYSE (mit Garmin-Achsenkorrektur, s. oben)."""
    from .. import storage
    t0 = storage.load_accel_t0(session.session_uuid)
    d = garmin_achse_versatz_ms(session) if t0 else 0
    return {k: v + d for k, v in t0.items()} if d else t0


def accel_t1(session) -> dict[int, int]:
    """Chunk-Enden fuer die ANALYSE, gleich verschoben wie `accel_t0`."""
    from .. import storage
    t1 = storage.load_accel_t1(session.session_uuid)
    d = garmin_achse_versatz_ms(session) if t1 else 0
    return {k: v + d for k, v in t1.items()} if d else t1


def build_timebase_for_session(session, *, gps=None, accel=None) -> TimeBase:
    """Bequemer Weg von einer DB-Session zur Achse: lädt Rohdaten + Chunk-Startzeiten und
    nimmt Trim/Ausschluss aus der Session. Liest nur, schreibt nie."""
    from .. import storage
    from . import analyse_ausschluss

    uuid = session.session_uuid
    gps = storage.load_gps(uuid) if gps is None else gps
    accel = storage.load_accel(uuid) if accel is None else accel
    return build_timebase(
        gps, accel, session.accel_scale, session.accel_hz,
        chunk_counts=_accel_chunk_counts(uuid),
        t0_by_index=accel_t0(session),
        trim_start_ms=session.trim_start_ms, trim_end_ms=session.trim_end_ms,
        excluded_ranges=analyse_ausschluss(session),
        accel_luecken=storage.accel_luecken(uuid),
        t1_by_index=accel_t1(session),
        uuid=uuid,
    )


def _accel_chunk_counts(session_uuid: str) -> dict[int, int]:
    """Sample-Anzahl je Accel-Chunk aus der Dateigröße (int16 × 3 Achsen). Ohne die Größen
    lassen sich die Chunk-Startzeiten nicht auf Samples abbilden."""
    from .. import storage

    d = storage.session_dir(session_uuid) / "accel"
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.bin"):
        try:
            out[int(f.stem)] = f.stat().st_size // 2 // 3
        except (ValueError, OSError):
            continue
    return out


def _normalize_ranges(ranges) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for item in ranges or []:
        try:
            a, b = int(item[0]), int(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if b > a:
            out.append((max(a, 0), b))
    return sorted(out)
