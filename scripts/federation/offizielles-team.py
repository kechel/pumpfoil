#!/usr/bin/env python3
"""Offizielles Team eines Knotens anlegen bzw. nachziehen (27.11.2026) — wiederholbar.

Jan, 27.11.2026: „ich hatte kein globales team fuer die federation/globalen funktionen" — „sonst erstelle auf jedem node
ein passendes konto und schreib das mit ins update rein". Globale Events (und damit federationsweite) leben im
offiziellen Team (`TEAM_GLOBAL=<slug>` in server/.env, docs/TEAMS.md „Globale Events"); Leitung und Moderation dieses
Teams sehen beim Anlegen den Haken „Globales Event". Ohne das Team fehlt den Betreibern der Ort dafuer.

Was es tut (nichts wird geloescht oder ueberschrieben):
  * Team mit dem Slug aus TEAM_GLOBAL anlegen, wenn es fehlt (Name „Pumpfoil Global", Auftritt freigegeben; der
    fruehere Vorgabename „Pumpfoil (global)" ergab das Wappen „P(" und wird umbenannt);
  * alle Admins des Knotens als Mitglieder eintragen: der erste (kleinste ID) als Leitung, falls es noch keine gibt,
    die anderen als Moderation. Wer schon Mitglied ist, behaelt seine Rolle.

Aufruf (node-setup.sh macht das bei jedem Lauf):  cd /srv/pumpfoil/server && sudo -u foil bash -c \
    'set -a; . ./.env; set +a; .venv/bin/python ../scripts/federation/offizielles-team.py'
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
from app import models  # noqa: E402
from app import teams as T  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402

slug = (os.environ.get(T.TEAM_GLOBAL_ENV) or "").strip().lower()
if not slug:
    sys.exit(f"{T.TEAM_GLOBAL_ENV} ist in server/.env nicht gesetzt — nichts zu tun")
NAME = "Pumpfoil Global"
init_db()
db = SessionLocal()
t, _ = T.finde(db, slug)
if t is None:
    t = models.Team(name=NAME, slug=slug, anmeldungen_zulassen=False, automatisch_akzeptieren=False)
    db.add(t)
    db.flush()
    T.freigeben(db, t)
    print(f"Team {slug} angelegt (id {t.id})")
else:
    print(f"Team {slug} vorhanden (id {t.id})")
    if t.name == "Pumpfoil (global)":
        t.name = NAME
        T.freigeben(db, t)
        print(f"  umbenannt in {NAME}")
M = models.TeamMitglied
admins = (db.query(models.User).filter(models.User.is_admin.is_(True), ~models.User.email.like("%@gast.pumpfoil.org"))
          .order_by(models.User.id).all())
leitung = db.query(M).filter_by(team_id=t.id, rolle="leiter").first() is not None
jetzt = datetime.now(timezone.utc)
for u in admins:
    if db.query(M).filter_by(team_id=t.id, user_id=u.id).first() is not None:
        continue
    rolle = "moderator" if leitung else "leiter"
    leitung = True
    db.add(M(team_id=t.id, user_id=u.id, rolle=rolle, status="aktiv", seit=jetzt, zustimmung_am=jetzt))
    print(f"  Admin id {u.id}: {rolle}")
db.commit()
print(f"fertig: offizielles Team {slug} (id {t.id}), Admins: {len(admins)}")
