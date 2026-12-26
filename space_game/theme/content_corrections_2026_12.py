# ruff: noqa: E501
"""Corrected site copy as of 25.12.2026, installed as drafts only.

Sources: the guide on https://spacegame.monkey.cab/download/ (as of 20.12.2026),
its sign-in page and the published pages. ``[LÜCKE: …]`` marks what no source answers.
A draft that still contains a gap must not be published.
"""

from space_game.theme.content_2026_12 import L

GUIDE = "https://spacegame.monkey.cab/download/"
FORGOT_PASSWORD = "https://spacegame.monkey.cab/account/forgot"  # noqa: S105 - a URL
DEAD_ROADMAP = "https://test.spacegame.monkey.cab/roadmap/"
GAP_MARKS = ("[LÜCKE:", "[GAP:")

# -- Download -----------------------------------------------------------------

DOWNLOAD_SUBTITLE = L(
    "Ein Launcher für alles: Er installiert das Spiel (11,6 GB) und hält es danach "
    "von selbst aktuell. Dein Konto legst du beim ersten Start an. Der Launcher "
    "öffnet dafür deinen Browser.",
    "One launcher for everything: it installs the game (11.6 GB) and keeps it up to "
    "date on its own. You create your account on first start. The launcher opens "
    "your browser for that.",
)
STEP_ACCOUNT = L(
    "Konto im Browser anlegen, er öffnet sich von selbst",
    "Create your account in the browser, which opens on its own",
)
STEP_SIZE = L(
    "11,6 GB, Updates kommen von selbst",
    "11.6 GB, updates arrive on their own",
)

# Image next to the heading: (static file, alternative text)
AGE_RATING = (
    L("images/theme/age-rating-de.png", "images/theme/age-rating-en.png"),
    L(
        "Ab 12 Jahren, eigene Einstufung: Weltraumkämpfe. Enthält: Chat mit anderen "
        "Spielern, kleiner Spielautomat mit Spielgeld.",
        "Ages 12 and up, self-assessed rating: space combat. Contains: chat with other "
        "players, small slot machine with play money.",
    ),
)

GUIDE_CARD = {
    "title": L("Zum ersten Mal hier?", "First time here?"),
    "description": L(
        "Unsere Anleitung führt dich Schritt für Schritt vom Herunterladen bis zum "
        "ersten Start. Sie erklärt auch, warum dein Browser oder Windows vielleicht "
        "warnt.",
        "Our guide takes you step by step from the download to the first start. It "
        "also explains why your browser or Windows may show a warning. The guide is "
        "in German; the most important steps are on this page too.",
    ),
}
GUIDE_BUTTON = L("Zur Anleitung ↗", "Open the guide (German) ↗")

ACCOUNT_STEPS = L(
    "Klicke im Launcher auf „+ Konto hinzufügen“. Dein Browser öffnet sich. Melde "
    "dich mit E-Mail oder Discord an, oder lege ein neues Konto an. Bestätige dann "
    "„Als … anmelden“.\n"
    "Der Launcher lädt jetzt das Spiel. Klicke danach auf „Spielen“.",
    "In the launcher, use the plus button to add an account. Your browser opens. "
    "Sign in with email or Discord, or create a new account. Then confirm that you "
    "want to sign in.\n"
    "The launcher now downloads the game. After that, start it with the play button.",
)

