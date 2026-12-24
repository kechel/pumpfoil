"""Sperre im Performance-Board (Jan, 24.12.2026).

Nur ein Admin sperrt, von Hand und je Saison: „niemanden automatisch aus dem performance-board ausschliessen, das mache nur ich".
Gesperrt heisst: keine Tagesplaetze, keine Punkte, nicht in der Rangliste und auch nicht im Tagesfeld der anderen — rueckwirkend
fuer die ganze Saison. Sessions, Rekorde und Bestenlisten bleiben unberuehrt. Aufheben loescht die Zeile, dann zaehlt alles
wieder; wer wann warum gesperrt hat, steht in admin_audit. Einen Austritt durch den Fahrer selbst gibt es bewusst nicht (Jan:
„eigentlich sollte das nicht gehen, die koennen mich ja dann anschreiben").

`uebersicht` sind die Zahlen fuer Admin › Performance: wer hat Sessions, die andere als „sieht nicht nach Pumpfoil aus" gemeldet
haben und die er nicht selbst umgestellt hat — und stellt er sonst selbst um, oder hat er nur seine Standard-Sportart nie geaendert?
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import case, func

from . import models

ERSTE_SAISON = 2027


def saison_von(tag: str) -> int:
    """Saison eines ISO-Tages; die Tage vor der ersten Saison (Probelauf) gehoeren zur ersten."""
    return max(ERSTE_SAISON, int(tag[:4]))


def laufende_saison() -> int:
    return max(ERSTE_SAISON, datetime.now(timezone.utc).year)


def alle(db) -> frozenset:
    """{(user_id, saison)}. Bei jedem Aufruf frisch gelesen (eine Handvoll Zeilen), damit eine Sperre trotz der 10-min-Caches
    des Boards sofort und in allen Workern wirkt."""
    return frozenset((u, j) for u, j in db.query(models.PerfSperre.user_id, models.PerfSperre.jahr))


def gesperrt(sperren: frozenset, uid, tag: str) -> bool:
    return bool(sperren) and (uid, saison_von(tag)) in sperren


def stand(db, uid: int, jahr: int) -> dict | None:
    """Fuer den Fahrer selbst: {"jahr", "grund", "von"} oder None. `von` = Admin, dem er schreiben kann."""
    z = db.query(models.PerfSperre).filter_by(user_id=uid, jahr=max(ERSTE_SAISON, jahr)).first()
    return None if z is None else {"jahr": z.jahr, "grund": z.grund, "von": z.admin_id}


def setzen(db, uid: int, jahr: int, grund: str | None, admin_id: int) -> models.PerfSperre:
    z = db.query(models.PerfSperre).filter_by(user_id=uid, jahr=jahr).first()
    if z is None:
        z = models.PerfSperre(user_id=uid, jahr=jahr)
        db.add(z)
    z.grund, z.admin_id = grund, admin_id
    return z


def aufheben(db, uid: int, jahr: int) -> bool:
    return bool(db.query(models.PerfSperre).filter_by(user_id=uid, jahr=jahr).delete())


# ---------------------------------------------------------------------------------------- Admin-Uebersicht ----
def _meldung_stand(s: models.Session) -> str:
    """offen | admin (ein Admin hat umgestellt) | selbst | geloescht | pumpfoil (doch Pumpfoil)"""
    if s.deleted:
        return "geloescht"
    if s.needs_classification:
        return "offen"
    if (s.sport_class or "pumpfoil") != "pumpfoil" or (s.data_quality or "ok") != "ok":
        return "selbst" if s.sport_source == "owner" else "admin"
    return "pumpfoil"


# „nicht inzwischen vom fahrer selber umklassifziert" — danach wird sortiert
NICHT_SELBST = ("offen", "admin")


def uebersicht(db, suche_ids: list[int] | None = None) -> list[dict]:
    """Je Fahrer eine Zeile: alle mit mindestens einer gemeldeten Session und alle Gesperrten; mit `suche_ids` genau diese."""
    S, F, U = models.Session, models.SessionFlag, models.User
    jahr = laufende_saison()
    sperren = {z.user_id: z for z in db.query(models.PerfSperre).filter_by(jahr=jahr)}
    q = (db.query(S, func.count(F.id), func.max(F.note)).join(F, F.session_id == S.id).group_by(S.id))
    if suche_ids is not None:
        q = q.filter(S.user_id.in_(suche_ids or [-1]))
    gemeldet: dict[int, list[dict]] = {}
    for s, melder, notiz in q.order_by(S.started_at.desc()).all():
        gemeldet.setdefault(s.user_id, []).append({
            "id": s.id, "tag": s.started_at.date().isoformat() if s.started_at else None, "stand": _meldung_stand(s),
            "sport": s.sport_class or "pumpfoil", "melder": int(melder), "notiz": notiz, "widerspruch": s.appeal_text})
    ids = set(suche_ids) if suche_ids is not None else set(gemeldet) | set(sperren)
    if not ids:
        return []
    sport = func.coalesce(S.sport_class, "pumpfoil")
    ok = func.coalesce(S.data_quality, "ok") == "ok"
    je: dict[int, dict] = {}
    for uid, sp, n, selbst, zaehlt, fraglich in (
            db.query(S.user_id, sport, func.count(S.id), func.sum(case((S.sport_source == "owner", 1), else_=0)),
                     func.sum(case((ok & S.needs_classification.isnot(True) & (sport == "pumpfoil"), 1), else_=0)),
                     func.sum(case((S.needs_classification.is_(True), 1), else_=0)))
            .filter(S.user_id.in_(ids), S.deleted.isnot(True)).group_by(S.user_id, sport).all()):
        z = je.setdefault(uid, {"sessions": 0, "selbst": 0, "selbst_andere": 0, "gewertet": 0, "ungeklaert": 0, "sportarten": {}})
        z["sessions"] += int(n)
        z["selbst"] += int(selbst or 0)
        z["selbst_andere"] += int(selbst or 0) if sp != "pumpfoil" else 0
        z["gewertet"] += int(zaehlt or 0)
        z["ungeklaert"] += int(fraglich or 0)     # wartet auf Zuordnung (Meldung oder Automatik) — zaehlt so lange nicht
        z["sportarten"][sp] = int(n)
    aus = []
    for u in db.query(U).filter(U.id.in_(ids), U.hidden.isnot(True)).all():
        try:
            einst = json.loads(u.settings_json or "{}") or {}
        except (ValueError, TypeError):
            einst = {}
        standard = einst.get("default_sport_class") if isinstance(einst, dict) else None
        m = gemeldet.get(u.id, [])
        zahl = {k: sum(1 for x in m if x["stand"] == k) for k in ("offen", "admin", "selbst", "geloescht", "pumpfoil")}
        sp = sperren.get(u.id)
        aus.append({
            "id": u.id, "name": u.display_name, "avatar_url": u.avatar_url, "blocked": bool(u.blocked),
            "nicht_selbst": sum(zahl[k] for k in NICHT_SELBST), "gemeldet": len(m), "zahl": zahl, "meldungen": m,
            # Standard-Sportart: None = nie eingestellt (dann gilt Pumpfoil)
            "standard": standard,
            **je.get(u.id, {"sessions": 0, "selbst": 0, "selbst_andere": 0, "gewertet": 0, "ungeklaert": 0, "sportarten": {}}),
            "sperre": None if sp is None else {"jahr": sp.jahr, "grund": sp.grund,
                                               "am": sp.created_at.isoformat() if sp.created_at else None}})
    aus.sort(key=lambda z: (-z["nicht_selbst"], -z["zahl"]["offen"], -z["gemeldet"], (z["name"] or "").casefold()))
    return aus
