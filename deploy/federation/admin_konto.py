"""Teil von admin-konto.sh: Konto mit gegebenem Passwort-Hash anlegen bzw. aktualisieren, Admin-Recht setzen."""
import os
import sys

sys.path.insert(0, "/srv/pumpfoil/server")
from app import models  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402

init_db()
db = SessionLocal()
mail = os.environ["MAIL"]
from sqlalchemy import func  # noqa: E402
# R2-F28: exakter Vergleich (ilike machte % und _ in der Mail zu Platzhaltern -> traf ggf. ein anderes Konto)
u = db.query(models.User).filter(func.lower(models.User.email) == mail.strip().lower()).first()
if u is None:
    u = models.User(email=mail, password_hash=os.environ["HASH"], display_name=os.environ.get("NAME") or "Jan")
    db.add(u)
    was = "angelegt"
else:
    u.password_hash = os.environ["HASH"]
    was = "aktualisiert"
u.is_admin = True
db.commit()
print(f"{mail}: {was}, Admin, id {u.id}")
