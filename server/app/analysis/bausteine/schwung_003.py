"""Schwuenge / Carves, Fassung 003 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 05.12.2026.

Kopie von schwung_002.py (Kopf unten als Kommentar), zwei Ergaenzungen:

1. HOEHENMETER (Jan, 05.12.2026: „Abgefahrene Hoehenmeter und so eine Sachen sind auch interessant"). Die GPS-Reihe hat
   keine Hoehe; FIT-Dateien (Garmin-Import, FIT-Upload) bringen sie mit (Barometer der Uhr), der Import legt sie seit
   05.12.2026 als hoehe.json ab (storage.save_hoehe). Gezaehlt wird mit Hysterese `HM_SCHWELLE_M` (Barometer-Rauschen
   und Wind zaehlen sonst mit). Je Lauf `sw_hm_ab` (Hoehenmeter bergab in der Abfahrt), `sw_gefaelle_pct` (hm_ab /
   Laufstrecke), `sw_hoehe_oben`/`sw_hoehe_unten`; in metrics["hoehe"]: `ab` (Summe der Abfahrten), `auf` (ganze
   Aufnahme bergauf = Lift, Aufstieg), `max`, `min`, `quelle`. Ohne Hoehe in der Datei (Handy, eigene Uhr-App): nichts.
   Gemessen an Jans Snowboard-Nachmittag (Garmin fenix, 05.12.2026): 1362-2096 m, ~1270 m bergab und bergauf.
2. Die Felder je Lauf stehen jetzt AUCH in jedem Preset von sensitivity_json. Die eigene Ansicht des Besitzers zeigt die
   Laeufe seines Presets (api/sessions.py `_analysis_out`), dort fehlten `sw_*` — die Lauf-Tabelle des Besitzers hatte
   keine Schnee-Spalten.
"""
from __future__ import annotations

# --- Fassung 002 (Kopf) ---
# Schwuenge / Carves, Fassung 002 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 05.12.2026.
#
# Kopie von analysis/schwung.py (Fassung 001, Kopf unten als Kommentar) mit der LAST je Schwung:
#
# Jan, 05.12.2026: „Max g: 0.49 g kann ja nicht sein, weniger als 1g gibt es nur bei spruengen oder?" — richtig fuer die
# Kraft, die man spuert: Fassung 001 gibt nur die WAAGRECHTE Zentripetalbeschleunigung v^2/r an. Die Last im Bein ist
# die Summe aus Schwerkraft und dieser Querbeschleunigung, im Mittel sqrt(1 + g_quer^2) — 0,49 g quer sind 1,11 g Last.
#
# 1. `last_g` / `last_g_max` je Schwung = sqrt(1 + g^2) aus dem GPS (immer vorhanden).
# 2. `acc_mittel` / `acc_max` je Schwung aus der Beschleunigung, wenn die Aufnahme sie hat: Betrag des Beschleunigungs-
#    vektors, auf 1 s gemittelt, geteilt durch den Median der ganzen Aufnahme (der ist die Schwerkraft — damit faellt
#    die Einheit je Geraet heraus, Memory accel-einheit). Gemessen 05.12.2026 an derselben Abfahrt: Uhr am Handgelenk
#    1,1-1,5 g im Mittel, Spitzen 1,5-2,1 g; Handy in der Tasche 1,05-1,3 g, Spitzen bis 1,6 g. Das Handgelenk zaehlt
#    Armbewegungen mit (einzelne Spitze 2,9 g bei 0,17 g quer = Stockeinsatz/Abstuetzen) — deshalb das 1-s-Mittel und
#    die Kennzeichnung als „Last (Beschleunigung)", nicht als Messung im Bein.
# Je Lauf zusaetzlich `sw_last_max`, `sw_last_mittel`, `sw_acc_max`, `sw_acc_mittel`; in metrics["schwuenge"]
# `last_max`, `acc_max`, `acc_mittel`. Alle Felder aus Fassung 001 bleiben unveraendert.


