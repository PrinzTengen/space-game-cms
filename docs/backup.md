# Backup und Wiederherstellung

`deploy/backup.sh` sichert Webseite und Discord-Bot auf dem Server. Es läuft als
root, wann ihr wollt; ein Cron-Eintrag und eine Kopie nach außen kommen später.

```sh
sudo /opt/space_game/deploy/backup.sh                  # Datenbank, Uploads, Bot
sudo /opt/space_game/deploy/backup.sh --keep 14        # zusätzlich alte Backups (> 14 Tage) löschen
sudo /opt/space_game/deploy/backup.sh --with-secrets   # zusätzlich die Env-Dateien, verschlüsselt
```

Jeder Lauf legt `/var/backups/space-game/<Datum_Uhrzeit>/` an (nur root lesbar):

| Datei | Inhalt |
|---|---|
| `postgres.dump` | Datenbank der Webseite (`pg_dump -Fc`), nach dem Dump mit `pg_restore --list` geprüft |
| `media.tar.gz` | Uploads: Bilder, Launcher-Dateien |
| `bot.sqlite3` | Datenbank des Bots (Tickets, Temp-Voice, Bot-Log, Profil-Reviews), im laufenden Betrieb über die SQLite-Backup-API kopiert und mit `integrity_check` geprüft |
| `env.tar.gz.gpg` | Nur mit `--with-secrets`: `.envs/.production/.django`, `.postgres` und die `.env` des Bots, mit gpg (AES256) verschlüsselt. Passphrase aus `BACKUP_PASSPHRASE` oder per Abfrage |
| `SHA256SUMS` | Prüfsummen, testen mit `sha256sum -c SHA256SUMS` |

Weitere Optionen: `--dest DIR`, `--no-media`, `--no-bot`. Bricht ein Schritt ab,
löscht das Skript den angefangenen Ordner.

Die Passphrase für `--with-secrets` gehört in den Passwortmanager, nicht auf den
Server. Ohne sie lassen sich die Env-Dateien nicht wiederherstellen.

## Wiederherstellen

Vorher immer ein frisches Backup des aktuellen Stands machen. `B` ist der
Backup-Ordner, `C` der Compose-Aufruf:

```sh
B=/var/backups/space-game/2026-12-02_160540
cd /opt/space_game
C="docker compose -p space_game -f docker-compose.production.yml -f docker-compose.ip.yml"
(cd $B && sha256sum -c SHA256SUMS)
```

### Datenbank der Webseite

```sh
$C stop django celeryworker celerybeat nginx
$C exec -T postgres sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
$C exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl --exit-on-error' < $B/postgres.dump
$C run --rm django python manage.py migrate --noinput
$C up -d
```

### Uploads

```sh
$C run --rm --no-deps -T --entrypoint sh django -c \
  'find /app/space_game/media -mindepth 1 -delete && tar -xzf - -C /app/space_game/media' < $B/media.tar.gz
```

### Bot

```sh
cd /opt/monkey-bot
docker compose -p monkey-bot stop
# Remove journal files first: SQLite would roll an old journal back onto the restored file.
docker run --rm -i -u 10001 -v monkey-bot_bot-data:/data --entrypoint sh monkey-bot-monkey-bot \
  -c 'rm -f /data/monkey_bot.sqlite3-journal /data/monkey_bot.sqlite3-wal /data/monkey_bot.sqlite3-shm && cat > /data/monkey_bot.sqlite3' < $B/bot.sqlite3
docker compose -p monkey-bot -f compose.yaml -f compose.cms.yaml up -d
```

### Env-Dateien

```sh
gpg -d $B/env.tar.gz.gpg | tar -tzf -          # erst nur anschauen
install -d -m 700 /root/restored-env
gpg -d $B/env.tar.gz.gpg | tar -xzf - -C /root/restored-env
```

Dann die Dateien gezielt nach `/opt/space_game/.envs/.production/` bzw.
`/opt/monkey-bot/.env` kopieren (Rechte `600`) und die Dienste neu starten.
