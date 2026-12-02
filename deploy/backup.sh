#!/usr/bin/env bash
# Backup of the Space Game website and the Discord bot. Runs ON THE SERVER as root.
#
#   sudo /opt/space_game/deploy/backup.sh                  # database, media, bot
#   sudo /opt/space_game/deploy/backup.sh --keep 14        # also delete backups older than 14 days
#   sudo /opt/space_game/deploy/backup.sh --with-secrets   # also the env files, encrypted (asks for a passphrase)
#
# Options:
#   --dest DIR        where backups go (default /var/backups/space-game)
#   --keep DAYS       delete backup folders older than DAYS afterwards
#   --with-secrets    add the env files of website and bot, encrypted with gpg (AES256).
#                     Passphrase from BACKUP_PASSPHRASE or asked for on the terminal.
#   --no-media        skip the uploads
#   --no-bot          skip the bot database
#
# Every run writes one folder <dest>/<YYYY-mm-dd_HHMMSS>/ (mode 700) with
#   postgres.dump     pg_dump -Fc of the website database (checked with pg_restore --list)
#   media.tar.gz      the uploads (images, launcher files)
#   bot.sqlite3       the bot database, copied with SQLite's backup API while the bot runs
#   env.tar.gz.gpg    only with --with-secrets
#   SHA256SUMS
# Restoring: docs/backup.md.

set -o errexit
set -o pipefail
set -o nounset
umask 077

APP_DIR="${APP_DIR:-/opt/space_game}"
BOT_DIR="${BOT_DIR:-/opt/monkey-bot}"
BOT_PROJECT="${BOT_PROJECT:-monkey-bot}"
DEST="/var/backups/space-game"
KEEP=""
WITH_SECRETS=0
WITH_MEDIA=1
WITH_BOT=1

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*" >&2; }
fail() { printf '\n\033[1;31mFEHLER: %s\033[0m\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dest) DEST="${2:?--dest needs a directory}"; shift 2 ;;
    --keep) KEEP="${2:?--keep needs a number of days}"; shift 2 ;;
    --with-secrets) WITH_SECRETS=1; shift ;;
    --no-media) WITH_MEDIA=0; shift ;;
    --no-bot) WITH_BOT=0; shift ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) fail "Unbekannte Option: $1 (siehe --help)" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || fail "Bitte als root ausführen (sudo)."