# --- Fassung 001 (Kopf) ---
# Schwuenge / Carves fuer Ski und Snowboard alpin (Gruppe schnee) — 02.12.2026, Jans OK am selben Tag.
#
# Jan, 02.12.2026: „bei den alpin sportarten waeren carves sicher noch ne super ergaenzung, hier gibt es auch noch hoehere
# g-kraefte vermutlich" — „ja gerne die kennzahlen auch implementieren direkt".
#
# WARUM AUS DEM GPS (anders als beim Foil): ein Ski-/Snowboard-Schwung dauert 2-4 s bei 10-40 m Radius und 30-60 km/h —
# das sind 2-4 GPS-Punkte je Schwung und 20-40 m Weg, also mit 1 Hz aufloesbar. Foil-Carves (9 m in 2 s) sind es nicht
# (Memory turn-carve-detection-rnd). Accel bleibt draussen: am Handgelenk stoeren die Stockeinsaetze, und die Zahlen
# brauchen ihn nicht.
#
# ALGORITHMUS je Fahrt (Lauf aus paddellauf.py), je Abschnitt ohne Luecke (`LUECKE_S`):
#   1. Punkte auf mind. `MIN_ABSTAND_S` ausduennen (gleiche Zeitbasis fuer 1-Hz-Uhren und 5-10-Hz-Handys), einzelne
#      GPS-Spruenge entfernen (Punkt liegt mehr als `SPRUNG_M` neben der Mitte seiner Nachbarn), dann auf mind.
#      `MIN_SEHNE_M` Weg ausduennen (kurze Sehnen haben keine verlaessliche Richtung — Lift-Tempo).
#   2. Drehwinkel je Punkt = Richtungsaenderung zwischen der Sehne davor und danach (vorzeichenbehaftet, links +). Auf
#      einem Kreis ist das genau der Mittelpunktswinkel je Schritt — keine Glaettung der Positionen, die den Bogen
#      abflachen wuerde. Unter `MIN_TEMPO_KMH` zaehlt kein Winkel (Stehen, Anstehen, Schieben: Richtung = Rauschen).
#   3. Drehrate (Winkel/Zeit) ueber 3 Punkte gemittelt — das drittelt das Punkt-Rauschen, Boegen bleiben erhalten.
#   4. Drehrichtung mit Hysterese: links ab +`HYST_GRAD_S`, rechts ab -`HYST_GRAD_S`, dazwischen bleibt die alte Richtung.
#      Wechsel der Richtung = neuer Schwung; laenger als `GERADE_S` unter der Schwelle = Schwung zu Ende (Traverse).
#      Der Schwung reicht vom ersten bis zum letzten Punkt ueber der Schwelle, dazu je ein gleichsinniger Randpunkt.
#   5. Ein Schwung zaehlt mit mind. `MIN_WINKEL_GRAD` Drehung UND mind. `RAUSCH_Z` x Winkel-Rauschen (aus dem Punkt-
#      Rauschen der Fahrt, geschaetzt aus Sehne gegen Uhr-Tempo), mind. `MIN_DAUER_S`, hoechstens `MAX_RADIUS_M`,
#      `MIN_G`..`MAX_G` Querbeschleunigung, und ohne Sehne, die nicht zum Uhr-Tempo passt (Sprung ueber mehrere Punkte).
# Je Schwung: Radius = Kreis durch die Sehnen (Sehne = 2 r sin(Winkel/2), nicht die Sehne selbst), Querbeschleunigung
# Mittel = v^2/r (v = Mittel des Uhr-Tempos im Schwung), Spitze = hoechste Querbeschleunigung im 3-s-Mittel (v x Drehrate),
# hoechstens `SPITZE_FAKTOR` x Mittel. g = Querbeschleunigung / 9,81 — NUR die waagrechte Zentripetalkomponente, nicht
# die Gesamtlast im Bein. Das Mittel enthaelt die Wechsel zwischen den Schwuengen und liegt deshalb unter der Spitze.
#
# SYNTHETISCH GEPRUEFT (tests/test_schwung.py, 02.12.2026): Slalom aus Kreisboegen, 40 km/h, r 20 m, 90° (erwartet
# 0,63 g): 10/10 Schwuenge, Spitze 0,62 g, Mittel 0,47 g. Schwuenge unter 2 s (z. B. 50 km/h, r 15 m, 90° = 1,7 s) sind mit
# 1 Hz nicht sicher aufloesbar — dort wird ein Teil gefunden und die g unterschaetzt. Geraden: 0 Schwuenge bis 1 m
# Punkt-Rauschen ab 45 km/h und im Lift-Tempo; bei weissem Rauschen von 1 m und 30 km/h ~1 Scheinschwung je 5 min.
#
# Gespeichert (setzen): je Lauf `sw_*` in segments_json, die Summen in metrics_json["schwuenge"]. Nur fuer Gruppe schnee;
# alle anderen Sportarten bleiben unberuehrt. Kein Detektor-Parameter aendert sich, die Laeufe kommen fertig an.
#
# Die Konstanten sind begruendete ANNAHMEN, noch an keiner echten Ski-Session gemessen (es gibt im Bestand keine).


import json
import math

import numpy as np

VERSION = "schwung-3"

