# Team-Seite und Bot-API

Gemeinsamer Plan für das CMS (`space-game-cms`) und den Discord-Bot
(`space-game-bot`). Die Contributor-Seite wird zu einer Apphook-Seite, deren
gesamter Inhalt aus Datenbank-Models kommt und über eine API steuerbar ist.

## Entscheidungen

| Thema | Entscheidung |
| --- | --- |
| Freigabe | Neue Profile sind erst nach Admin-Freigabe sichtbar. Der Bot pingt Admins im Review-Kanal oder per DM mit **Ja/Nein**-Buttons. |
| Sektionen | Eine Person kann in mehreren Sektionen sein (z. B. Lead in Engineering und Mitglied im Core Team). |
| Seiten | Eine Team-Seite: die Contributor-Seite mit dem Apphook `TeamApphook`. Das Datenmodell hängt an `TeamPage`, damit später mehrere Seiten möglich sind. |
| Bot ↔ CMS | Der Bot hat keine Domain und keinen gesicherten Eingang. Er **fragt das CMS ab** (`GET /events`, alle 15 s), statt Webhooks zu empfangen. Webhooks werden serverseitig gebaut, bleiben aber aus, bis der Bot eine Domain mit HTTPS hat. |
| Bild | Pro Profil wählbar: eigenes Bild hochladen, Discord-Avatar übernehmen oder kein Bild (Platzhalter-Personen-Icon). |

## Seitenaufbau

1. Hero: Eyebrow, Titel, Text, Bild (`TeamPage`, DE/EN).
2. Sektionen in der festgelegten Reihenfolge, z. B. Core Team, Comms,
   Engineering, Contributors. Jede Sektion hat Titel, Intro und Layout.
3. Innerhalb einer Sektion Gruppen je Rolle (z. B. Team Lead, Member), Leads
   zuerst, darin die Karten: Bild/Icon, Name, Tags, Bio, Links.
4. Darunter der CMS-Platzhalter `content` für freie Inhalte.

Seitentitel und Meta-Description kommen aus `TeamPage`, wenn gesetzt, sonst
aus der CMS-Seite.

## Datenmodell (App `space_game.team`)

| Model | Wichtige Felder |
| --- | --- |
| `TeamPage` | `hero_eyebrow_*`, `hero_title_*`, `hero_text_*`, `hero_image`, `hero_image_alt_*`, `seo_title_*`, `meta_description_*`, `empty_text_*`, `default_section`, `auto_approve` |
| `Section` | `team_page`, `key` (Slug), `title_*`, `intro_*`, `order`, `layout` (`grid`/`featured`), `visible`, `discord_role_id`, `color` (Hex aus der Spielpalette, z. B. `#62f568`, oder leer) |
| `SectionRole` | `section`, `key`, `label_*`, `order`, `discord_role_id` |
| `Person` | `discord_id` (unique), `discord_name`, `display_name`, `slug`, `bio_*` (≤ 500 Zeichen, Klartext), `image`, `image_source` (`upload`/`discord`/`none`), `status` (`pending`/`active`/`hidden`/`rejected`), `tags`, `reviewed_by`, `reviewed_at` |
| `PersonLink` | `person`, `platform`, `url`, `order`; eine Zeile pro Plattform |
| `Membership` | `person`, `section`, `role`, `order`; eine Zeile pro Person und Sektion |
| `TeamEvent` | fortlaufende `id`, `type`, `payload`, `created` (Outbox für Feed und Webhooks) |

`*` steht für `_de` und `_en`. Fehlt ein Text in einer Sprache, wird die
andere angezeigt.

Regeln:

- Neue Profile (Bot) landen mit Status `pending` in `default_section` mit
  deren erster Rolle.
- Freigabe setzt `active`. Eine aktive Person ohne Mitgliedschaft wird in der
  Default-Sektion angezeigt.
- Die Default-Sektion ist nicht löschbar. Beim Löschen einer anderen Sektion
  wechseln ihre Mitglieder in die Default-Sektion.
- Alle Änderungen landen im Audit-Log (Source `bot` mit Discord-Name und ID).

## Links

Der Bot schickt pro Link entweder `{"platform": "instagram", "value": "…"}`
oder eine freie Zeile `{"text": "Instagram https://instagram.com/name"}`.
`value` darf eine URL oder ein Handle sein (`@name`).