INSTALL = {
    "win": L(
        "Klicke oben auf „Herunterladen · Windows“.\n"
        "Warnt dein Browser? Das kommt vor, wenn eine Datei noch selten geladen "
        "wurde. Drücke Strg + J. Es öffnet sich die Liste deiner Downloads. Wähle "
        "beim Launcher „Behalten“ oder „Trotzdem herunterladen“. In Edge: Klicke auf "
        "die drei Punkte, dann auf „Beibehalten“, dann auf den kleinen Pfeil neben "
        "„Löschen“ und auf „Trotzdem beibehalten“.\n"
        "Endet die Datei auf „.crdownload“? Dann ist sie noch nicht der Launcher. "
        "Dein Browser hält sie zurück. Geh noch einmal zum Schritt davor. Danach "
        "heißt die Datei SpaceGameLauncher-Windows.exe.\n"
        "Lege die Datei in einen eigenen Ordner, zum Beispiel Dokumente\\SpaceGame. "
        "Das Spiel kommt später daneben und braucht 11,6 GB Platz.\n"
        "Starte die Datei mit einem Doppelklick.\n"
        "Erscheint ein blaues Fenster „Der Computer wurde durch Windows geschützt“? "
        "Klicke auf „Weitere Informationen“ und dann auf „Trotzdem ausführen“. "
        "Windows fragt nach, solange eine neue Datei selten geladen wurde. Der "
        "Launcher ist signiert: Als Herausgeber steht dort der Name des Entwicklers.\n"
        + ACCOUNT_STEPS.de,
        "Click “Download · Windows” above.\n"
        "Does your browser show a warning? That happens while a file has not been "
        "downloaded very often. Press Ctrl + J to open your list of downloads. Choose "
        "“Keep” or “Download anyway” next to the launcher. In Edge: click the three "
        "dots, then “Keep”, then the small arrow next to “Delete” and “Keep anyway”.\n"
        "Does the file name end in “.crdownload”? Then it is not the launcher yet. "
        "Your browser is holding it back. Repeat the previous step. After that the "
        "file is called SpaceGameLauncher-Windows.exe.\n"
        "Put the file into a folder of its own, for example Documents\\SpaceGame. The "
        "game will be stored next to it and needs 11.6 GB.\n"
        "Double-click the file to start it.\n"
        "Do you see a blue window saying “Windows protected your PC”? Click “More "
        "info”, then “Run anyway”. Windows asks while a new file has not been "
        "downloaded very often. The launcher is signed: the publisher shown there is "
        "the developer's name.\n" + ACCOUNT_STEPS.en,
    ),
    "linux": L(
        "Entpacke das Archiv: tar -xzf SpaceGameLauncher-Linux.tar.gz\n"
        "Starte ./SpaceGameLauncher/SpaceGameLauncher. Du brauchst Grafiktreiber, die "
        "Vulkan können. Das Spiel kommt in einen Ordner daneben und braucht "
        "11,6 GB Platz.\n" + ACCOUNT_STEPS.de,
        "Unpack the archive: tar -xzf SpaceGameLauncher-Linux.tar.gz\n"
        "Run ./SpaceGameLauncher/SpaceGameLauncher. You need graphics drivers that "
        "support Vulkan. The game is stored in a folder next to it and needs "
        "11.6 GB.\n" + ACCOUNT_STEPS.en,
    ),
    "mac": L(
        "Klicke die geladene Datei doppelt an. Daraus wird SpaceGameLauncher.app. Du "
        "kannst sie in den Ordner „Programme“ ziehen.\n"
        "Starte die App. Dein Mac fragt einmal, ob du sie öffnen willst. Klicke auf "
        "„Öffnen“.\n"
        "Blockiert dein Mac die App? Öffne die Systemeinstellungen, dann „Datenschutz "
        "& Sicherheit“. Klicke unten bei SpaceGameLauncher auf „Trotzdem öffnen“.\n"
        + ACCOUNT_STEPS.de,
        "Double-click the downloaded file. It turns into SpaceGameLauncher.app. You "
        "can drag it into your Applications folder.\n"
        "Start the app. Your Mac asks once whether you want to open it. Click “Open”.\n"
        "Does your Mac block the app? Open System Settings, then “Privacy & "
        "Security”. Next to SpaceGameLauncher at the bottom, click “Open Anyway”.\n"
        + ACCOUNT_STEPS.en,
    ),
}
CHECKSUM_LABEL = L("Prüfsumme (SHA-256)", "Checksum (SHA-256)")
CHECKSUM_CARD = {
    "title": L("Was ist die Prüfsumme?", "What is the checksum?"),
    "description": L(
        "Die lange Zeile aus Buchstaben und Zahlen ist wie ein Fingerabdruck der "
        "Datei. Damit kannst du prüfen, ob sie heil bei dir angekommen ist. Du musst "
        "das nicht tun. Wie es geht, steht in der Anleitung.",
        "The long line of letters and numbers works like a fingerprint of the file. "
        "You can use it to check that the file arrived intact. You don't have to. The "
        "guide explains how.",
    ),
}
GRAPHICS_CARD_INFO = L(
    "Du brauchst eine eigene Grafikkarte. Das ist das Bauteil, das die Bilder für "
    "deinen Bildschirm berechnet. Unser Richtwert ist die Nvidia RTX 2080, ein Modell "
    "von 2018. Gleich starke oder stärkere Karten gehen auch. Wie du herausfindest, "
    "welche Karte du hast, steht unter System & FAQ.",
    "You need a dedicated graphics card. That is the part that draws the images for "
    "your screen. Our guideline is the Nvidia RTX 2080, a model from 2018. Cards that "
    "are equally powerful or better work too. System & FAQ explains how to find out "
    "which card you have.",
)