case "$KEEP" in ""|*[!0-9]*) [ -z "$KEEP" ] || fail "--keep erwartet eine Zahl" ;; esac
case "$DEST" in /*) ;; *) fail "--dest braucht einen absoluten Pfad" ;; esac
DEST="$(realpath -m -- "$DEST")"
case "$DEST" in
  /|/root|/etc|/var|/var/lib|/var/backups|/opt|/usr|/home|/tmp|/srv|/boot|/bin|/sbin|/lib|/dev|/proc|/sys|/run)
    fail "Unsicheres Ziel: '$DEST'" ;;
esac
[ -f "$APP_DIR/docker-compose.production.yml" ] || fail "$APP_DIR ist kein Space-Game-Verzeichnis"

cd "$APP_DIR"
export APP_PORT="${APP_PORT:-8080}"
COMPOSE=(docker compose -p space_game -f docker-compose.production.yml)
[ -f docker-compose.ip.yml ] && COMPOSE+=(-f docker-compose.ip.yml)

STAMP="$(date +%Y-%m-%d_%H%M%S)"
TARGET="$DEST/$STAMP"
# Only a folder the script creates gets mode 700; an existing one stays as it is.
# Each backup folder is 700 anyway (umask 077).
[ -d "$DEST" ] || install -d -m 700 "$DEST"
mkdir "$TARGET"
# A broken run leaves no half backup that looks complete.
finished=0
cleanup() {
  if [ "$finished" -ne 1 ]; then
    rm -rf "$TARGET"
    warn "Abgebrochen, unvollständiges Backup entfernt: $TARGET"
  fi
}
trap cleanup EXIT

# --- Database -----------------------------------------------------------------
step "Datenbank (pg_dump)"
# shellcheck disable=SC2016  # the variables expand inside the container
"${COMPOSE[@]}" exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl' \
  > "$TARGET/postgres.dump"
"${COMPOSE[@]}" exec -T postgres pg_restore --list < "$TARGET/postgres.dump" > /dev/null \
  || fail "pg_restore kann den Dump nicht lesen"

# --- Media --------------------------------------------------------------------
if [ "$WITH_MEDIA" -eq 1 ]; then
  step "Uploads (media)"
  # Exit code 1 only means a file changed while it was read (an upload during
  # the backup); the archive is still usable. 2 and higher are real errors.
  rc=0
  "${COMPOSE[@]}" exec -T django tar -czf - -C /app/space_game/media . > "$TARGET/media.tar.gz" || rc=$?
  [ "$rc" -le 1 ] || fail "tar für media brach mit $rc ab"
  [ "$rc" -eq 0 ] || warn "Während des Backups hat sich ein Upload geändert; das Archiv ist trotzdem lesbar."
  tar -tzf "$TARGET/media.tar.gz" > /dev/null || fail "media.tar.gz ist beschädigt"
fi

# --- Bot ----------------------------------------------------------------------
if [ "$WITH_BOT" -eq 1 ]; then
  step "Bot-Datenbank (SQLite)"
  bot="$(docker ps -q --filter "label=com.docker.compose.project=$BOT_PROJECT" | head -n 1)"
  if [ -z "$bot" ]; then
    warn "Bot-Container ($BOT_PROJECT) läuft nicht, übersprungen."
  else
    # The backup API copies a consistent state even while the bot writes. The
    # container is read-only, so the copy goes through stdout, not a file.
    docker exec -i "$bot" python - > "$TARGET/bot.sqlite3" <<'PY'
import os, sqlite3, sys
path = os.path.join(os.environ.get("DATA_DIR", "/data"), "monkey_bot.sqlite3")
# Read-only: a wrong path fails instead of creating an empty database.
source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
copy = sqlite3.connect(":memory:")
source.backup(copy)
sys.stdout.buffer.write(copy.serialize())
PY
    python3 - "$TARGET/bot.sqlite3" <<'PY' || fail "bot.sqlite3 ist beschädigt"
import sqlite3, sys
result = sqlite3.connect(sys.argv[1]).execute("PRAGMA integrity_check").fetchone()[0]
sys.exit(0 if result == "ok" else 1)
PY
  fi
fi

# --- Secrets (optional, encrypted) --------------------------------------------
if [ "$WITH_SECRETS" -eq 1 ]; then
  step "Env-Dateien (verschlüsselt)"
  command -v gpg > /dev/null || fail "gpg fehlt (apt install gnupg)"
  passphrase="${BACKUP_PASSPHRASE:-}"
  if [ -z "$passphrase" ]; then
    [ -t 0 ] || fail "Ohne Terminal bitte BACKUP_PASSPHRASE setzen"
    IFS= read -rsp "Passphrase für die Env-Dateien: " passphrase; echo
    IFS= read -rsp "Noch einmal: " again; echo
    [ "$passphrase" = "$again" ] || fail "Die Passphrasen stimmen nicht überein"
    [ "${#passphrase}" -ge 12 ] || fail "Bitte mindestens 12 Zeichen"
  fi
  files=(.envs/.production/.django .envs/.production/.postgres)
  extra=()
  [ -f "$BOT_DIR/.env" ] && extra=(-C "$BOT_DIR" .env)
  tar -czf - -C "$APP_DIR" "${files[@]}" "${extra[@]}" \
    | gpg --batch --yes --no-symkey-cache --pinentry-mode loopback --passphrase-fd 3 \
        --symmetric --cipher-algo AES256 -o "$TARGET/env.tar.gz.gpg" 3<<<"$passphrase"
  unset passphrase again
fi

# --- Checksums and clean-up ---------------------------------------------------
(cd "$TARGET" && sha256sum -- * > SHA256SUMS)
chmod 600 "$TARGET"/*
finished=1

if [ -n "$KEEP" ]; then
  step "Lösche Backups älter als $KEEP Tage"
  find "$DEST" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??_*' -mtime +"$KEEP" -print -exec rm -rf {} +
fi

step "Fertig: $TARGET"
du -h "$TARGET"/* | sed 's|'"$TARGET"'/||'
