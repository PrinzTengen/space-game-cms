# Live content update: Mac launchers, Open Alpha, menu and footer

Branch `feature/download-platforms-texts`. The code changes only affect new
installs and template fallbacks. Most of the live site is CMS content (published
plugin versions, the static alias `footer`), and an editor has to update it.
Texts come from the game team's `INHALTE.md` (as of 01.12.2026).

Work on drafts only: open the page in the CMS (or `content_versions(action="draft")`
via MCP), edit, check, then publish. Never edit a published version in place.
Each language (DE and EN) is its own version and has to be published separately.

MCP recipes for the steps below: `site_overview` -> `content_versions(draft, page, id)`
-> `plugins_read(list, draft_id)` -> `plugins_write(update | add | delete, ...)` ->
`content_preview` -> `content_versions(publish)`. For the footer, use `kind="alias"`
and alias `footer`.

## 0. Before or with the deploy

| What | Where | Value |
|---|---|---|
| Launcher URLs | `.envs/.production/.django` | Remove `SPACE_GAME_WINDOWS_DOWNLOAD_URL` / `SPACE_GAME_LINUX_DOWNLOAD_URL` if they point anywhere else. The defaults are the fixed links (`https://spacegame.monkey.cab/download/launcher/SpaceGameLauncher-{Windows.exe, Linux.tar.gz, Mac-AppleSilicon.zip, Mac-Intel.zip}`). New optional variables: `SPACE_GAME_MAC_ARM_DOWNLOAD_URL`, `SPACE_GAME_MAC_INTEL_DOWNLOAD_URL`. |
| Footer links | same file | Optional. Defaults: `SPACE_GAME_DISCORD_URL`, `SPACE_GAME_YOUTUBE_URL=https://www.youtube.com/@monkeycabstudio`, `SPACE_GAME_TWITCH_URL=https://www.twitch.tv/monkeycab`, `SPACE_GAME_IMPRINT_URL=https://monkey.cab/impressum.html`, `SPACE_GAME_PRIVACY_URL=https://monkey.cab/datenschutz.html`. They feed only the fallback footer and new installs. |

These change on their own after the deploy, with no editor work:

- Badge next to the logo: "Open Alpha" (`design_content.json`).
- Home hero background: if the live hero plugin has **no image selected**, it now
  shows the Scirocco screenshot (`hero-scirocco-1280/2560.webp` with srcset).
- `/launcher/<platform>/` falls back to the fixed links when the platform plugin
  has neither a file nor a URL. `/launcher/mac-arm/` and `/launcher/mac-intel/`
  work once the platform plugins exist (step 1).
- The download page preselects the visitor's OS (macOS -> Apple Silicon).

## 1. Download page `/download/` (DE and EN)

Fastest way: `python manage.py install_download_plugins --username ADMIN --add-missing-platforms`.
It adds both Mac platform plugins (with their download buttons) to each language
as a new published version. It skips a language that has an edited unpublished
draft and says so. It also replaces the former stock hero note and CTA text on
the home page when they are still unchanged (step 2).

To do it by hand: in **Space Game Launcher Downloads**, add a **Space Game Launcher
Platform** child per Mac variant, then add a Link/Button child under it.

