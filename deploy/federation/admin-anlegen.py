#!/usr/bin/env python3
"""Erstes (oder weiteres) Admin-Konto auf einem Knoten anlegen — fuer Betreiber, auch auf kopflosen Knoten
(FED_HEADLESS=1 hat keine Registrierung). Laeuft AUF dem Knoten, liest server/.env selbst:

    cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../deploy/federation/admin-anlegen.py <email> [<anzeigename>]

Fragt das Passwort zweimal ab (nicht als Argument, damit es nicht in der Shell-Historie landet; mindestens
12 Zeichen). Gibt es das Konto schon, werden nur Passwort und Admin-Recht gesetzt. Anmelden: https://<instanz>/login
"""
import getpass
import os
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2] / "server"
sys.path.insert(0, str(SERVER))
env = SERVER / ".env"
if env.exists():
    for z in env.read_text().splitlines():
        if "=" in z and not z.lstrip().startswith("#"):
            k, v = z.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main() -> int:
    if len(sys.argv) < 2 or "@" not in sys.argv[1]:
        print(__doc__)
        return 1
    mail = sys.argv[1].strip()
    name = (sys.argv[2] if len(sys.argv) > 2 else mail.split("@")[0])[:40]
    pw = getpass.getpass("Passwort: ")
    if len(pw) < 12:
        print("mindestens 12 Zeichen")
        return 1
    if getpass.getpass("Passwort wiederholen: ") != pw:
        print("stimmt nicht ueberein")
        return 1

    from sqlalchemy import func
    from app import models
    from app.db import SessionLocal, init_db
    from app.security import hash_password

    init_db()
    db = SessionLocal()
    u = db.query(models.User).filter(func.lower(models.User.email) == mail.lower()).first()
    if u is None:
        if db.query(models.User).filter(func.lower(models.User.display_name) == name.lower()).first():
            print(f"Anzeigename „{name}“ ist vergeben — als zweites Argument einen anderen angeben")
            return 1
        u = models.User(email=mail, display_name=name, password_hash=hash_password(pw))
        db.add(u)
        was = "angelegt"
    else:
        u.password_hash = hash_password(pw)
        was = "aktualisiert"
    u.is_admin = True
    db.commit()
    print(f"{mail}: {was}, Admin, id {u.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