# -- System & FAQ -------------------------------------------------------------

STORAGE_ROW = (
    L("11,6 GB", "11.6 GB"),
    L(
        "So viel Platz braucht das installierte Spiel. Der Launcher hält es aktuell",
        "The space the installed game needs. The launcher keeps it up to date",
    ),
)
GRAPHICS_ROW_HINT = L(
    "Eine integrierte Grafik reicht nicht. Welche Karte du hast, erfährst du bei den "
    "häufigen Fragen",
    "Integrated graphics won't do. The questions on this page explain how to find out "
    "which card you have",
)

FAQ_DISCORD_ANSWER = L(
    "Nein. Den Launcher lädst du ohne Anmeldung herunter. Dein Spielkonto legst du "
    "beim ersten Start an: Der Launcher öffnet deinen Browser, und dort reicht eine "
    "E-Mail-Adresse. Discord ist freiwillig, Neuigkeiten gibt es dort aber zuerst.",
    "No. You download the launcher without signing in. You create your game account "
    "on first start: the launcher opens your browser, and an email address is all "
    "you need there. Discord is optional, but news lands there first.",
)
FAQ_BUGS_ANSWER = L(
    "Am einfachsten direkt im Launcher: Klicke oben rechts auf „Fehler melden“. Die "
    "technischen Protokolle hängen dann schon dran.\n\n"
    "Oder du schreibst in unserem Discord ins Forum #alpha-bugs.",
    "The easiest way is in the launcher itself: use the button for reporting a "
    "bug at the top right. The technical logs are attached automatically.\n\n"
    "Or post in the #alpha-bugs forum on our Discord.",
)