| Plattform | Key | Erlaubte Hosts | Handle wird zu |
| --- | --- | --- | --- |
| Instagram | `instagram` | instagram.com | `https://www.instagram.com/<name>` |
| GitHub | `github` | github.com | `https://github.com/<name>` |
| X | `x` | x.com, twitter.com | `https://x.com/<name>` |
| YouTube | `youtube` | youtube.com, youtu.be | `https://www.youtube.com/@<name>` |
| Twitch | `twitch` | twitch.tv | `https://www.twitch.tv/<name>` |
| LinkedIn | `linkedin` | linkedin.com | `https://www.linkedin.com/in/<name>` |
| Bluesky | `bluesky` | bsky.app | `https://bsky.app/profile/<name>` |
| ArtStation | `artstation` | artstation.com | `https://www.artstation.com/<name>` |
| itch.io | `itch` | *.itch.io | `https://<name>.itch.io` |
| TikTok | `tiktok` | tiktok.com | `https://www.tiktok.com/@<name>` |
| Steam | `steam` | steamcommunity.com | (nur URL) |
| Website | `website` | jede öffentliche Domain | (nur URL) |

Prüfung: nur `https` (`http` wird hochgestuft), keine IP-Adressen, kein
`localhost`, keine Zugangsdaten in der URL, Host passend zur Plattform, Profilpfad
vorhanden, höchstens 200 Zeichen, höchstens 8 Links, jede Plattform einmal.
Gespeichert wird die normalisierte URL. Eine Erreichbarkeitsprüfung läuft
später optional als Celery-Task und setzt nur ein Hinweis-Flag.

## Bilder

- Upload als Multipart (`image`), höchstens 5 MB, PNG/JPEG/WebP.
- Der Server prüft das Bild mit Pillow, entfernt Metadaten, schneidet es
  quadratisch zu, speichert es als WebP mit 512 px im Filer-Ordner „Team“.
- Der Server lädt keine Bilder von URLs (SSRF-Schutz). Für den Discord-Avatar
  lädt der Bot die Bytes und schickt sie mit `source=discord`. Ändert jemand
  den Avatar, aktualisiert der Bot das Bild, solange `image_source=discord`.
- `source=none` entfernt das Bild; die Karte zeigt das Personen-Icon.

## API (`/api/v1/team/…`)

OpenAPI-Schema: `/api/schema/` (drf-spectacular).

### Authentifizierung

- `Authorization: Bearer sgk_…`: API-Key pro Client (`BotApiKey`, nur als
  SHA-256-Hash gespeichert). Erzeugen, rotieren, sperren:
  `manage.py create_bot_key discord-bot [--scopes …] [--rotate] [--revoke]`,
  `manage.py create_bot_key --list`, oder im Admin unter Team → Bot API keys
  (der Key wird nur einmal angezeigt).
- Scopes: `team:self`, `team:admin`, `team:events`.
- `X-Discord-User-Id` und `X-Discord-User-Name`: wer im Discord gehandelt hat.
  Pflicht bei `/me…` und bei allen ändernden Admin-Requests; Self-Endpunkte
  wirken nur auf diese Discord-ID. Im Audit-Log steht dann
  „Name (Discord 1234…)“ mit Source `bot` und Client „Bot key: <name>“.
- Welche Discord-User Admin sind, prüft der Bot (`TEAM_ADMIN_ROLE_IDS`). Der
  Server prüft den Scope.
- Rate-Limit pro Key (alle Requests, Standard 600/min) und pro Discord-User
  (nur Änderungen, Standard 20/min); `TEAM_API_RATE_KEY`,
  `TEAM_API_RATE_DISCORD_USER`. Antwort 429 mit `Retry-After`.
- Der abschließende Slash ist optional. `{ref}` ist die Discord-ID oder der
  Slug einer Person (Personen ohne Discord).

### Self-Service (`team:self`)

| Methode | Pfad | Zweck |
| --- | --- | --- |
| GET | `/me` | Eigenes Profil inkl. Status |
| PUT | `/me` | Anlegen oder ändern: `display_name`, `bio_de`, `bio_en`, `links` |
| DELETE | `/me` | Profil löschen |
| PUT | `/me/image` | Multipart `image` + `source` (`upload`/`discord`), PUT mit `multipart/form-data` |
| DELETE | `/me/image` | Kein Bild (Icon) |

