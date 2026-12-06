"""Partner-Session in der Form der lokalen Session-Detailseite (SessionSummary, web/src/lib/api.ts) — 02.12.2026.

Jan: „auch das layout ist hier total anders als bei lokalen sessions" / „KEINE eigene Seite". /federation/session/<uuid>
rendert dieselbe SessionDetail wie lokal; nur die Datenquelle unterscheidet sich (web/src/lib/sessionQuelle.ts). Dieser
Baustein uebersetzt, was der Partner liefert, in die lokale Form:

  * Stufe 1 (daten_json): Kennzahlen, Foil, Ausruestung, Titel, Ort, Likes/Kommentare.
  * Stufe 2 (details_json): Laeufe -> segments; lauf_tempo (Punkte mit Tempo, Pump-Takt, Puls, Pump-Stellen, Sprint-
    Fenster) -> track_geojson aus den aneinandergehaengten Laeufen + pump_idx + sprints. Zeit je Punkt gibt es dort
    nicht: Laeufe tragen t_start_ms/t_end_ms als Anker, dazwischen linear (wie SessionDetail.indexZuSessionMs).
  * Was der Partner nicht schickt (Rohdaten, Beschleunigung, Lage, Paddelstrecke, Startversuche), fehlt einfach —
    die Seite blendet die Bausteine dann aus, wie bei einer lokalen Session ohne diese Daten.

Datenschutz wie /api/fed/session/<uuid> (der Baustein ruft genau diese Funktion): Heimat nur fuer Admins, verborgener
Ort kommt von der Heimat schon versetzt, Puls nur wenn geliefert.
"""
from __future__ import annotations

from datetime import datetime, timedelta


def _naechster(pkt: list, ziel: list) -> int:
    """Index des naechsten Punkts (lon/lat) — Pump-Stellen und Sprint-Fenster liegen auf der vollen Spur, die Punkte
    sind ausgeduennt."""
    bi, bd = 0, float("inf")
    for j, p in enumerate(pkt):
        d = (p[0] - ziel[0]) ** 2 + (p[1] - ziel[1]) ** 2
        if d < bd:
            bi, bd = j, d
    return bi


KENNZ_LAUF = ("max_1s", "max_3s", "max_5s", "min_1s", "min_3s", "min_5s", "longest_glide_s", "avg_pump_hz")