BESCHREIBUNG = {
    "de": "Schwünge/Carves aus dem GPS mit Last je Schwung; Höhenmeter je Abfahrt aus der Datei (Barometer), wo vorhanden.",
    "en": "Turns/carves from GPS with load per turn; vertical metres per run from the file (barometer) where available.",
}
AENDERUNGEN = {
    "de": "Neu: abgefahrene Höhenmeter, Gefälle, höchster/tiefster Punkt; Schwung-Werte auch in der eigenen Ansicht.",
    "en": "New: vertical metres descended, gradient, highest/lowest point; turn values also in the owner's view.",
}
HM_SCHWELLE_M = 3.0      # Hysterese fuer Hoehenmeter (Barometer-Rauschen ~1 m, Windboeen)
ACC_MITTEL_S = 1.0       # Beschleunigungsbetrag auf so viele Sekunden mitteln (Armbewegungen glaetten)
G = 9.81

LUECKE_S = 5.0           # laengere Schritte trennen Abschnitte (Uhr in der Tasche, Tunnel, Auto-Pause)
MIN_ABSTAND_S = 0.9      # Punkte dichter als ~1 s ausduennen: 5-10-Hz-Handys haben 1-m-Sehnen, deren Richtung Rauschen ist
SPRUNG_M = 15.0          # Punkt so weit neben der Mitte seiner Nachbarn = GPS-Sprung. Ein echter Bogen mit 3 g bei 90 km/h
#                          (r = 21 m, 25 m/Schritt) weicht nur ~13 m ab — alles Plausible bleibt drin.
SPRUNG_SEHNE_M = 5.0     # Sehne weicht mehr als max(5 m, 4 x Streuung) von Uhr-Tempo x Zeit ab = Sprung ueber mehrere Punkte (den
#                          sieht der Einzelpunkt-Test nicht). Im Bogen ist die Sehne nur < 3 % kuerzer als der Weg. Ein Versatz
#                          schraeg zur Fahrt aendert die Sehne nur teilweise (25 m Versatz bei 45 km/h: 7 m) — daher nicht hoeher.
MIN_TEMPO_KMH = 10.0     # darunter ist die GPS-Richtung Rauschen (Stehen, Anstehen, Schieben); Schwuenge faehrt man schneller
MIN_SEHNE_M = 6.0        # Punkte so weit ausduennen, dass jede Sehne mind. 6 m lang ist: die Richtung einer Sehne hat ~sigma/Sehne
#                          Rauschen (1 m auf 3 m bei Lift-Tempo = 20° je Schritt). 6 m loesen noch Boegen ab ~5 m Radius auf.
SIGMA_M = 1.0            # Punkt-Rauschen des GPS, wenn es sich nicht schaetzen laesst (kein Uhr-Tempo), sonst aus den Daten
SIGMA_MIN_M = 0.5        # Untergrenze der Schaetzung — gefilterte Positionen streuen kaum, ganz ohne Reserve aber nie
SIGMA_MIN_N = 8          # so viele Sehnen mit Uhr-Tempo braucht die Schaetzung
RAUSCH_Z = 3.0           # ein Schwung muss mind. RAUSCH_Z x das Winkel-Rauschen drehen. Der Winkel eines Schwungs ist die Summe
#                          seiner Drehwinkel = Richtung der letzten minus der ersten Sehne, sein Rauschen also ~2 sigma / Sehne —
#                          unabhaengig von der Punktzahl. Mit sigma = 1 m: bei 40 km/h (11 m/Schritt) 31°, bei 20 km/h (6 m) 57° —
#                          langsame Boegen und verrauschte Geraete muessen deutlicher drehen. 3 statt 2: viele Fenster je Fahrt.
HYST_GRAD_S = 6.0        # Drehrate, ab der eine Richtung gilt. Echte Schwuenge drehen 25-60 °/s (v/r: 11 m/s / 15 m = 42 °/s);
#                          Positionsrauschen von 1-2 m gibt nach dem 3-Punkte-Mittel ~3-7 °/s.
GERADE_S = 2.0           # so lange unter der Schwelle = Traverse, der Schwung ist zu Ende (zwei Rechtsschwuenge mit Traverse
#                          dazwischen sind zwei Schwuenge, nicht einer)
MIN_WINKEL_GRAD = 40.0   # kleinere Richtungsaenderungen sind Korrekturen/Pistenverlauf; ein Carving-Schwung dreht 60-120°.
#                          Synthetisch: 30° liess auf Geraden mit 1 m Rauschen bei 30 km/h 3x so viele Scheinschwuenge durch.
MIN_DAUER_S = 2.0        # ein Schwung braucht mind. 2 GPS-Schritte, sonst ist er nicht aufgeloest. Kurzschwuenge (< 2 s)
#                          sind mit 1 Hz nicht messbar und fehlen bewusst.
MAX_RADIUS_M = 80.0      # weitere Boegen sind Pistenverlauf, kein Schwung (Riesenslalom ~25-35 m, Super-G ~50-70 m)
MIN_G = 0.15             # darunter ist es ein Bogen der Piste, kein Schwung (30 km/h mit r > 47 m). Scheinschwuenge aus Rauschen
#                          auf Geraden im Lift-Tempo (12-20 km/h) liegen bei 0,04-0,13 g, echte Anfaengerboegen (15 km/h, r 8 m) 0,22 g.
MAX_G = 3.0              # mehr waagrechte Querbeschleunigung schafft auch ein Weltcup-Fahrer kaum (RS/GS ~2-2,5 g), aus
#                          GPS mit 3-s-Mittel erst recht nicht — so ein Schwung ist ein GPS-Sprung und zaehlt gar nicht.