Ändert eine aktive Person ihr Profil, bleibt es sichtbar; ein Event
`person.updated` informiert die Admins. `links` ersetzt beim PUT alle Links;
fehlt das Feld, bleiben sie. Ein abgelehntes Profil geht beim nächsten PUT
wieder auf `pending` (`resubmitted: true` im Event).

### Admin (`team:admin`)

| Methode | Pfad | Zweck |
| --- | --- | --- |
| GET | `/people?status=&section=&q=&limit=&offset=` | Liste (`count`, `results`) |
| POST | `/people` | Person anlegen, auch ohne Discord (`status` optional) |
| GET/PATCH/DELETE | `/people/{ref}` | Profil lesen, ändern (auch `tags`, `discord_id`), löschen |
| POST | `/people/{ref}/approve` | Freigeben (optional `memberships`, `note`) |
| POST | `/people/{ref}/reject` | Ablehnen (optional `reason`) |
| POST | `/people/{ref}/hide`, `/restore` | Ausblenden, wieder zeigen |
| PUT | `/people/{ref}/memberships` | Alle ersetzen: `[{"section": "engineering", "role": "lead"}]` |
| POST | `/people/{ref}/memberships` | Eine Sektion hinzufügen oder Rolle ändern: `{"section": "core", "role": "lead"}` |
| DELETE | `/people/{ref}/memberships/{section}` | Aus einer Sektion entfernen |
| PUT/DELETE | `/people/{ref}/image` | Bild für jemanden setzen oder entfernen |
| GET/POST | `/sections` | Sektionen lesen, anlegen (ohne `roles` mit Rolle „member“; `key` sonst aus dem Titel) |
| PATCH/DELETE | `/sections/{key}` | Ändern, löschen |
| POST | `/sections/reorder` | `["core", "engineering", "contributors"]` |
| GET/POST | `/sections/{key}/roles` | Rollen lesen, anlegen |
| PATCH/DELETE | `/sections/{key}/roles/{role}` | Rolle ändern, löschen |
| GET/PATCH | `/page` | Hero, SEO, Leertext, Default-Sektion, Auto-Freigabe |
| PUT/DELETE | `/page/hero-image` | Hero-Bild (Multipart `image`, optional `hero_image_alt_de/_en`) |
| GET | `/page/preview` | Gerenderte Zusammenfassung der Seite |

### Meta und Events

| Methode | Pfad | Zweck |
| --- | --- | --- |
| GET | `/platforms` | Link-Plattformen, Aliasse und Beispiele |
| GET | `/limits` | Feldlängen, Linkanzahl, Bildformate |
| POST | `/links/check` | Links prüfen und normalisieren, ohne zu speichern |
| GET | `/events?after=<id>&limit=100` | Neue Events seit `after` (`team:events`, höchstens 500) |

Antwort von `/events`: `{"events": […], "last_id": 42, "latest_id": 42,
"has_more": false}`. Beim ersten Start übernimmt der Bot `latest_id` und
fragt danach mit `after=<last_id>` weiter.

Event-Typen: `person.created`, `person.updated`, `person.approved`,
`person.rejected`, `person.hidden`, `person.restored`, `person.deleted`,
`membership.changed`, `section.created`, `section.updated`, `section.deleted`,
`section.reordered`, `page.updated`. Jedes Event enthält `id`, `type`,
`created`, `actor` (`{"name", "discord_id"}`) und die betroffenen Objekte:
`person` (vollständig, bei `person.deleted` nur `discord_id`, `slug`,
`display_name`), `section`, `order` oder `page`. Rollen-Änderungen kommen als
`section.updated`. Auch Freigaben und Änderungen im Django-Admin erzeugen
Events.

Webhooks (aus, solange `TEAM_WEBHOOK_URL` leer ist; nur `https`): POST mit dem
Event als JSON und den Headern `X-Team-Event`, `X-Team-Event-Id` und
`X-Team-Signature: t=<unix>,v1=<hex>`, wobei `v1` der HMAC-SHA256 von
`"<t>.<body>"` mit `TEAM_WEBHOOK_SECRET` ist. Zustellung über Celery mit
Wiederholung. Alte Events löscht `manage.py prune_team_events --days 90`.

### Fehler