| Plugin | Field | DE | EN |
|---|---|---|---|
| Launcher Downloads | Heading | Plattform wählen | Choose your platform |
| Launcher Downloads | File label | Datei | File |
| Launcher Downloads | Download button text | Herunterladen | Download |
| Platform Windows (`win`) | System / architecture | Installer (.exe) | Installer (.exe) |
| | Launcher file / Size / Version / SHA-256 | empty | empty |
| | Launcher download URL | `https://spacegame.monkey.cab/download/launcher/SpaceGameLauncher-Windows.exe` (or empty for the default) | same |
| | File name | SpaceGameLauncher-Windows.exe | same |
| | Installation | Beim ersten Start fragt Windows eventuell nach. Klicke dann auf „Weitere Informationen“ und „Trotzdem ausführen“. Ein signierter Launcher kommt mit einem der nächsten Updates. | Windows may ask for confirmation on first start. Click “More info”, then “Run anyway”. A signed launcher is coming with one of the next updates. |
| Platform Linux (`linux`) | System / architecture | Archiv (.tar.gz) | Archive (.tar.gz) |
| | Launcher file / Size / Version / SHA-256 | empty | empty |
| | URL / File name | `…/SpaceGameLauncher-Linux.tar.gz` / SpaceGameLauncher-Linux.tar.gz | same |
| | Installation | Archiv entpacken und ./SpaceGameLauncher/SpaceGameLauncher starten. | Unpack the archive and run ./SpaceGameLauncher/SpaceGameLauncher. |
| **New** Platform `mac-arm` | Platform name | Mac · Apple Silicon | Mac · Apple Silicon |
| | System / architecture | Macs mit M-Chip (.zip) | Macs with an M-series chip (.zip) |
| | URL / File name | `…/SpaceGameLauncher-Mac-AppleSilicon.zip` (or empty) / SpaceGameLauncher-Mac-AppleSilicon.zip | same |
| | Installation | Der Launcher ist signiert. Beim ersten Start fragt dein Mac einmal nach. | The launcher is signed. Your Mac asks once on first start. |
| | Child Link/Button (primary) | „Herunterladen · Mac · Apple Silicon“ -> `/launcher/mac-arm/?language=de` | "Download · Mac · Apple Silicon" -> `/launcher/mac-arm/?language=en` |
| **New** Platform `mac-intel` | Platform name | Mac · Intel | Mac · Intel |
| | System / architecture | Macs mit Intel-Chip (.zip) | Macs with an Intel chip (.zip) |
| | URL / File name | `…/SpaceGameLauncher-Mac-Intel.zip` (or empty) / SpaceGameLauncher-Mac-Intel.zip | same |
| | Installation | as `mac-arm` | as `mac-arm` |
| | Child Link/Button (primary) | „Herunterladen · Mac · Intel“ -> `/launcher/mac-intel/?language=de` | "Download · Mac · Intel" -> `/launcher/mac-intel/?language=en` |
| Download Header | Eyebrow | Download · Open Alpha | Download · Open Alpha |
| | Subtitle | Ein Launcher für alles: Er installiert das Spiel (etwa 9 GB) und hält es danach von selbst aktuell. Dein Konto legst du direkt im Launcher an. | One launcher for everything: it installs the game (about 9 GB) and keeps it up to date on its own. You create your account right inside the launcher. |
| Download Steps | Accessible label | So startest du | How to get started |
| Step 1 | Title / Description | Plattform wählen / Windows, Linux oder Mac | Pick your platform / Windows, Linux or Mac |
| Step 2 | Title / Description | Launcher starten / Konto direkt im Launcher anlegen | Start the launcher / Create your account right there |
| Step 3 (add) | Title / Description | Spiel installieren / Etwa 9 GB, Updates kommen von selbst | Install the game / About 9 GB, updates arrive on their own |
| Download Info 1 | Heading / Description | Discord? Freiwillig. / Zum Spielen brauchst du keinen Discord. Dort kommen Neuigkeiten aber zuerst an, und dort hören wir zu. | Discord? Optional. / You don't need Discord to play. But that's where news arrives first, and where we listen. |
| | List items | Fehler melden, Ideen loswerden / Updates als Erstes mitbekommen / Mit uns und der Community reden | Report bugs, share ideas / Hear about updates first / Talk to us and the community |
| | Button | Zum Discord -> `https://discord.gg/TeGQrqprRM` | Join the Discord -> same |
| Download Info 2 | Heading / Description | Läuft es bei dir? / Du brauchst eine eigene Grafikkarte, etwa ab Nvidia RTX 2080. Alles Weitere steht bei den Systemanforderungen. | Will it run? / You'll need a dedicated graphics card, around Nvidia RTX 2080 or better. The details are in the system requirements. |
| | Buttons | Systemanforderungen -> `/faq/`; Anleitung und Prüfsummen ↗ -> `https://spacegame.monkey.cab/download/` | System requirements -> `/faq/`; Guide and checksums (German) ↗ -> same |
| Download Info 3 (add, optional) | see INHALTE.md "Staffeln und Resets" | | Its button points to `/roadmap/`, which does not exist yet. |

Check: `/launcher/mac-arm/?language=de` redirects to the Apple Silicon zip, and no
version is shown.

