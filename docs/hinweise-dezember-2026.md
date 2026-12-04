# Hinweise vom 01.12.2026: Stand und offene Punkte

Abgleich der „Hinweise zur neuen space-game.gg“ mit `main` am 04.12.2026
(Branch `feat/hinweise-dezember`).

Legende: **erledigt** = im Code auf `main` · **CMS** = nur Inhalt, im Backend
pflegen · **offen** = braucht noch Code

## 1. Datenbank-Verbindungen

| Punkt | Stand |
| --- | --- |
| `CONN_MAX_AGE` unter ASGI | **erledigt** (PR #39): in `config/settings/production.py` fest auf `0`, ein Wert aus der Env wird ignoriert. |
| Pooling über psycopg 3 | Nicht nötig, solange die Zahl der Verbindungen unauffällig bleibt. Nach dem nächsten Deploy einmal `SELECT count(*) FROM pg_stat_activity;` prüfen. |

## 2. Änderungen im Code

| # | Punkt | Stand |
| --- | --- | --- |
| 1 | Mac im Download-Baustein | **erledigt** (PR #41): `mac-arm` und `mac-intel` in `LAUNCHER_PLATFORMS`. |
| 2 | Feste Launcher-Links | **CMS**: Der Baustein kann schon mit externen URLs umgehen. Die vier Links im Plattform-Baustein eintragen, Größe, Version und Prüfsumme leer lassen. |
| 3 | „Pre-Alpha“ entfernen | **erledigt** im Code (Badge, Fuß, `topbar`, Hero-Vorgaben). „Pre-Alpha“ steht nur noch in `LEGACY_COPY`, damit alte Texte erkannt und ersetzt werden. **CMS**: die betroffenen Logbuch-Beiträge von Hand anpassen. |
| 4 | Menü: Über uns, Mitwirkende, Contributors | **erledigt** (Texte im Katalog). **offen**: der Menüpunkt Roadmap, siehe 6. |
| 5 | Fuß: Impressum, Datenschutz, Twitch, Gemeinnützigkeit, © Open Alpha | **erledigt** (PR #41, `space_game/theme/footer.py`, Links über `SG_IMPRINT_URL`/`SG_PRIVACY_URL`). |
| 6 | Roadmap-Seite `/roadmap/` | **offen**, siehe Plan A. |
| 7 | Crew-Liste auf „Mitwirkende“ | Zum großen Teil **erledigt** über die Team-App (PR #38): Bereiche (`Section`) mit Discord-Rolle, Rollen und Personen. **offen**: Es gibt noch kein Farbfeld pro Crew, siehe Plan B. |
| 8 | Datenschutz: Cookies und Sentry | **offen** (Antwort an die Kollegen), siehe Plan C. |

## 3. Wünsche von Christopher

| Wunsch | Stand |
| --- | --- |
| Presse als eigene Seite | **bleibt wie bisher**: Die Seite „Presse“ leitet auf das Logbuch mit Vorfilter Presse weiter. Behoben in diesem Branch: Der Filter-Button fehlte, solange kein veröffentlichter Beitrag den Tag trug. Jetzt zeigt der Filter alle Tags. |
| Pressekit / Streamer-Kit | **Teilweise in diesem Branch**: neue FAQ-Frage „Wo finde ich das Streamer-Kit?“, und FAQ-Antworten können jetzt Link-Buttons tragen. **offen**: Das Kit selbst fehlt noch (Max fragt nach), danach ein Logbuch-Beitrag mit Tag Presse und der Download-Link in der FAQ, siehe Plan D. |
| Mitwirkende pflegen ihre Karte selbst | Zum großen Teil **erledigt** über die Team-App: Anmeldung über Discord (Bot-API), Text auf DE und EN, Bild, Links. Änderungen gehen erst nach Prüfung online. Links werden mit `rel="me noopener"` ausgegeben, also ohne `nofollow`, und zählen damit als Backlinks. **offen**: prüfen, ob die rund 21 Crew-Mitglieder die Rolle haben und den Ablauf kennen. |
| Startseite: Screenshot statt Key-Art | **CMS**: `hero-2560.webp` im Hero-Baustein der Startseite hinterlegen. Danach die Vorgaben „Key-Art hier ablegen“ in `design_content.json` anpassen (kleine Code-Änderung). |
| Galerie mit mehr Screenshots | **CMS**: warten auf die Auswahl der Kollegen. |

## 4. Fakten

Die Texte im Katalog (`design_content.json`) entsprechen den Fakten aus Abschnitt 4
(Free-to-Play, drei Plattformen, Open Alpha seit 12.11.2026, Resets mit 14 Tagen
Vorlauf, Discord freiwillig). Zahlen zu Prozessor und Arbeitsspeicher fehlen noch,
das ist so gewollt.

## Plan für die offenen Punkte

### A. Roadmap-Seite (Code, ca. 1 Tag)

1. Neuer Frontend-Baustein `SpaceGameRoadmap` in `space_game/theme/cms_components.py`
   mit Kind-Bausteinen für Crew-Übersicht, Link-Kacheln (3), farbige Blöcke (8),
   Bildband und Infokarten.
2. `roadmap.css` und `roadmap.js` aus `vorlage/zusatz/` übernehmen. Die Klassen
   (`rm-`, gekapselt unter `.sg-roadmap`) bleiben unverändert.
3. Installationsbefehl `install_roadmap`: legt die Seite `/roadmap/` in DE und EN
   an und hängt sie ins Menü (Muster: `install_faq_plugins`).
4. Unterseiten (Crew, Weihnachts-Board, Git-Anleitung) als externe Links auf
   `test.spacegame.monkey.cab`.
5. Tests nach dem Muster von `tests/test_faq.py`.

### B. Crew-Farben (Code, klein)

Feld `color` an `Section` (Migration) und die Farbe als CSS-Variable im Team-Template.
Das Feld sollte nur eine Auswahl aus festen Farbtönen erlauben, keinen freien
Hex-Wert, damit der Kontrast stimmt.

### C. Datenschutz (Antwort an die Kollegen)

Was die Seite erfasst und wohin es geht:

- **Cookies** (alle technisch notwendig, Liste in `space_game/theme/cookies.py`):
  Sprache (`django_language`), CSRF-Schutz (`__Secure-csrftoken`), Session
  (`__Secure-sessionid`, nur nach Anmeldung), Hinweis-Meldungen (`messages`) und
  die Entscheidung im Cookie-Banner. Der Banner hat derzeit keine optionale
  Gruppe, Tracking-Cookies gibt es also nicht.
- **Einwilligungs-Protokoll**: Der Cookie-Banner (djangocms-cookie-love)
  speichert Einwilligungen mit gehashter IP-Adresse (`COOKIE_LOVE_IP_SALT`). Das
  gehört in die Datenschutzerklärung.
- **Sentry**: nur serverseitig (Django, Celery, Redis). `send_default_pii` ist
  nicht gesetzt, Sentry erhält also weder IP-Adressen noch Cookies oder
  Nutzerdaten, nur Fehlermeldungen mit Stacktrace und Request-Pfad.
  `traces_sample_rate` steht auf 0. Noch zu klären: ob in Produktion ein
  `SENTRY_DSN` gesetzt ist, und wo die Sentry-Instanz läuft (sentry.io in den USA
  oder selbst gehostet).
- Danach die Datenschutzerklärung auf monkey.cab ergänzen lassen.

### D. Streamer-Kit (sobald das Kit da ist)

1. Kit hochladen (Filer oder fester Link auf `spacegame.monkey.cab`).
2. Logbuch-Beitrag mit Tag „Presse“ und Download-Link.
3. In der FAQ unter „Wo finde ich das Streamer-Kit?“ einen Link-Button
   „Herunterladen“ als Kind-Baustein anlegen. Auf der Live-Seite muss die Frage
   einmal im CMS angelegt werden, weil der Katalog nur für neue Installationen gilt.

### E. Danach: Branch für /unslop

Eigener Branch nach dem Merge dieses Branches, damit sich Vorher und Nachher
sauber vergleichen lassen (Screenshots der gleichen Seiten vor und nach dem Lauf).