```json
{"error": {"code": "insecure", "field": "links[1]",
           "message_de": "Nur https-Links sind erlaubt.",
           "message_en": "Only https links are allowed."},
 "errors": [ … alle Fehler … ]}
```

Der Bot zeigt `message_de` direkt an. Status: 400 Eingabe, 401 Key, 403 Scope,
404 nicht gefunden, 409 Konflikt (`key_taken`, `discord_id_taken`,
`default_section`, `invalid_status`), 412 `precondition_failed`, 429
`rate_limited`. Codes der Links: siehe Tabelle oben (`wrong_host`,
`insecure`, `missing_profile`, …); weitere: `required`, `too_long`,
`invalid_value`, `invalid_type`, `unknown_fields`, `profile_not_found`,
`section_not_found`, `role_not_found`, `image_*`, `discord_user_missing`.

`PUT /me` ist idempotent über die Discord-ID. Personen und die Seite liefern
einen `ETag`; `PATCH` mit `If-Match` schlägt mit 412 fehl, wenn sich das Objekt
inzwischen geändert hat.

## Bot (space-game-bot)

- `cms.py`: aiohttp-Client mit Key, Discord-Headern, Fehler-Mapping, Retry.
- Env: `TEAM_ENABLED`, `CMS_API_URL`, `CMS_API_KEY`, `TEAM_ADMIN_ROLE_IDS`,
  `TEAM_REVIEW_CHANNEL_ID`, `TEAM_REVIEW_DM` (Admins per DM statt Kanal),
  `TEAM_POLL_SECONDS` (15).
- Self-Service: `/profil anlegen` (Modal: Name, Bio DE, Bio EN, Links als
  Zeilen „Plattform URL“), `/profil bild` (Attachment, Discord-Avatar oder kein
  Bild), `/profil anzeigen`, `/profil bearbeiten`, `/profil löschen`.
- Freigabe: Nach `PUT /me` postet der Bot ein Embed mit Vorschau und
  **Ja/Nein**-Buttons in den Review-Kanal und pingt die Admin-Rolle (oder schickt
  es per DM). Ja → `approve`, Nein → `reject` mit optionalem Grund; die Person
  bekommt eine DM.
- Admin: `/team zuweisen @user sektion rolle`, `/team entfernen`,
  `/team sektion …`, `/team rolle …`, `/team seite titel|meta|hero|bild`,
  `/team vorschau`; Autocomplete aus der API.
- Events: Poller merkt sich die letzte Event-ID im SQLite-Store, setzt optional
  Discord-Rollen (`discord_role_id`) und schreibt in den Bot-Log-Kanal.

## Umsetzung

| # | Repo | Inhalt |
| --- | --- | --- |
| 1 | CMS | App `team`: Models, Link-Prüfung, Admin, Apphook-Seite, Übernahme der bisherigen Karten (`install_team`), Tests |
| 2 | CMS | `BotApiKey`, Scopes, Discord-Header, Audit-Source `bot`, Rate-Limit |
| 3 | CMS | API-Endpunkte, Bildverarbeitung, Fehlerformat, OpenAPI, Tests |
| 4 | CMS | Event-Outbox und Feed; Webhooks mit HMAC-Signatur (standardmäßig aus) |
| 5 | Bot | Client und Self-Service-Befehle |
| 6 | Bot | Freigabe-Flow, Admin-Befehle, Event-Poller, Rollen-Sync |

## Erweiterung: Zuständigkeiten, Änderungen mit Prüfung, „Ich prüfe das“

- **Zuständigkeiten** (`Responsibility`): feste Liste, Admins pflegen sie
  (`GET /responsibilities` mit jedem Key, `POST`, `PATCH/DELETE
  /responsibilities/{key}` mit `team:admin`). Personen wählen 1 bis 3
  (`"responsibilities": ["game", "design"]`); beim Anlegen Pflicht. Sie
  erscheinen als Tags auf der Karte. Start-Liste aus den alten Karten:
  Moderation, Webentwicklung, Spielentwicklung, Game Design, Community,
  Barrierefreiheit.
- **Änderungen an freigegebenen Profilen** (`active`/`hidden`) gehen nicht
  sofort online. `PUT /me`, `PUT /me/image` und `DELETE /me/image` legen sie in
  `pending_changes` ab; die Antwort zeigt sie als `{"feld": {"old", "new"}}`.
  `approve` übernimmt sie (ein neues Bild ersetzt dann das alte), `reject`
  verwirft sie, die Live-Version bleibt. Neue, noch nicht freigegebene Profile
  ändern sich weiterhin direkt.