def bauen(r: dict) -> dict:
    """`r` = Antwort von api.fremde_session (schon mit lokalen Foto-Kopien und Heimat nur fuer Admins)."""
    from ..sportprofil import profil
    from .bestenlisten import _foil_kachel, _setup_kachel
    from .nennung import anzeigen
    if r.get("lokal_id"):
        return {"lokal_id": r["lokal_id"]}
    k = r.get("kennzahlen") or {}
    d = r.get("details") or {}
    fa = r.get("fahrer") or {}
    laeufe = [x for x in (d.get("laeufe") or []) if isinstance(x, dict)]
    tempo = d.get("lauf_tempo") or []
    spuren = d.get("lauf_spuren") or []
    # Punkte je Lauf: mit Tempo (lauf_tempo), sonst nur Form (lauf_spuren); passt die Zahl nicht zu den Laeufen
    # (aeltere Heimat, Lauf ohne gueltige Indizes), lieber keine Karte als Laeufe an der falschen Stelle.
    if len(tempo) == len(laeufe):
        quelle = [(t.get("p") or [], t) for t in tempo]
    elif len(spuren) == len(laeufe):
        quelle = [([[q[0], q[1], None] for q in s], {}) for s in spuren]
    else:
        quelle = [([], {}) for _ in laeufe]

    coords: list = []
    speeds: list = []
    pump_hz: list = []
    hr: list = []
    segs: list = []
    sp_laeufe: list = []
    sp_fenster: list = []
    for l, (pkt, tl) in zip(laeufe, quelle):
        start_ms = int(round(float(l.get("start_s") or 0) * 1000))
        dauer_ms = int(round(float(l.get("dauer_s") or 0) * 1000))
        seg = {"type": "foiling", "duration_s": l.get("dauer_s"), "distance_m": l.get("strecke_m"),
               "max_speed_mps": l.get("max_mps"), "avg_speed_mps": l.get("avg_mps"), "pumps": l.get("pumps"),
               "t_start_ms": start_ms, "t_end_ms": start_ms + dauer_ms,
               "t_start_session_ms": start_ms, "t_end_session_ms": start_ms + dauer_ms,
               **{x: l[x] for x in KENNZ_LAUF if isinstance(l.get(x), (int, float))}}
        pkt = [p for p in pkt if isinstance(p, (list, tuple)) and len(p) >= 2]
        if len(pkt) >= 2:
            i0 = len(coords)
            n = len(pkt)
            coords.extend([[p[0], p[1]] for p in pkt])
            speeds.extend([p[2] if len(p) > 2 else None for p in pkt])
            for name, ziel in (("pump", pump_hz), ("hr", hr)):
                w = tl.get(name) or []
                ziel.extend([w[j] if j < len(w) else None for j in range(n)])
            seg["i_start"], seg["i_end"] = i0, i0 + n - 1
            seg["pump_idx"] = sorted({i0 + _naechster(pkt, q) for q in (tl.get("pumps") or [])
                                      if isinstance(q, (list, tuple)) and len(q) >= 2})

            def ms(j: int) -> int:
                return start_ms + int(round(dauer_ms * j / max(n - 1, 1)))
            w_l, f_l = {}, {}
            for kz, f in (tl.get("sprints") or {}).items():
                fp = (f or {}).get("pkt") or []
                if len(fp) >= 2 and isinstance(f.get("wert"), (int, float)):
                    a, b = sorted((_naechster(pkt, fp[0]), _naechster(pkt, fp[-1])))
                    w_l[kz], f_l[kz] = f["wert"], [ms(a), ms(b)]
            sp_laeufe.append(w_l)
            sp_fenster.append(f_l)
        # Geglaettete Werte, wenn die Heimat sie (noch) nicht schickt: der rohe Hoechstwert fuer max_*; min_* fehlt dann
        if "max_3s" not in seg and isinstance(l.get("max_mps"), (int, float)):
            for x in ("max_1s", "max_3s", "max_5s"):
                seg[x] = l["max_mps"]
        segs.append(seg)

    best: dict = {}
    fenster: dict = {}
    for w_l, f_l in zip(sp_laeufe, sp_fenster):
        for kz, v in w_l.items():
            if v > best.get(kz, 0):
                best[kz], fenster[kz] = v, f_l[kz]

    eigenschaften: dict = {"speeds_mps": speeds}
    if any(x is not None for x in pump_hz):
        eigenschaften["pump_hz"] = pump_hz
    if any(x is not None and x > 0 for x in hr):
        eigenschaften["hr"] = hr
    hr_w = [x for x in hr if isinstance(x, (int, float)) and x > 0]
    fd, ft = k.get("foiling_distance_m"), k.get("foiling_time_s")
    metrics = {"avg_speed_mps": (fd / ft) if fd and ft else None, "avg_pump_hz": d.get("kadenz_hz"),
               "detection": k.get("detection"),
               # aus den ausgeduennten Punkten der Laeufe — die Heimat schickt keine Puls-Kennzahl
               "avg_hr_foil": round(sum(hr_w) / len(hr_w)) if hr_w else None, "max_hr": max(hr_w) if hr_w else None}
    analysis = {"segments": segs, "num_runs": k.get("num_runs"), "foiling_distance_m": fd, "foiling_time_s": ft,
                "max_speed_mps": k.get("max_speed_mps"), "pump_count": k.get("pump_count"),
                "total_distance_m": k.get("total_distance_m"), "metrics": metrics,
                "pumps_quelle": k.get("pumps_quelle"),          # Pumps laut Plattform (fremdpumps.py), 03.12.2026
                "track_geojson": {"type": "Feature", "properties": eigenschaften,
                                  "geometry": {"type": "LineString", "coordinates": coords}} if len(coords) >= 2 else None}
    if best:
        analysis["sprints"] = {"best": best, "fenster": fenster, "laeufe": sp_laeufe, "laeufe_fenster": sp_fenster}

    start = k.get("start")
    ende = None
    if start and d.get("dauer_s"):
        try:
            ende = (datetime.fromisoformat(str(start).replace("Z", "+00:00")) + timedelta(seconds=float(d["dauer_s"]))).isoformat()
        except ValueError:
            ende = None
    fotos = [u for u in (d.get("fotos") or []) if isinstance(u, str)]
    videos = [u for u in (d.get("videos") or []) if isinstance(u, str)]
    foil = _foil_kachel(k.get("foil"))
    setup = _setup_kachel(k.get("ausruestung"))                       # Stufe 1 (seit 02.12.2026)
    sport = k.get("sport") or "pumpfoil"
    out = {"id": 0, "owned": False, "fed_uuid": r.get("session_uuid"), "owner_id": None,
           "owner_name": fa.get("name"), "owner_avatar_url": fa.get("avatar"),
           # Profilbild fuehrt auf die Profilseite des Fahrers auf diesem Knoten (FedFoiler)
           "owner_link": f"/federation/foiler/{fa['fid']}" if fa.get("fid") else None,
           "started_at": start, "ended_at": ende,
           "duration_ms": int(float(d["dauer_s"]) * 1000) if d.get("dauer_s") else None,
           "place_name": k.get("ort") or "", "sport_class": sport, "sport": sport, "sport_profil": profil(sport),
           "caption": k.get("caption"), "foil": foil, "setup": setup,
           # Herkunft + Geraet (Stufe 1 seit 03.12.2026, nennung.py); aeltere Heimat: Geraet nur in den Details
           "device_label": anzeigen(k.get("geraet")) or d.get("geraet"), "device_model": anzeigen(k.get("geraet")) or d.get("geraet"),
           "quelle": anzeigen(k.get("quelle")),
           "placement": "board" if k.get("am_brett") else None, "data_quality": "ok",
           "photos": [{"id": -(i + 1), "url": u, "thumb_url": u} for i, u in enumerate(fotos)],
           "videos": [{"id": -(i + 1), "youtube_url": u} for i, u in enumerate(videos)],
           "like_count": int(k.get("like_count") or 0), "comment_count": int(k.get("comment_count") or 0),
           "comments_off": bool(k.get("kommentare_aus")),   # „Kommentare aus" des Inhabers (Stufe 1, 02.12.2026)
           "analysis": analysis}
    if r.get("heimat"):
        out["heimat"] = r["heimat"]                   # nur Admins (api._heimat_nur_admin)
    if r.get("plattform"):
        out["plattform"] = r["plattform"]             # Plattform-Kennung der Heimat (Icon + Zeile), 03.12.2026
    return out
