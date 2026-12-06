"""Aenderungs-Warteschlange fuer den Abgleich (Schritt 1 der Sync-Architektur, 12.11.2026).

Postgres-Trigger auf allem, was in die Ausgabe an Partner eingeht, markieren den betroffenen NUTZER in `fed_geaendert`
(user_id 0 = „alles pruefen", z. B. nach einer Partner-Aenderung). Der Takt arbeitet dann nur diese Nutzer ab statt
jedes Mal den Gesamtbestand zu vergleichen. Die Trigger leben nur auf Federation-Knoten (angelegt aus
modelle.schema_nachziehen); der oeffentliche Code braucht keine Haken, und jeder Schreibweg zaehlt (auch Skripte,
Loeschung, Unlike, Admin-Aktionen).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base


class FedGeaendert(Base):
    __tablename__ = "fed_geaendert"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# UPDATE nur auf Spalten, die in die Ausgabe eingehen (users: nicht last_seen_at/online_at u. a.)
_USER_SPALTEN = "display_name, avatar_url, settings_json, hidden, blocked, social_allowed"

FUNKTION = r"""
CREATE OR REPLACE FUNCTION fed_markiere() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE uid integer; uid2 integer; r record;
BEGIN
  IF TG_OP = 'DELETE' THEN r := OLD; ELSE r := NEW; END IF;
  IF TG_TABLE_NAME = 'users' THEN
    uid := r.id;
  ELSIF TG_TABLE_NAME IN ('sessions', 'session_photos', 'session_videos', 'fed_freigabe', 'feedback_beitraege') THEN
    uid := r.user_id;
    IF TG_TABLE_NAME = 'sessions' AND TG_OP = 'UPDATE' AND OLD.user_id IS DISTINCT FROM NEW.user_id THEN
      uid2 := OLD.user_id;            -- Session wechselt den Besitzer (Uebertragung): beide neu pruefen
    END IF;
  ELSIF TG_TABLE_NAME IN ('analysis_results', 'session_likes') THEN
    SELECT s.user_id INTO uid FROM sessions s WHERE s.id = r.session_id;
  ELSIF TG_TABLE_NAME = 'chat_messages' THEN
    IF r.scope ~ '^session:[0-9]+$' THEN            -- Kommentare an einer Session (Zahl in der Kachel)
      SELECT s.user_id INTO uid FROM sessions s WHERE s.id = substr(r.scope, 9)::integer;
    END IF;
  ELSIF TG_TABLE_NAME = 'fed_partner' THEN
    uid := 0;
  END IF;
  IF uid IS NOT NULL THEN
    INSERT INTO fed_geaendert (user_id, at) VALUES (uid, now()) ON CONFLICT (user_id) DO UPDATE SET at = excluded.at;
  END IF;
  IF uid2 IS NOT NULL THEN
    INSERT INTO fed_geaendert (user_id, at) VALUES (uid2, now()) ON CONFLICT (user_id) DO UPDATE SET at = excluded.at;
  END IF;
  RETURN NULL;
END $$;
"""

TRIGGER = {
    "sessions": "AFTER INSERT OR UPDATE OR DELETE",
    "analysis_results": "AFTER INSERT OR UPDATE OR DELETE",
    "users": f"AFTER INSERT OR DELETE OR UPDATE OF {_USER_SPALTEN}",
    "session_likes": "AFTER INSERT OR DELETE",
    "chat_messages": "AFTER INSERT OR UPDATE OR DELETE",
    "session_photos": "AFTER INSERT OR UPDATE OR DELETE",
    "session_videos": "AFTER INSERT OR UPDATE OR DELETE",
    "fed_freigabe": "AFTER INSERT OR UPDATE OR DELETE",
    "feedback_beitraege": "AFTER INSERT OR DELETE",
    "fed_partner": "AFTER INSERT OR DELETE OR UPDATE OF aktiv, stufe_max, eigener_betreiber, vertritt_id",
}


def anlegen(conn) -> None:
    """Funktion + Trigger anlegen, aber NUR was fehlt oder sich geaendert hat: CREATE TRIGGER sperrt die Tabelle, und
    schema_nachziehen laeuft in jedem Abgleich-Prozess (vgl. Lock-Timeouts nach Deploy, 12.11.2026)."""
    import hashlib
    stand = hashlib.sha256((FUNKTION + repr(sorted(TRIGGER.items()))).encode()).hexdigest()[:16]
    alt = conn.execute(text("select obj_description(p.oid, 'pg_proc') from pg_proc p where p.proname = 'fed_markiere'")).scalar()
    vorhanden = {n for (n,) in conn.execute(text("select tgname from pg_trigger where tgname like 'fed_markiere_%'"))}
    neu_fn = alt != stand
    if neu_fn:
        conn.execute(text(FUNKTION))
        conn.execute(text(f"COMMENT ON FUNCTION fed_markiere() IS '{stand}'"))
    for tabelle, wann in TRIGGER.items():
        name = f"fed_markiere_{tabelle}"
        if name in vorhanden and not neu_fn:
            continue
        if conn.execute(text("select to_regclass(:t)"), {"t": tabelle}).scalar() is None:
            continue
        conn.execute(text(f"CREATE OR REPLACE TRIGGER {name} {wann} ON {tabelle} FOR EACH ROW EXECUTE FUNCTION fed_markiere()"))


def nutzer_markieren(db: Session, ids) -> int:
    """Bestimmte Nutzer zur Neuberechnung vormerken (ohne Trigger, z. B. wenn sich nur die GEGENSEITE aendert)."""
    ids = sorted({int(i) for i in ids if i})
    if ids:
        db.execute(text("INSERT INTO fed_geaendert (user_id, at) SELECT unnest(CAST(:ids AS integer[])), now() "
                        "ON CONFLICT (user_id) DO UPDATE SET at = excluded.at"), {"ids": ids})
    return len(ids)


def holen(db: Session, max_n: int = 500, max_sessions: int = 2000) -> list[int]:
    """Markierte Nutzer entnehmen (aelteste zuerst), hoechstens max_n — und nur so viele, dass ihre Sessions zusammen
    max_sessions nicht ueberschreiten (mindestens einer). Lasttest 12.11.2026: 200 Fahrer mit 20 000 neuen Sessions in
    EINEM Takt = 15,6 s / 499 MB; der Rest kommt in den naechsten Takten. 0 = alles pruefen (dann allein)."""
    kandidaten = db.execute(text("""
        SELECT g.user_id, (SELECT count(*) FROM sessions s WHERE s.user_id = g.user_id) AS n
        FROM fed_geaendert g ORDER BY g.at LIMIT :n FOR UPDATE OF g SKIP LOCKED"""), {"n": max_n}).fetchall()
    if not kandidaten:
        return []
    if any(uid == 0 for uid, _ in kandidaten):
        nehmen = [0]
    else:
        nehmen, summe = [], 0
        for uid, n in kandidaten:
            if nehmen and summe + n > max_sessions:
                break
            nehmen.append(uid)
            summe += n
    db.execute(text("DELETE FROM fed_geaendert WHERE user_id = ANY(:ids)"), {"ids": nehmen})
    return nehmen


def anzahl(db: Session) -> int:
    return int(db.execute(text("select count(*) from fed_geaendert")).scalar() or 0)