# (question, answer, optional button)
NEW_FAQ_ITEMS = [
    (
        L("Welche Grafikkarte habe ich?", "Which graphics card do I have?"),
        L(
            "Windows: Drücke Strg + Umschalt + Esc. Der Task-Manager öffnet sich. "
            "Klicke auf „Leistung“ und dann links auf „GPU“. Oben rechts steht der Name "
            "deiner Grafikkarte. Siehst du mehrere, klicke sie nacheinander an.\n\n"
            "Mac: Klicke oben links auf den Apfel, dann auf „Über diesen Mac“. Dort "
            "steht der Chip oder die Grafikkarte.\n\n"
            "Linux: Öffne ein Terminal und gib ein: lspci | grep -i vga",
            "Windows: press Ctrl + Shift + Esc to open Task Manager. Click “Performance”, "
            "then “GPU” on the left. The name of your graphics card is at the top right. "
            "If there are several, click each of them.\n\n"
            "Mac: click the Apple logo at the top left, then “About This Mac”. It lists "
            "the chip or the graphics card.\n\n"
            "Linux: open a terminal and enter: lspci | grep -i vga",
        ),
        None,
    ),
    (
        L("Was bedeutet „RTX 2080“?", "What does “RTX 2080” mean?"),
        L(
            "Das ist der Name einer Grafikkarte von Nvidia aus dem Jahr 2018. Sie ist "
            "unser Richtwert dafür, wie stark deine Karte etwa sein sollte. Du musst "
            "nicht genau dieses Modell haben. Eine gleich starke oder stärkere Karte "
            "geht auch.",
            "It is the name of a graphics card by Nvidia from 2018. We use it as a "
            "guideline for how powerful your card should be. You don't need this exact "
            "model. A card that is equally powerful or better works too.",
        ),
        None,
    ),
    (
        L("Was ist eine Prüfsumme (SHA-256)?", "What is a checksum (SHA-256)?"),
        L(
            "Eine lange Zeile aus Buchstaben und Zahlen, wie ein Fingerabdruck der "
            "Datei. Kommt bei dir dieselbe Zeile heraus, ist die Datei heil angekommen. "
            "Du musst das nicht prüfen, um zu spielen.\n\n"
            "So geht es unter Windows: Öffne die Eingabeaufforderung im Download-Ordner "
            "und gib ein: certutil -hashfile SpaceGameLauncher-Windows.exe SHA256\n\n"
            "Unter Linux und Mac gibst du im Terminal shasum -a 256 und dahinter den "
            "Dateinamen ein.",
            "A long line of letters and numbers that works like a fingerprint of the "
            "file. If you get the same line, the file arrived intact. You don't have to "
            "check this to play.\n\n"
            "On Windows, open a command prompt in your downloads folder and enter: "
            "certutil -hashfile SpaceGameLauncher-Windows.exe SHA256\n\n"
            "On Linux and Mac, enter shasum -a 256 followed by the file name in a "
            "terminal.",
        ),
        None,
    ),
    (
        L(
            "Ich habe mein Passwort vergessen. Was nun?",
            "I forgot my password. What now?",
        ),
        L(
            "Klicke auf der Anmeldeseite auf „Passwort vergessen“ oder nimm den Knopf "
            "hier. Das gilt für Konten mit E-Mail. Meldest du dich mit Discord an, "
            "änderst du dein Passwort bei Discord.",
            "Click “Passwort vergessen” (forgot password) on the sign-in page, or use "
            "the button here. This is for accounts with an email address. If you sign in "
            "with Discord, change your password at Discord.",
        ),
        (L("Passwort zurücksetzen ↗", "Reset password ↗"), FORGOT_PASSWORD),
    ),
    (
        L("Wo sehe ich, ob der Server läuft?", "Where can I see if the server is up?"),
        L(
            "Oben im Launcher steht, ob der Server online ist.",
            "The top of the launcher shows whether the server is online.",
        ),
        None,
    ),
    (
        L("Wie steuere ich mein Schiff?", "How do I steer my ship?"),
        L(
            "Mit Maus und Tastatur, ungefähr so wie einen Charakter in World of "
            "Warcraft.\n\n"
            "[LÜCKE: Welche Tasten gibt es? Kann man sie im Spiel ändern?]",
            "With mouse and keyboard, much like a character in World of Warcraft.\n\n"
            "[GAP: Which keys are there? Can players change them?]",
        ),
        None,
    ),
    (
        L("Wie docke ich an einer Station an?", "How do I dock at a station?"),
        L(
            "[LÜCKE: Andocken Schritt für Schritt: Entfernung, Taste, Erlaubnis?]",
            "[GAP: Docking step by step: distance, key, permission?]",
        ),
        None,
    ),
    (
        L("Wie baue ich Rohstoffe ab?", "How do I mine resources?"),
        L(
            "Rohstoffe stecken in Asteroiden. Der Scanner zeigt dir vor dem Bohren, was "
            "in einem Asteroiden steckt. So entscheidest du, ob er sich lohnt.\n\n"
            "[LÜCKE: Welche Ausrüstung und welche Tasten braucht man? Stimmt das mit dem "
            "Scanner in 0.7.3 noch?]",
            "Resources are found in asteroids. The scanner shows you what an asteroid "
            "contains before you drill. That lets you decide whether it is worth it.\n\n"
            "[GAP: Which equipment and keys are needed? Is the scanner part still true in "
            "0.7.3?]",
        ),
        None,
    ),
    (
        L("Wie trete ich einer Flotte bei?", "How do I join a fleet?"),
        L(
            "Flotten gibt es schon im Spiel.\n\n"
            "[LÜCKE: Wie tritt man bei oder gründet eine? Wo im Menü? Braucht man eine "
            "Einladung?]",
            "Fleets are already in the game.\n\n"
            "[GAP: How do you join or found one? Where in the menu? Do you need an "
            "invitation?]",
        ),
        None,
    ),
    (
        L("Was ist „Burps 100“?", "What is “Burps 100”?"),
        L(
            "Eine Rangliste im Spiel. Jeder Gewinn, den du beim Handeln machst, bringt "
            "dich dort ein Stück nach oben.\n\n"
            "[LÜCKE: Was genau zählt? Wo sieht man die Liste? Woher kommt der Name?]",
            "A leaderboard in the game. Every profit you make by trading moves you up a "
            "little.\n\n"
            "[GAP: What exactly counts? Where can you see the list? Where does the name "
            "come from?]",
        ),
        None,
    ),
    (
        L("Wie viel Arbeitsspeicher brauche ich?", "How much memory (RAM) do I need?"),
        L(
            "[LÜCKE: Wie viel GB Arbeitsspeicher mindestens, wie viel empfohlen?]\n\n"
            "So siehst du unter Windows, wie viel du hast: Drücke Strg + Umschalt + Esc, "
            "klicke auf „Leistung“ und dann auf „Arbeitsspeicher“.",
            "[GAP: How many GB of memory at least, how many recommended?]\n\n"
            "To see how much you have on Windows, press Ctrl + Shift + Esc, click "
            "“Performance” and then “Memory”.",
        ),
        None,
    ),
]