Size and SHA-256 are not typed in. For files on `spacegame.monkey.cab` the Celery
task `sync_launcher_checksums` checks every 5 minutes whether a file was replaced
and measures it again. Until that is done the page shows no checksum; if the
server is unreachable, the last values stay. The plugin fields "File size" and
"SHA-256 checksum" are ignored for these files; they only apply to other servers
(and the checksum to uploads). To run it by hand, for example after a first deploy:

    python manage.py sync_launcher_checksums

## 2. Home `/` (DE and EN)

| Plugin | Field | DE | EN |
|---|---|---|---|
| Hero | Background image | clear it (default = Scirocco screenshot) or select the uploaded `hero-2560.webp` | same |
| | Image description | Die Ringstation Scirocco, winzig vor einem riesigen rot-goldenen Nebel mit einem hellen Stern in der Mitte. | The ring station Scirocco, tiny in front of a vast red and gold nebula with a bright star at its heart. |
| | Eyebrow | Weltraum-MMO · Free-to-Play · Open Alpha | Space MMO · Free to play · Open Alpha |
| | Heading | Hier bestimmen die Spieler. | The players call the shots. |
| | Description | Ein kostenloses Weltraum-MMO für Windows, Linux und Mac. Gebaut wird es als Community-Projekt, und wer mag, baut mit. | A free-to-play space MMO for Windows, Linux and Mac. It's built as a community project, and anyone who wants to can help build it. |
| | Note below buttons | Open Alpha seit 12. November 2026 · Discord ist freiwillig | Open Alpha since 12 November 2026 · Discord is optional |
| CTA | Eyebrow | Open Alpha | Open Alpha |
| | Heading | Bereit für den ersten Start? | Ready for lift-off? |
| | Description | Launcher laden, Konto anlegen, losfliegen. Das Spiel installiert der Launcher selbst, und aktuell hält er es auch. | Get the launcher, create an account, take off. The launcher installs the game for you and keeps it up to date. |

The hero buttons and the four cards are in INHALTE.md ("Startseite"). They are
outside this change.

## 3. System & FAQ `/faq/` (DE and EN)

| Plugin | Field | DE | EN |
|---|---|---|---|
| Support Header | Subtitle | Was dein Rechner können sollte, und Antworten auf die Fragen, die uns am häufigsten erreichen. | What your computer needs, and answers to the questions we get asked most. |
| System Requirements | Minimum column / Recommended column | Was du brauchst / Gut zu wissen | What you need / Good to know |
| | Note | Open Alpha: Die Anforderungen können sich bis zum Release noch ändern. | Open Alpha: requirements may still change before release. |
| Requirement rows | replace all rows with these six; **delete the processor and memory rows** | Betriebssystem: Windows, Linux oder macOS / Mac mit Apple Silicon und mit Intel-Chip · Grafikkarte: Eigene Grafikkarte, etwa ab Nvidia RTX 2080 / Eine integrierte Grafik reicht nicht · Speicherplatz: Etwa 9 GB / Der Launcher installiert das Spiel und hält es aktuell · Internet: Dauerhafte Verbindung / Space Game ist ein Online-Spiel · Steuerung: Maus und Tastatur / Dein Schiff steuerst du wie einen MMO-Charakter · Sprachen: Deutsch, Englisch, Französisch / Im Spiel und im Launcher | Operating system: Windows, Linux or macOS / Mac on Apple Silicon and Intel · Graphics card: Dedicated card, around Nvidia RTX 2080 or better / Integrated graphics won't do · Storage: About 9 GB / The launcher installs the game and keeps it up to date · Internet: Permanent connection / Space Game is an online game · Controls: Mouse and keyboard / You steer your ship like an MMO character · Languages: German, English, French / In the game and the launcher |
| FAQ items 1-5 | Answers (questions unchanged, EN Q1/Q2/Q4 slightly reworded) | copy from INHALTE.md "Space Game FAQ" | same |

## 4. Footer (static alias `footer`, DE and EN, published separately from pages)