SPITZE_FAKTOR = 1.6      # Spitze (3-s-Mittel) / Mittel ueber den Schwung: bei sinusfoermigem Richtungsverlauf ist es pi/2 = 1,57,
#                          beim Kreisbogen 1 — mehr ist Positionsrauschen in einem einzelnen Punkt (synthetisch mit 2 m Rauschen
#                          bis 2,0), die Spitze wird dort gekappt. Das Mittel selbst integriert ueber den ganzen Schwung.

FELDER = ("sw_n", "sw_l", "sw_r", "sw_g_max", "sw_g_mittel", "sw_radius_m", "sw_dauer_s", "sw_pro_min", "sw_last_max",
          "sw_last_mittel", "sw_acc_max", "sw_acc_mittel", "sw_hm_ab", "sw_gefaelle_pct", "sw_hoehe_oben",
          "sw_hoehe_unten")


def zustaendig(sport_class: str | None) -> bool:
    from ...sportarten import GRUPPE
    return GRUPPE.get(sport_class or "") == "schnee"


def _wrap(a: np.ndarray) -> np.ndarray:
    return (a + np.pi) % (2 * np.pi) - np.pi


def _ausduennen(t, x, y, v, min_m: float = 0.0):
    """Punkte mit mind. MIN_ABSTAND_S Zeit- und `min_m` Wegabstand zum letzten behaltenen."""
    keep = [0]
    for k in range(1, t.size):
        if t[k] - t[keep[-1]] >= MIN_ABSTAND_S and math.hypot(x[k] - x[keep[-1]], y[k] - y[keep[-1]]) >= min_m:
            keep.append(k)
    k = np.array(keep)
    return t[k], x[k], y[k], v[k]