# -- Roadmap ------------------------------------------------------------------

# None of the old targets exists any more. Only the crew list has a new home.
ROADMAP_LINKS = {"crew/": "/contributor/#crews", "board/": "", "anleitung/": ""}
ROADMAP_SIGNED = (
    L(
        "Signierte Updates für Windows sind beantragt",
        "Signed updates for Windows are being applied for",
    ),
    L("Der Launcher für Windows ist signiert", "The Windows launcher is signed"),
)

# -- Logbook ------------------------------------------------------------------

HISTORICAL_POSTS = [
    "devlog-5",
    "devlog-6",
    "devlog-7",
    "devlog-8",
    "devlog-9",
    "news-0-4",
    "news-discord",
]
NOTICE_MARK = L("Stand von damals", "As of back then")
NOTICE = L(
    '<p class="sg-notice"><strong>Stand von damals:</strong> Dieser Beitrag ist vom '
    "{date}. Manches ist heute anders. Space Game ist seit dem 12. November 2026 in "
    "der Open Alpha und läuft auf Windows, Linux und Mac. Discord ist freiwillig. "
    'Den aktuellen Launcher findest du auf der <a href="/download/">Download-Seite'
    "</a>.</p>",
    '<p class="sg-notice"><strong>As of back then:</strong> This post is from {date}. '
    "Some things have changed. Space Game has been in Open Alpha since 12 November "
    "2026 and runs on Windows, Linux and Mac. Discord is optional. You will find the "
    'current launcher on the <a href="/download/">download page</a>.</p>',
)


def _sections(intro, *sections):
    return f"<p>{intro}</p>" + "".join(
        f"<h2>{heading}</h2>" + "".join(f"<p>{text}</p>" for text in texts)
        for heading, *texts in sections
    )


DOWNLOAD_LINK = L(
    '<a href="/download/">Download-Seite</a>',
    '<a href="/download/">download page</a>',
)
FAQ_LINK = '<a href="/faq/">System &amp; FAQ</a>'

