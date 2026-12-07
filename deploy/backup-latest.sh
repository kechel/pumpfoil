#!/usr/bin/env bash
# Aktualisiert den "latest-backup"-Stand (Pull-Quelle für den externen Backup-Server):
#   - frischer PostgreSQL-Dump (atomar via temp+mv -> neue Inode, friert Snapshots nicht ein)
#   - Roh-Session-Daten + Medien als HARDLINKS (immutable -> ~0 Extra-Platz)
# DATABASE_URL kommt aus dem systemd-EnvironmentFile (.env).
set -euo pipefail
# Nur jan darf die Sicherungen lesen (29.10.2026): auf der VM gibt es weitere Nutzer, und hier liegen
# DB-Dumps, Rohdaten und Fotos. Der Pull von host17 laeuft als jan.
umask 077

# PROJECT robust aus dem Skript-Ort ableiten (Repo liegt unter /home/jan, nicht /opt).
HERE="$(cd "$(dirname "$0")" && pwd)"
PROJECT="$(dirname "$HERE")/server"
BASE="${BACKUP_BASE:-/opt/foil/backups/pumpfoil.org}"
LATEST="$BASE/latest-backup"
mkdir -p "$LATEST"
case "$BASE" in /opt/foil/*) chmod 700 /opt/foil /opt/foil/backups "$BASE" ;; esac

: "${DATABASE_URL:?DATABASE_URL nicht gesetzt}"
LIBPQ="${DATABASE_URL/postgresql+psycopg:/postgresql:}"

# 1) DB-Dump (custom/komprimiert), atomar ersetzen
pg_dump --format=custom --no-owner --file "$LATEST/db.dump.tmp" "$LIBPQ"
mv -f "$LATEST/db.dump.tmp" "$LATEST/db.dump"

# 2) Roh-Daten + Medien als Hardlinks spiegeln (--link-dest = Quelle -> identische
#    Dateien werden gehardlinkt statt kopiert; --delete hält latest = aktueller Stand)
#    `data/cache/` bleibt draußen: dort liegt ausschließlich Nachladbares (derzeit die
#    Kartenkacheln fürs Teilen-Bild, s. server/app/maptiles.py). Es zu sichern kostete
#    dreistellige MB in der täglichen Pull-Kette und rettete nichts.
#    DATA_DIR/MEDIA_DIR aus der .env (07.12.2026: auf einem Federation-Knoten liegen sie unter /srv/pumpfoil/data|media).
DATA="${DATA_DIR:-$PROJECT/data}"; MEDIA="${MEDIA_DIR:-$PROJECT/media}"
rsync -a --delete --exclude='cache/' --link-dest="$DATA/"  "$DATA/"  "$LATEST/data/"
rsync -a --delete --link-dest="$MEDIA/" "$MEDIA/" "$LATEST/media/"

# 3) Geheimnisse verschlüsselt dazulegen (GPG an Jans Key, s. backup-secrets.sh) — Fehler
#    dort dürfen das DB-Backup nicht verhindern.
"$HERE/backup-secrets.sh" || echo "WARNUNG: secrets-backup fehlgeschlagen" >&2

echo "latest-backup ok: db.dump $(du -h "$LATEST/db.dump" | cut -f1), gesamt $(du -sh "$LATEST" | cut -f1)"