def _spruenge_raus(t, x, y, v):
    """Einzelne GPS-Spruenge entfernen: immer den schlimmsten Punkt, bis keiner mehr `SPRUNG_M` neben der Mitte seiner
    Nachbarn liegt (Mitte zeitlich gewichtet, damit ungleiche Abstaende nicht als Sprung zaehlen)."""
    for _ in range(max(1, t.size // 4)):
        if t.size < 3:
            break
        w = (t[1:-1] - t[:-2]) / np.maximum(t[2:] - t[:-2], 1e-9)
        mx = x[:-2] + w * (x[2:] - x[:-2])
        my = y[:-2] + w * (y[2:] - y[:-2])
        d = np.hypot(x[1:-1] - mx, y[1:-1] - my)
        k = int(np.argmax(d))
        if d[k] <= SPRUNG_M:
            break
        m = np.ones(t.size, dtype=bool)
        m[k + 1] = False
        t, x, y, v = t[m], x[m], y[m], v[m]
    return t, x, y, v


def _rauschen(t, c, v) -> float:
    """Punkt-Rauschen der Positionen (m), geschaetzt aus der Laenge der Sehnen gegen das Uhr-Tempo (Doppler, unabhaengig
    von den Positionen): Sehne - Tempo x Zeit streut mit sqrt(2) sigma, auch im Bogen (Sehne ~ Bogen, < 3 %). Robust ueber
    den Median; ohne genug Uhr-Tempo SIGMA_M. Nie unter SIGMA_MIN_M (das Uhr-Tempo ist selbst geglaettet)."""
    vm = (v[:-1] + v[1:]) / 2
    r = c - vm * np.diff(t)
    r = r[np.isfinite(r)]
    if r.size < SIGMA_MIN_N:
        return SIGMA_M
    mad = float(np.median(np.abs(r - np.median(r))))
    return max(SIGMA_MIN_M, 1.4826 * mad / math.sqrt(2))


def _abschnitt(t, x, y, v) -> list[dict]:
    """Schwuenge eines luecken-freien Abschnitts (Arrays je Punkt, t in s, x/y in m, v in m/s)."""
    t, x, y, v = _ausduennen(t, x, y, v)
    t, x, y, v = _spruenge_raus(t, x, y, v)
    t, x, y, v = _ausduennen(t, x, y, v, MIN_SEHNE_M)
    n = t.size
    if n < 4:
        return []
    c = np.hypot(np.diff(x), np.diff(y))                      # Sehnen 0..n-2
    hd = np.arctan2(np.diff(y), np.diff(x))                   # Richtung je Sehne (mathematisch: links = +)
    phi = _wrap(hd[1:] - hd[:-1])                             # Drehwinkel an Punkt 1..n-2 (Index j = Punkt j+1)
    dtv = (t[2:] - t[:-2]) / 2
    sigma = _rauschen(t, c, v)
    # Sehne passt nicht zum Uhr-Tempo (Doppler): GPS-Sprung ueber mehrere Punkte — darin zaehlt kein Schwung
    with np.errstate(invalid="ignore"):
        sprung = np.abs(c - (v[:-1] + v[1:]) / 2 * np.diff(t)) > max(SPRUNG_SEHNE_M, 4 * math.sqrt(2) * sigma)
    # Fehlendes Uhr-Tempo aus den Positionen (Mittel der Sehnen-Tempi davor/danach)
    sp = c / np.maximum(np.diff(t), 1e-9)
    vp = np.concatenate([[sp[0]], (sp[:-1] + sp[1:]) / 2, [sp[-1]]])
    v = np.where(np.isfinite(v) & (v > 0), v, vp)
    vv = v[1:-1]
    ok = vv * 3.6 >= MIN_TEMPO_KMH
    phi = np.where(ok, phi, 0.0)
    om = phi / np.maximum(dtv, 1e-9)                          # rad/s
    m = om.size
    # 3-Punkte-Mittel der Drehrate (an den Raendern ueber die vorhandenen Nachbarn, nie ueber ungueltige Punkte)
    oms = np.zeros(m)
    for j in range(m):
        if not ok[j]:
            continue
        sel = [k for k in (j - 1, j, j + 1) if 0 <= k < m and ok[k]]
        oms[j] = float(np.mean(om[sel]))
    hyst = math.radians(HYST_GRAD_S)
    # Drehrichtung mit Hysterese, Reset bei ungueltigem Punkt oder nach GERADE_S unter der Schwelle
    lab = np.zeros(m, dtype=int)
    zust, still = 0, 0.0
    for j in range(m):
        if not ok[j]:
            zust, still = 0, 0.0
        elif oms[j] > hyst:
            zust, still = 1, 0.0
        elif oms[j] < -hyst:
            zust, still = -1, 0.0
        elif zust:
            still += float(dtv[j])
            if still > GERADE_S:
                zust = 0
        lab[j] = zust
    out: list[dict] = []
    belegt = -1          # letzter Drehpunkt, der schon zu einem Schwung gehoert
    j = 0
    while j < m:
        if lab[j] == 0:
            j += 1
            continue
        s = lab[j]
        k = j
        while k + 1 < m and lab[k + 1] == s:
            k += 1
        # Schwung = erster bis letzter Punkt UEBER der Schwelle in diesem Stueck (die auslaufende Gerade gehoert nicht dazu)
        stark = [i for i in range(j, k + 1) if s * oms[i] > hyst]
        if stark:
            a, b = stark[0], stark[-1]
            # Randpunkte mit gleichsinnigem Drehwinkel gehoeren noch zum Bogen: das 3-Punkte-Mittel hat sie durch den
            # Nachbarschwung unter die Schwelle gezogen (1-Hz-Abtastung, Wechsel mitten zwischen zwei Punkten).
            if a - 1 > belegt and ok[a - 1] and s * phi[a - 1] > 0:
                a -= 1
            if b + 1 < m and ok[b + 1] and s * phi[b + 1] > 0 and s * oms[b + 1] > -hyst:
                b += 1
            sw = _schwung(s, a, b, t, c, phi, vv, oms, sigma, sprung)
            if sw is not None:
                out.append(sw)
                belegt = b
        j = k + 1
    return out


def _schwung(s, a, b, t, c, phi, vv, oms, sigma: float, sprung) -> dict | None:
    """Kennzahlen eines Schwungs ueber die Drehpunkte a..b (Index in phi) — oder None, wenn er nicht zaehlt."""
    winkel = float(np.sum(phi[a:b + 1])) * s
    if winkel < math.radians(MIN_WINKEL_GRAD):
        return None
    if sprung[a:b + 2].any():
        return None
    mpkt = b - a + 1
    # Bogen von der Mitte der Sehne vor Punkt a bis zur Mitte der Sehne nach Punkt b (Sehnen a .. b+1)
    sehnen = c[a:b + 2]
    bogen = float(np.sum(sehnen)) - 0.5 * float(sehnen[0] + sehnen[-1])
    t0 = (t[a] + t[a + 1]) / 2
    t1 = (t[b + 1] + t[b + 2]) / 2
    dauer = float(t1 - t0)
    if dauer < MIN_DAUER_S - 1e-6:
        return None
    if winkel < RAUSCH_Z * 2 * sigma / max(bogen / mpkt, 1e-9):    # nicht deutlich ueber dem Winkel-Rauschen
        return None
    # Kreis durch die Sehnen: Sehne = 2 r sin(φ/2) je Punkt -> r = mittlere Sehne / (2 sin(mittlerer Winkel/2))
    phi_m = winkel / mpkt
    r = (bogen / mpkt) / (2 * math.sin(min(phi_m, math.pi) / 2)) if phi_m > 0 else math.inf
    if not math.isfinite(r) or r > MAX_RADIUS_M:
        return None
    vm = float(np.mean(vv[a:b + 1]))
    g_mittel = vm * vm / r / G
    g_roh = float(np.max(s * oms[a:b + 1] * vv[a:b + 1])) / G
    if g_roh > MAX_G or g_mittel > MAX_G or g_mittel < MIN_G:
        return None
    # Spitze hoechstens SPITZE_FAKTOR x Mittel des Schwungs: mehr gibt ein echter Bogen nicht her, das ist Rauschen
    g_max = min(max(g_roh, g_mittel), SPITZE_FAKTOR * g_mittel)
    return {"seite": "l" if s > 0 else "r", "t0": float(t0), "t1": float(t1), "winkel_grad": math.degrees(winkel),
            "radius_m": r, "v_mps": vm, "g_mittel": g_mittel, "g_max": g_max, "dauer_s": dauer,
            "last_g": math.sqrt(1.0 + g_mittel * g_mittel), "last_g_max": math.sqrt(1.0 + g_max * g_max)}


def schwuenge(t_s, lat, lon, v_mps) -> list[dict]:
    """Alle Schwuenge einer Punktfolge (Zeit s, Grad, Grad, Uhr-Tempo m/s) — rein, getestet in tests/test_schwung.py."""
    t = np.asarray(t_s, dtype=float)
    if t.size < 4:
        return []
    order = np.argsort(t, kind="stable")
    t = t[order]
    la = np.asarray(lat, dtype=float)[order]
    lo = np.asarray(lon, dtype=float)[order]
    v = np.asarray(v_mps, dtype=float)[order]
    la0 = math.radians(float(np.mean(la)))
    x = np.radians(lo - lo[0]) * 6371000.0 * math.cos(la0)
    y = np.radians(la - la[0]) * 6371000.0
    v = np.where(np.isfinite(v) & (v > 0), v, np.nan)        # fehlendes Uhr-Tempo: NaN (zaehlt nicht beim Rauschen)
    grenzen = np.flatnonzero(np.diff(t) > LUECKE_S) + 1
    out: list[dict] = []
    for idx in np.split(np.arange(t.size), grenzen):
        if idx.size >= 4:
            out.extend(_abschnitt(t[idx], x[idx], y[idx], v[idx]))
    return out


def zusammenfassen(liste: list[dict], dauer_s: float | None = None) -> dict:
    """Kennzahlen einer Fahrt aus ihren Schwuengen (`sw_*`, gerundet). Ohne Schwung: nur Anzahlen 0."""
    n = len(liste)
    out = {"sw_n": n, "sw_l": sum(1 for s in liste if s["seite"] == "l"), "sw_r": sum(1 for s in liste if s["seite"] == "r")}
    if not n:
        return out
    out.update({
        "sw_g_max": round(max(s["g_max"] for s in liste), 2),
        "sw_g_mittel": round(sum(s["g_mittel"] for s in liste) / n, 2),
        "sw_radius_m": round(sum(s["radius_m"] for s in liste) / n, 1),
        "sw_dauer_s": round(sum(s["dauer_s"] for s in liste) / n, 1),
        "sw_last_max": round(max(s["last_g_max"] for s in liste), 2),
        "sw_last_mittel": round(sum(s["last_g"] for s in liste) / n, 2),
    })
    acc = [s for s in liste if s.get("acc_max") is not None]
    if acc:
        out["sw_acc_max"] = round(max(s["acc_max"] for s in acc), 2)
        out["sw_acc_mittel"] = round(sum(s["acc_mittel"] for s in acc) / len(acc), 2)
    if dauer_s and dauer_s > 0:
        out["sw_pro_min"] = round(float(n / (dauer_s / 60.0)), 1)
    return out


def lauf(gps: list, a_ms: float, b_ms: float, last=None) -> list[dict]:
    """Schwuenge im Lauf [a_ms, b_ms] (Session-ms) aus den GPS-Zeilen [t_ms, lat, lon, tempo, …]. `last` = (t_ms, g) aus
    `lastreihe` haengt je Schwung `acc_mittel`/`acc_max` an."""
    pkt = [p for p in gps if a_ms <= float(p[0]) <= b_ms and p[1] is not None and p[2] is not None]
    if len(pkt) < 4:
        return []
    v = [float(p[3]) if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool) else math.nan
         for p in pkt]
    out = schwuenge([float(p[0]) / 1000.0 for p in pkt], [float(p[1]) for p in pkt], [float(p[2]) for p in pkt], v)
    if last is not None:
        lt, lg = last
        for sw in out:
            m = (lt >= sw["t0"] * 1000.0) & (lt <= sw["t1"] * 1000.0)
            if m.any():
                sw["acc_mittel"] = float(np.mean(lg[m]))
                sw["acc_max"] = float(np.max(lg[m]))
    return out


def lastreihe(sess) -> tuple | None:
    """(t_ms Session, Last in g) aus der Beschleunigung, auf `ACC_MITTEL_S` gemittelt und durch den Median geteilt —
    oder None ohne brauchbare Beschleunigung. Liest nur."""
    try:
        from ..timebase import build_timebase_for_session
        tb = build_timebase_for_session(sess)
        a = np.asarray(tb.accel, dtype=float)
        t = np.asarray(tb.t_accel_ms, dtype=float) + float(sess.trim_start_ms or 0)
    except Exception:  # noqa: BLE001
        return None
    if a.ndim != 2 or a.shape[0] < 200 or t.size != a.shape[0]:
        return None
    mag = np.linalg.norm(a, axis=1)
    g0 = float(np.median(mag))
    if not math.isfinite(g0) or g0 <= 0:
        return None
    hz = 1000.0 / float(np.median(np.diff(t))) if t.size > 1 else 0.0
    if not math.isfinite(hz) or hz < 5:
        return None
    w = max(1, int(round(ACC_MITTEL_S * hz)))
    lp = np.convolve(mag, np.ones(w) / w, "same") / g0
    # auf 4 Werte je Sekunde ausduennen — reicht fuer Schwuenge (2-4 s) und die Anzeige
    k = max(1, int(round(hz / 4)))
    return t[::k], lp[::k]


def session(gps: list, segmente: list, trim_start_ms: int = 0, last=None) -> tuple[list[dict | None], dict]:
    """-> (Felder je Lauf (None ohne Zeitangabe), Summen fuer metrics_json["schwuenge"])."""
    je: list[dict | None] = []
    alle: list[dict] = []
    dauer_mit = 0.0
    max_n, max_n_lauf, g_lauf, g_best = 0, None, None, 0.0
    for k, g in enumerate(segmente or []):
        a, b = g.get("t_start_session_ms"), g.get("t_end_session_ms")
        if a is None or b is None:
            if g.get("t_start_ms") is None or g.get("t_end_ms") is None:
                je.append(None)
                continue
            a, b = float(g["t_start_ms"]) + trim_start_ms, float(g["t_end_ms"]) + trim_start_ms
        liste = lauf(gps, float(a), float(b), last)
        d = float(g.get("duration_s") or (float(b) - float(a)) / 1000.0)
        z = zusammenfassen(liste, d)
        je.append(z)
        alle.extend(liste)
        if liste:
            dauer_mit += d
        if z["sw_n"] > max_n:
            max_n, max_n_lauf = z["sw_n"], k
        if liste and z["sw_g_max"] > g_best:
            g_best, g_lauf = z["sw_g_max"], k
    zs = zusammenfassen(alle, dauer_mit)
    summe = {"version": VERSION, "n": zs["sw_n"], "l": zs["sw_l"], "r": zs["sw_r"]}
    if alle:
        summe.update({"g_max": zs["sw_g_max"], "g_max_lauf": g_lauf, "g_mittel": zs["sw_g_mittel"],
                      "radius_m": zs["sw_radius_m"], "dauer_s": zs["sw_dauer_s"], "pro_min": zs.get("sw_pro_min"),
                      "max_lauf_n": max_n, "max_lauf": max_n_lauf, "last_max": zs["sw_last_max"],
                      "last_mittel": zs["sw_last_mittel"]})
        if zs.get("sw_acc_max") is not None:
            summe.update({"acc_max": zs["sw_acc_max"], "acc_mittel": zs["sw_acc_mittel"]})
    return je, summe


def hoehenmeter(h) -> tuple[float, float]:
    """(bergab, bergauf) in m mit Hysterese `HM_SCHWELLE_M`."""
    ab = auf = 0.0
    if h is None or len(h) == 0:
        return ab, auf
    ref = float(h[0])
    for x in h[1:]:
        x = float(x)
        if x <= ref - HM_SCHWELLE_M:
            ab += ref - x
            ref = x
        elif x >= ref + HM_SCHWELLE_M:
            auf += x - ref
            ref = x
    return ab, auf


def _hoehe_lauf(ht, hh, a, b, dist_m) -> dict:
    m = (ht >= a) & (ht <= b)
    if m.sum() < 2:
        return {}
    ab, _ = hoehenmeter(hh[m])
    z = {"sw_hm_ab": int(round(ab)), "sw_hoehe_oben": int(round(float(hh[m].max()))),
         "sw_hoehe_unten": int(round(float(hh[m].min())))}
    if dist_m and dist_m > 50:
        z["sw_gefaelle_pct"] = round(100.0 * ab / float(dist_m), 1)
    return z


def _laeufe(gps, segs, trim, last, hoehe) -> tuple[list, dict]:
    je, summe = session(gps, segs, trim, last)
    ht = hh = None
    if hoehe:
        arr = np.asarray(hoehe, dtype=float)
        ht, hh = arr[:, 0], arr[:, 1]
    ab_summe, mit_hoehe = 0, False
    for g, z in zip(segs, je):
        for k in [k for k in g if k.startswith("sw_")]:
            g.pop(k)
        if z:
            g.update(z)
        if ht is not None:
            a, b = g.get("t_start_session_ms"), g.get("t_end_session_ms")
            if a is None or b is None:
                if g.get("t_start_ms") is None or g.get("t_end_ms") is None:
                    continue
                a, b = float(g["t_start_ms"]) + trim, float(g["t_end_ms"]) + trim
            hz = _hoehe_lauf(ht, hh, float(a), float(b), g.get("distance_m"))
            if hz:
                g.update(hz)
                ab_summe += hz["sw_hm_ab"]
                mit_hoehe = True
    hoehe_summe = None
    if ht is not None and hh.size >= 2:
        ab_ges, auf_ges = hoehenmeter(hh)
        hoehe_summe = {"ab": int(ab_summe) if mit_hoehe else None, "ab_gesamt": int(round(ab_ges)),
                       "auf": int(round(auf_ges)), "max": int(round(float(hh.max()))),
                       "min": int(round(float(hh.min()))), "quelle": "datei"}
    return segs, {"schwuenge": summe, "hoehe": hoehe_summe}


def setzen(sess, result) -> bool:
    """Schwuenge (und Hoehenmeter, wo die Datei Hoehe hat) einer analysierten schnee-Session in segments_json (`sw_*`
    je Lauf), in jedes Preset von sensitivity_json und in metrics_json["schwuenge"]/["hoehe"] schreiben. Andere
    Sportarten: nichts anfassen, False."""
    if result is None or not zustaendig(getattr(sess, "sport_class", None)):
        return False
    from ... import storage
    try:
        segs = json.loads(result.segments_json or "[]")
    except ValueError:
        segs = []
    if not isinstance(segs, list):
        segs = []
    try:
        sens = json.loads(result.sensitivity_json) if result.sensitivity_json else None
    except ValueError:
        sens = None
    trim = int(sess.trim_start_ms or 0)
    gps = storage.load_gps(sess.session_uuid)
    last = lastreihe(sess) if gps else None
    hoehe = storage.load_hoehe(sess.session_uuid) if hasattr(storage, "load_hoehe") else None
    segs, summen = _laeufe(gps, segs, trim, last, hoehe)
    result.segments_json = json.dumps(segs)
    if isinstance(sens, dict):
        for p in sens.values():
            if isinstance(p, dict) and isinstance(p.get("segments"), list):
                _laeufe(gps, p["segments"], trim, last, hoehe)
        result.sensitivity_json = json.dumps(sens)
    try:
        m = json.loads(result.metrics_json or "{}") or {}
    except ValueError:
        m = {}
    m["schwuenge"] = summen["schwuenge"]
    if summen["hoehe"]:
        m["hoehe"] = summen["hoehe"]
    else:
        m.pop("hoehe", None)
    result.metrics_json = json.dumps(m)
    return True