# slug -> complete new texts of the how-to posts
REWRITTEN_POSTS = {
    "news-launcher": {
        "title": L(
            "Der Launcher auf Windows, Linux und Mac",
            "Using the launcher on Windows, Linux and Mac",
        ),
        "summary": L(
            "Vom Herunterladen bis zum ersten Start: So installierst du Space Game in "
            "der Open Alpha.",
            "From the download to the first start: how to install Space Game in the "
            "Open Alpha.",
        ),
        "post_text": L(
            _sections(
                "Mit dem Launcher installierst du Space Game. Er hält das Spiel danach "
                "von selbst aktuell. Es gibt ihn für Windows, Linux und Mac. Diesen "
                "Beitrag haben wir im Dezember 2026 auf den Stand der Open Alpha "
                "gebracht.",
                (
                    "Die richtige Datei wählen",
                    (
                        f"Lade den Launcher nur von unserer {DOWNLOAD_LINK.de}. Eine "
                        "Anmeldung brauchst du dafür nicht. Für Windows ist es eine "
                        ".exe-Datei, für Linux ein Archiv (.tar.gz), für den Mac eine "
                        ".zip-Datei. Beim Mac gibt es zwei Fassungen: eine für Geräte mit "
                        "M-Chip (Apple Silicon) und eine für Geräte mit Intel-Chip."
                    ),
                ),
                (
                    "Installieren",
                    (
                        "Windows: Lege die Datei in einen eigenen Ordner und starte sie mit "
                        "einem Doppelklick. Zeigt Windows ein blaues Fenster, klicke auf "
                        "„Weitere Informationen“ und dann auf „Trotzdem ausführen“."
                    ),
                    (
                        "Linux: Entpacke das Archiv und starte "
                        "./SpaceGameLauncher/SpaceGameLauncher."
                    ),
                    (
                        "Mac: Klicke die Datei doppelt an und starte dann die App. Dein Mac "
                        "fragt beim ersten Mal nach. Klicke auf „Öffnen“."
                    ),
                    "Das installierte Spiel braucht 11,6 GB Platz.",
                ),
                (
                    "Konto anlegen",
                    (
                        "Klicke im Launcher auf „+ Konto hinzufügen“. Dein Browser öffnet "
                        "sich. Dort meldest du dich mit E-Mail oder Discord an oder legst "
                        "ein neues Konto an. Discord ist freiwillig."
                    ),
                ),
                (
                    "Wenn der Start nicht gelingt",
                    (
                        "Prüfe zuerst, ob du die richtige Datei für deinen Computer hast und "
                        f"ob er die Anforderungen unter {FAQ_LINK} erfüllt. Klappt es "
                        "trotzdem nicht, klicke im Launcher oben rechts auf „Fehler "
                        "melden“. Oder schreibe in unserem Discord ins Forum #alpha-bugs."
                    ),
                ),
            ),
            _sections(
                "The launcher installs Space Game and keeps it up to date on its own. "
                "It is available for Windows, Linux and Mac. We updated this post for "
                "the Open Alpha in December 2026.",
                (
                    "Choose the right file",
                    (
                        f"Only get the launcher from our {DOWNLOAD_LINK.en}. You don't need "
                        "to sign in for that. Windows uses an .exe file, Linux an archive "
                        "(.tar.gz) and the Mac a .zip file. There are two versions for the "
                        "Mac: one for devices with an M-series chip (Apple Silicon) and one "
                        "for devices with an Intel chip."
                    ),
                ),
                (
                    "Install it",
                    (
                        "Windows: put the file into a folder of its own and double-click it. "
                        "If Windows shows a blue window, click “More info”, then “Run "
                        "anyway”."
                    ),
                    (
                        "Linux: unpack the archive and run "
                        "./SpaceGameLauncher/SpaceGameLauncher."
                    ),
                    (
                        "Mac: double-click the file, then start the app. Your Mac asks the "
                        "first time. Click “Open”."
                    ),
                    "The installed game needs 11.6 GB.",
                ),
                (
                    "Create your account",
                    (
                        "In the launcher, use the plus button to add an account. Your "
                        "browser opens. Sign in there with email or Discord, or create a "
                        "new account. Discord is optional."
                    ),
                ),
                (
                    "When the launcher will not start",
                    (
                        "First check that you have the right file for your computer and that "
                        f"it meets the requirements in {FAQ_LINK}. If it still doesn't "
                        "work, use the button for reporting a bug at the top right of the "
                        "launcher. Or post in the #alpha-bugs forum on our Discord."
                    ),
                ),
            ),
        ),
    },
    "news-feedback": {
        "title": L(
            "So wird aus einem Fehler ein hilfreicher Bericht",
            "Turning a bug into a useful report",
        ),
        "summary": L(
            "Was ist passiert, was hast du erwartet, und wo meldest du es? So hilfst "
            "du uns in der Open Alpha am meisten.",
            "What happened, what did you expect, and where do you report it? This is "
            "how you help us most during the Open Alpha.",
        ),
        "post_text": L(
            _sections(
                "In der Open Alpha gehören Fehler noch dazu. Mit einem guten Bericht "
                "finden wir sie schneller. Du musst dafür kein Technikwissen haben. "
                "Diesen Beitrag haben wir im Dezember 2026 aktualisiert.",
                (
                    "Der einfachste Weg",
                    (
                        "Klicke im Launcher oben rechts auf „Fehler melden“. Die technischen "
                        "Protokolle hängen dann von selbst dran. Du beschreibst nur noch, "
                        "was passiert ist."
                    ),
                    (
                        "Du kannst auch in unserem Discord ins Forum #alpha-bugs schreiben. "
                        "Schau dort kurz nach, ob jemand das Problem schon gemeldet hat."
                    ),
                ),
                (
                    "Was uns hilft",
                    (
                        "Schreibe auf, was du gerade tun wolltest. Schreibe dann, was "
                        "stattdessen passiert ist. Tritt der Fehler immer wieder auf, nenne "
                        "die Schritte der Reihe nach. Sag uns auch, ob du Windows, Linux "
                        "oder einen Mac benutzt. Die Ursache musst du nicht kennen."
                    ),
                ),
                (
                    "Bilder",
                    (
                        "Ein Bild vom ganzen Bildschirm hilft oft mehr als ein kleiner "
                        "Ausschnitt. Achte darauf, dass keine privaten Daten zu sehen sind. "
                        "Passwörter gehören nie in einen Bericht."
                    ),
                ),
            ),
            _sections(
                "Bugs are still part of the Open Alpha. A good report helps us find "
                "them faster. You don't need any technical knowledge. We updated this "
                "post in December 2026.",
                (
                    "The easiest way",
                    (
                        "Use the button for reporting a bug at the top right of the "
                        "launcher. The technical logs are attached automatically. All you "
                        "do is describe what happened."
                    ),
                    (
                        "You can also post in the #alpha-bugs forum on our Discord. Have a "
                        "quick look there to see whether someone has reported the problem "
                        "already."
                    ),
                ),
                (
                    "What helps us",
                    (
                        "Write down what you were trying to do. Then write what happened "
                        "instead. If the bug keeps coming back, list the steps in order. "
                        "Tell us whether you use Windows, Linux or a Mac. You don't need to "
                        "know the cause."
                    ),
                ),
                (
                    "Screenshots",
                    (
                        "A picture of the whole screen often helps more than a small "
                        "section. Make sure it shows no private data. Passwords never "
                        "belong in a report."
                    ),
                ),
            ),
        ),
    },
}

# The first-flight post is fine apart from the stage of development.
WORDING_POSTS = {
    "news-first-flight": [
        (
            L(
                "bereits eine wertvolle Beobachtung für die Pre-Alpha",
                "already useful Pre-Alpha feedback",
            ),
            L(
                "bereits eine wertvolle Beobachtung für die Open Alpha",
                "already useful Open Alpha feedback",
            ),
        ),
        (
            L("So kannst du die Pre-Alpha", "exploring the Pre-Alpha"),
            L("So kannst du die Open Alpha", "exploring the Open Alpha"),
        ),
    ],
}