- `review` in jeder Person: `kind` (`profile`, `changes` oder `null`),
  `reviewing_by`, `reviewing_at`, `submitted_at`.
- `POST /people/{ref}/claim`: ein Admin übernimmt die offene Prüfung (409
  `nothing_to_review`, wenn nichts offen ist). Event `person.review_started`
  mit `kind`.
- `GET /people?review=open`: alle offenen Prüfungen (für den Abgleich nach
  einem Neustart des Bots).
- `person.approved`/`person.rejected` tragen `kind`, damit der Bot „Profil
  online“ und „Änderungen online“ unterscheiden kann. `person.created`/
  `person.updated` tragen `review`.
- Admin-Änderungen (`PATCH /people/{ref}`, `PUT /people/{ref}/image`) wirken
  direkt.

## Bot: Profile (umgesetzt)

`/create-profile`, `/edit-profile`, `/my-profile` nur im Kanal
`PROFILE_CHANNEL_ID`. Prüfung in `PROFILE_REVIEW_CHANNEL_ID` mit Freigeben,
Ablehnen (Grund optional) und „Ich prüfe das“; Ping an `TEAM_ADMIN_ROLE_IDS`.
Direktnachricht bei eingereicht, in Prüfung, online, abgelehnt. Env:
`TEAM_ENABLED`, `CMS_API_URL`, `CMS_API_KEY`, `PROFILE_CHANNEL_ID`,
`PROFILE_REVIEW_CHANNEL_ID`, `TEAM_ADMIN_ROLE_IDS`, `TEAM_POLL_SECONDS`.

## Sicherheit (Stand nach dem Review)

- **Nur HTTPS oder intern:** In Produktion nimmt die API den Key nur über HTTPS
  an (`TEAM_API_REQUIRE_HTTPS`, Standard `true`). Einzige Ausnahme: Der Bot läuft
  im selben Docker-Netz und ruft `http://django:5000` direkt auf. Das erkennt die
  API am Host (`TEAM_API_INTERNAL_HOSTS`, Standard `django`, muss auch in
  `DJANGO_ALLOWED_HOSTS` stehen) und daran, dass die Anfrage keinen Proxy passiert
  hat (kein `X-Forwarded-For`). Im IP-Betrieb sperrt nginx `/api/v1/team/` nach
  außen komplett (404). Der Bot hängt nur im Netz `space_game_botapi`, in dem
  außer ihm nur Django ist (kein Postgres, kein Redis).
- **Keys:** Neue Keys brauchen `--scopes`; am besten getrennte Keys für
  `team:self`, `team:admin` und `team:events`. Ein gesperrter Key bekommt beim
  Reaktivieren immer ein neues Geheimnis.
- **Freigeben/Ablehnen** schickt `If-Match` mit dem ETag der Fassung, die der Admin
  gesehen hat (412, wenn die Person inzwischen geändert hat). Ändert die Person ihr
  Profil, während jemand prüft, wird „In Prüfung“ zurückgesetzt. Ohne offene
  Prüfung antworten beide mit 409 `nothing_to_review`.
- **Discord-Name:** `X-Discord-User-Name` als prozentkodiertes UTF-8 senden.
  Steuer- und Formatzeichen (z. B. Richtungswechsel) werden entfernt; im Audit-Log
  steht die Discord-ID getrennt vom Namen.
- **Grenzen:** Anfragen höchstens 6 MB (auch in nginx), JSON-Verschachtelung wird
  abgefangen, eigenes Profil löschen höchstens 10-mal pro Stunde und Key.
- **Datensparsamkeit:** Events älter als `TEAM_EVENT_RETENTION_DAYS` (90) löscht
  ein täglicher Celery-Task; wird eine Person gelöscht, behalten alte Events nur
  ihre ID, ihren Slug und ihren Namen.
- **Bewusst so gelassen:** Profil-Links haben kein `nofollow`, weil sie echte
  Backlinks für die Mitwirkenden sein sollen und jedes Profil vorher geprüft wird.
  Noch nicht freigegebene Bilder liegen unter einer zufälligen, nicht verlinkten
  URL; der Bot braucht sie für die Vorschau im Review-Kanal.