| Slot / field | DE | EN |
|---|---|---|
| Tagline | Ein kostenloses Weltraum-MMO aus der Community. Ein Projekt von Monkey Cab Studio, Gemeinnützigkeit angestrebt, noch nicht anerkannt. | A free-to-play space MMO made by its community. A project by Monkey Cab Studio; public-benefit status is our aim and has not been granted yet. |
| Copyright line | © 2026 Monkey Cab Studio · Open Alpha | © 2026 Monkey Cab Studio · Open Alpha |
| Pages slot (order) | Start, Über uns, Logbuch, Download, System & FAQ, Mitwirkende (internal page links) | Home, About, Logbook, Download, System & FAQ, Contributors |
| Community slot | Discord -> `https://discord.gg/TeGQrqprRM`, YouTube -> `https://www.youtube.com/@monkeycabstudio`, Twitch -> `https://www.twitch.tv/monkeycab` | same |
| Legal slot (**mandatory**) | Impressum -> `https://monkey.cab/impressum.html`, Datenschutz -> `https://monkey.cab/datenschutz.html` | Legal notice -> same, Privacy -> same |

Link target: leave it empty (same tab). If "_blank" is chosen, the template adds
`rel="noopener noreferrer"` itself.

## 5. Menu (page titles in the page tree)

| Page | DE title / menu title | EN title / menu title |
|---|---|---|
| `/about/` | Über uns (create the German translation if it is missing) | About |
| `/contributor/` | Mitwirkende | Contributors |
| Team page heading | Team page settings and section "contributors" (admin "Team" or MCP `records_write`): German title **Mitwirkende** | Contributors |
| Contributors plugin (if still used) | Heading: Mitwirkende | Contributors |

Order in the tree: Start, Über uns, Logbuch, Download, System & FAQ, Mitwirkende.
"Presse" and "Roadmap" from INHALTE.md are out of scope: both need their own pages,
and the Roadmap needs a new component.

## 6. Cookie banner

The banner config (admin "Cookie Love", or MCP `records_write(update,
"djangocms_cookie_love.cookieconsentconfig", id, ...)`): set **Privacy policy URL**
`https://monkey.cab/datenschutz.html` and **Imprint URL**
`https://monkey.cab/impressum.html`, unless CMS pages are selected there.

## 7. Logbook posts

Search for "Pre-Alpha" (`content_search`, then `stories_read/stories_write`) and
change only the stage wording in new versions. Posts dated before 12.11.2026
become "Alpha" (historically correct), later ones "Open Alpha". The seed texts in
`story_content.json` and `design_content.json` follow the same rule. Posts that
still say Discord sign-in is required for the download are outdated beyond the
stage wording. Fixing them is editorial work and outside this change.

## Open points

- Press and Roadmap menu items and pages, the crew list on "Mitwirkende" and
  contributor accounts are not part of this change.
- The privacy policy on monkey.cab has to mention the cookies (language, CSRF,
  consent) and Sentry (notes, section 2.8).

## Corrections of 25.12.2026

    python manage.py draft_corrections_2026_12 --username ADMIN

Creates drafts (DE and EN) for `/download/`, `/faq/`, `/roadmap/` and ten logbook
posts. It never publishes and skips everything that already has an open draft.
Run it on the server after a deploy **without** data (`-NoData`), then check and
publish each draft in the CMS.

- The FAQ drafts contain `[LÜCKE: …]` / `[GAP: …]` where a fact is missing. Fill
  in or delete these questions before publishing.
- Season 1/2 texts on `/download/` and `/roadmap/` are unchanged: the current
  state has to come from the game team.
- Launcher platform plugin: several lines in "Installation instructions" are shown
  as numbered steps, a single line as a note.

### Age rating on /download/

The image next to the heading is a "Picture / Image" plugin inside the "Space Game
Download Header" plugin, one per language. To replace it, open the plugin in the
CMS and choose another image. Its alternative text comes from the image in the
media library.

### Title, description and preview image of a page

| | Pages | Logbook posts |
|---|---|---|
| Title | "Page title", else the title | "Meta title", else the title |
| Description | "Meta description", else the text under `seo` in `design_content.json` | "Meta description", else the abstract |
| Image | background image of the hero, else `share-default.jpg` | main image, else `share-default.jpg` |

### Public domain

`deploy.ps1 -Domain` (default `space-game.gg`) sets the domain for sitemap, feed,
link previews, allowed hosts and CSRF origins. It is written after a database
import. Restoring a dump by hand brings the old domain back; then set it again
(admin "Sites", or the `Site.objects.update_or_create` line in `remote-deploy.sh`).
