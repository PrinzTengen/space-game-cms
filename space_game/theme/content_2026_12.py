"""Site copy as of 01.12.2026 (INHALTE.md from the game team), page by page.

Each page lists the placeholders it replaces. A placeholder holds a list of
plugin nodes ``(plugin_type, config, children)``. ``L(de, en)`` marks a value
per language, ``Img(name)`` an image file that the install command imports
into the filer. Placeholders that are not listed stay as they are (the
logbook teaser and the gallery on the home page, the team sections on the
contributor page).
"""

from dataclasses import dataclass
from dataclasses import field

DISCORD = "https://discord.gg/TeGQrqprRM"
LAUNCHER_BASE = "https://spacegame.monkey.cab/download/launcher/"
TEST_ROADMAP = "https://test.spacegame.monkey.cab/roadmap/"
IMAGE_FOLDER = "Inhalte 2026-12"


@dataclass(frozen=True)
class L:
    de: str
    en: str


@dataclass(frozen=True)
class Img:
    name: str


@dataclass
class PageSpec:
    key: str
    lookup: dict
    title: L
    menu_title: L
    page_title: L | None = None
    slug: str = ""
    template: str = "cms/default.html"
    redirect: str | None = None
    placeholders: dict = field(default_factory=dict)


def btn(name, url, context="secondary"):
    return (
        "TextLinkPlugin",
        {
            "name": name,
            "link": {"external_link": url},
            "template": "default",
            "link_type": "btn",
            "link_context": context,
            "link_size": "",
            "target": "",
        },
        [],
    )


def node(plugin_type, children=(), **config):
    return (plugin_type, config, list(children))


# -- Home ---------------------------------------------------------------------

HOME = PageSpec(
    key="home",
    lookup={"is_home": True},
    title=L("Start", "Home"),
    menu_title=L("Start", "Home"),
    page_title=L(
        "Space Game – ein Weltraum-MMO aus der Community",
        "Space Game – a community-built space MMO",
    ),
    template="cms/home.html",
    placeholders={
        "hero": [
            node(
                "SpaceGameHeroPlugin",
                [
                    btn(
                        L("Launcher herunterladen", "Download the launcher"),
                        "/download/",
                        "primary",
                    ),
                    btn(L("Zum Discord", "Join the Discord"), DISCORD),
                ],
                eyebrow=L(
                    "Weltraum-MMO · Free-to-Play · Open Alpha",
                    "Space MMO · Free to play · Open Alpha",
                ),
                title=L("Hier bestimmen die Spieler.", "The players call the shots."),
                description=L(
                    "Ein kostenloses Weltraum-MMO für Windows, Linux und Mac. Gebaut "
                    "wird es als Community-Projekt, und wer mag, baut mit.",
                    "A free-to-play space MMO for Windows, Linux and Mac. It's built "
                    "as a community project, and anyone who wants to can help build it.",
                ),
                note=L(
                    "Open Alpha seit 12. November 2026 · Discord ist freiwillig",
                    "Open Alpha since 12 November 2026 · Discord is optional",
                ),
                image=Img("hero-2560.webp"),
                image_alt=L(
                    "Die Ringstation Scirocco, winzig vor einem riesigen rot-goldenen "
                    "Nebel mit einem hellen Stern in der Mitte.",
                    "The ring station Scirocco, tiny in front of a vast red and gold "
                    "nebula with a bright star at its heart.",
                ),
            ),
        ],
        "discovery": [
            node(
                "SpaceGameCardsPlugin",
                [
                    node(
                        "SpaceGameCardPlugin",
                        eyebrow=L(
                            "System 1 · Silikat-Gürtel",
                            "System 1 · Silicate Belt",
                        ),
                        title=L("Abbauen", "Mine"),
                        description=L(
                            "Laser an, Frachtraum auf: Im Asteroidengürtel holst du Erz "
                            "aus dem Fels. Im Schrottfeld recycelst du Material, mit "
                            "eigenen kleinen Minispielen.",
                            "Lasers on, cargo hold open: in the asteroid belt you cut ore "
                            "from the rock. In the scrap field you recycle material, with "
                            "its own little minigames.",
                        ),
                        image=Img("mine-1800.webp"),
                        image_alt=L(
                            "Ein Bergbauschiff feuert einen blauen Laser auf einen "
                            "Asteroiden, die Triebwerke brennen vor einem "
                            "orangefarbenen Nebel.",
                            "A mining ship fires a blue laser at an asteroid, its "
                            "engines burning in front of an orange nebula.",
                        ),
                    ),
                    node(
                        "SpaceGameCardPlugin",
                        eyebrow=L("System 2 · Levante", "System 2 · Levante"),
                        title=L("Handeln", "Trade"),
                        description=L(
                            "Kaufen, wo es billig ist, verkaufen, wo es fehlt, oder die "
                            "Ware gleich selbst herstellen. Die Preise machen die "
                            "Spieler. Jeder Gewinn bringt dich in der Rangliste "
                            "„Burps 100“ ein Stück nach oben.",
                            "Buy where it's cheap, sell where it's scarce, or make the "
                            "goods yourself. The players set the prices. Every profit "
                            "moves you a little further up the “Burps 100” leaderboard.",
                        ),
                        image=Img("trade-1800.webp"),
                        image_alt=L(
                            "Die Station Levante mit Kuppeln, Andockarm und leuchtender "
                            "Linse vor einem blau-goldenen Nebel.",
                            "Station Levante with its domes, docking arm and glowing lens "
                            "in front of a blue and gold nebula.",
                        ),
                    ),
                    node(
                        "SpaceGameCardPlugin",
                        [btn(L("Zur Roadmap", "See the roadmap"), "/roadmap/")],
                        eyebrow=L("System 3 · Sky City", "System 3 · Sky City"),
                        title=L("Erkunden", "Explore"),
                        description=L(
                            "Vier Sternsysteme hängen über Sternentore zusammen, eines "
                            "davon ist Sky City. Wohin die Karte als Nächstes wächst, "
                            "planen wir mit der Community.",
                            "Four star systems are linked by stargates, Sky City among "
                            "them. Where the map grows next, we plan with the community.",
                        ),
                        image=Img("explore-2560.webp"),
                        image_alt=L(
                            "Die Straßen von Sky City: dunkle Türme, Neonschilder und "
                            "Lampenreihen, dahinter ein rosafarbener Nebel.",
                            "The streets of Sky City: dark towers, neon signs and rows of "
                            "lamps, with a pink nebula behind them.",
                        ),
                    ),
                    node(
                        "SpaceGameCardPlugin",
                        eyebrow=L("System 4 · Scirocco", "System 4 · Scirocco"),
                        title=L("Kämpfen", "Fight"),
                        description=L(
                            "Manche Gegner im PvE fallen nur, wenn ihr zusammen "
                            "angreift. PvP gibt es bisher an genau einem Ort, rund um "
                            "die Station Scirocco. Es kann wachsen, bleibt aber immer "
                            "freiwillig.",
                            "Some PvE enemies only go down when you attack together. PvP "
                            "exists in exactly one place so far, around Scirocco "
                            "station. It may grow, but it will always be optional.",
                        ),
                        image=Img("fight-1800.webp"),
                        image_alt=L(
                            "Die Ringstation Scirocco von oben: ein großer Ring mit "
                            "Speichen und grün leuchtender Mitte, dahinter "
                            "orangefarbene und grüne Nebel.",
                            "The ring station Scirocco seen from above: a large ring with "
                            "spokes and a glowing green hub, with orange and green "
                            "nebulae behind it.",
                        ),
                    ),
                ],
                eyebrow=L("Das Spiel in vier Teilen", "The game in four parts"),
                title=L(
                    "Abbauen. Handeln. Erkunden. Kämpfen.",
                    "Mine. Trade. Explore. Fight.",
                ),
            ),
        ],
        "community": [
            node(
                "SpaceGameCTAPlugin",
                [btn(L("Zum Download", "Go to download"), "/download/", "primary")],
                eyebrow=L("Open Alpha", "Open Alpha"),
                title=L("Bereit für den ersten Start?", "Ready for lift-off?"),
                description=L(
                    "Launcher laden, Konto anlegen, losfliegen. Das Spiel installiert "
                    "der Launcher selbst, und aktuell hält er es auch.",
                    "Get the launcher, create an account, take off. The launcher "
                    "installs the game for you and keeps it up to date.",
                ),
            ),
        ],
    },
)


# -- About --------------------------------------------------------------------

JOIN_CTA = node(
    "SpaceGameCTAPlugin",
    [
        btn(L("Im Discord bewerben", "Apply on Discord"), DISCORD, "primary"),
        btn(L("monkey.cab ↗", "monkey.cab ↗"), "https://monkey.cab"),
    ],
    eyebrow=L("Mitmachen", "Join in"),
    title=L("Lust, mitzubauen?", "Want to build with us?"),
    description=L(
        "Bewirb dich im Discord und erzähl kurz, was du machst oder was du lernen "
        "möchtest.",
        "Apply on Discord and tell us briefly what you do or what you'd like to learn.",
    ),
    image=Img("produce-1800.webp"),
    anchor="mitmachen",
)


def text_card(eyebrow, title, description):
    return node(
        "SpaceGameCardPlugin",
        eyebrow=eyebrow,
        title=title,
        description=description,
    )


ABOUT = PageSpec(
    key="about",
    lookup={"reverse_id": "about"},
    slug="about",
    title=L("Über uns", "About"),
    menu_title=L("Über uns", "About"),
    page_title=L("Über uns – Space Game", "About – Space Game"),
    placeholders={
        "hero": [
            node(
                "SpaceGameHeroPlugin",
                eyebrow=L("Über Space Game", "About Space Game"),
                title=L(
                    "Ein Spiel, gebaut von seiner Community.",
                    "A game built by its community.",
                ),
                description=L(
                    "Kostenlos, ehrenamtlich entwickelt und offen für alle, die "
                    "mitmachen wollen. Hier steht, wie das funktioniert und wer "
                    "dahintersteckt.",
                    "Free to play, developed by volunteers and open to anyone who "
                    "wants to join in. Here's how it works and who's behind it.",
                ),
                layout="compact",
                image=Img("crew-1800.webp"),
                image_alt=L(
                    "Ein Schiff mit zwei hellen Triebwerksflammen fliegt über einem "
                    "Planeten mit Wolken, Kontinenten und Lichtern auf der Nachtseite.",
                    "A ship with two bright engine flames flies above a planet with "
                    "clouds, continents and lights on its night side.",
                ),
            ),
        ],
        "content": [
            node(
                "SpaceGameTextSectionPlugin",
                eyebrow=L("So spielt es sich", "How it plays"),
                title=L(
                    "Ruhig, taktisch, und der Markt gehört den Spielern.",
                    "Calm, tactical, and the market belongs to the players.",
                ),
                column_1=L(
                    "Du steuerst dein Schiff mit Maus und Tastatur, ungefähr so wie "
                    "einen Charakter in World of Warcraft. Dein Schiff ist dein "
                    "Charakter. Hektisch wird es selten: Space Game spielt sich ruhig "
                    "und taktisch, an manchen Abenden auch einfach entspannt.",
                    "You fly your ship with mouse and keyboard, much like a character "
                    "in World of Warcraft. Your ship is your character. Things rarely "
                    "get hectic: Space Game plays calm and tactical, and some evenings "
                    "it's simply relaxing.",
                ),
                column_2=L(
                    "Feste Preise gibt es nicht. Was die Spieler abbauen, herstellen "
                    "und verkaufen, bestimmt Angebot und Nachfrage auf den Märkten. "
                    "Wer eine Lücke entdeckt, verdient daran.",
                    "There are no fixed prices. What players mine, produce and sell "
                    "drives supply and demand on the markets. Spot a gap, and you'll "
                    "profit from it.",
                ),
                image=Img("mine-1800.webp"),
                image_alt=L(
                    "Ein Bergbauschiff feuert einen blauen Laser auf einen Asteroiden, "
                    "die Triebwerke brennen vor einem orangefarbenen Nebel.",
                    "A mining ship fires a blue laser at an asteroid, its engines "
                    "burning in front of an orange nebula.",
                ),
            ),
            node(
                "SpaceGameCardsPlugin",
                [
                    text_card(
                        L("Preis", "Price"),
                        L("Kostenlos", "Free"),
                        L(
                            "Free-to-Play, und das soll für immer so bleiben.",
                            "Free to play, and meant to stay that way forever.",
                        ),
                    ),
                    text_card(
                        L("Läuft auf", "Runs on"),
                        L("Windows, Linux, Mac", "Windows, Linux, Mac"),
                        L(
                            "Mac mit Apple Silicon und mit Intel-Chip. Dazu brauchst du "
                            "eine eigene Grafikkarte, etwa ab Nvidia RTX 2080.",
                            "Mac on Apple Silicon and Intel. You'll also need a "
                            "dedicated graphics card, around Nvidia RTX 2080 or better.",
                        ),
                    ),
                    text_card(
                        L("Sprachen", "Languages"),
                        L("Deutsch, Englisch, Französisch", "German, English, French"),
                        L(
                            "Im Spiel und im Launcher. Weitere Sprachen übersetzen wir "
                            "gemeinsam mit euch.",
                            "In the game and the launcher. More languages are coming, "
                            "translated with your help.",
                        ),
                    ),
                    text_card(
                        L("Heute im Spiel", "In the game today"),
                        L("4 Sternsysteme", "4 star systems"),
                        L(
                            "Dazu Markt, Flotten, Chat und eine Agrarkolonie.",
                            "Plus a market, fleets, chat and an agricultural colony.",
                        ),
                    ),
                ],
                eyebrow=L("Auf einen Blick", "At a glance"),
                title=L("Das Wichtigste in Kürze.", "The essentials."),
            ),
            node(
                "SpaceGameTextSectionPlugin",
                [btn(L("Alle Crews ansehen", "Meet the crews"), "/contributor/#crews")],
                eyebrow=L("Community-Projekt", "Community project"),
                title=L(
                    "Ehrenamtlich gebaut, gemeinsam entschieden.",
                    "Built by volunteers, decided together.",
                ),
                column_1=L(
                    "Angefangen hat alles mit einem Experiment von Christopher Müller, "
                    "in der Community „Shorty“ genannt. Er wollte wissen, wie weit man "
                    "kommt, wenn man ein Spiel mit KI programmiert. Inzwischen baut "
                    "eine ganze Community daran mit.",
                    "It all started as an experiment by Christopher Müller, known in "
                    "the community as “Shorty”. He wanted to see how far you can get by "
                    "programming a game with AI. Today a whole community is building it.",
                ),
                column_2=L(
                    "Die Freiwilligen arbeiten in Crews: In der Werft entstehen Schiffe "
                    "und Stationen, im Maschinenraum Code und Spielmechanik, in der "
                    "Navigation die Geschichten rund ums Spiel. Größere Fragen "
                    "diskutieren wir eine Woche lang im Discord, entschieden wird dann "
                    "gemeinsam im Stream.",
                    "Volunteers work in crews: the Shipyard builds ships and stations, "
                    "Engineering handles code and game mechanics, the Navigators write "
                    "the stories around the game. Bigger questions get a week of "
                    "discussion on Discord, then we decide together on stream.",
                ),
                image=Img("fight-1800.webp"),
                image_alt=L(
                    "Die Ringstation Scirocco von oben: ein großer Ring mit Speichen "
                    "und grün leuchtender Mitte, dahinter orangefarbene und grüne "
                    "Nebel.",
                    "The ring station Scirocco seen from above: a large ring with "
                    "spokes and a glowing green hub, with orange and green nebulae "
                    "behind it.",
                ),
                image_position="left",
            ),
            node(
                "SpaceGameTextSectionPlugin",
                [
                    btn(
                        L("Mehr auf monkey.cab ↗", "More on monkey.cab (German) ↗"),
                        "https://monkey.cab/#mission",
                    ),
                ],
                eyebrow=L("Warum wir das machen", "Why we do this"),
                title=L("Mehr als ein Spiel.", "More than a game."),
                column_1=L(
                    "Hinter Space Game steht Monkey Cab Studio. Wir wollen Jung und Alt "
                    "spielerisch an KI heranführen, und das Spiel ist dafür Lernort und "
                    "Treffpunkt zugleich. Wer mitbaut, sieht nebenbei, was KI kann, wo "
                    "ihre Grenzen liegen und wie viel menschliche Arbeit trotzdem in "
                    "jedem Schiff steckt.",
                    "Space Game is made by Monkey Cab Studio. We want to introduce young "
                    "and old to AI through play, and the game is both a place to learn "
                    "and a place to meet. Build with us and you'll see along the way "
                    "what AI can do, where its limits are, and how much human work still "
                    "goes into every ship.",
                ),
                column_2=L(
                    "Dabei haben wir etwas gelernt: Gemeinsames Spielen bringt Menschen "
                    "zusammen, die sich im Alltag vielleicht nie begegnen würden. Wer "
                    "zusammen spielt, hilft sich, plant gemeinsam und lernt voneinander. "
                    "Wie alt jemand ist, tritt dabei in den Hintergrund.",
                    "And we've learned something along the way: playing together brings "
                    "people together who might never meet in everyday life. When you "
                    "play together, you help each other, plan together and learn from "
                    "one another. How old someone is fades into the background.",
                ),
                image=Img("trade-1800.webp"),
                image_alt=L(
                    "Die Station Levante mit Kuppeln, Andockarm und leuchtender Linse "
                    "vor einem blau-goldenen Nebel.",
                    "Station Levante with its domes, docking arm and glowing lens in "
                    "front of a blue and gold nebula.",
                ),
            ),
            node(
                "SpaceGameWindowsPlugin",
                [
                    node(
                        "SpaceGameWindowPlugin",
                        [
                            btn(
                                L("Zu den Mitwirkenden", "Meet the contributors"),
                                "/contributor/",
                            ),
                        ],
                        title=L("Für Creators und Artists", "For creators and artists"),
                        text=L(
                            "Ob 3D-Modelle, Sound, Texte, Übersetzungen oder UI-Design: "
                            "Hier landet deine Arbeit in einem echten, laufenden Spiel, "
                            "und alle können sie sehen. Unser Ziel ist, dass alles "
                            "Kreative von Menschen kommt und die KI nur den Code "
                            "schreibt.\n\n"
                            "Auf der Seite „Mitwirkende“ stellt sich vor, wer mitbaut, "
                            "mit Link zum eigenen Portfolio. Noch arbeiten alle "
                            "ehrenamtlich. Ist die Gemeinnützigkeit anerkannt und kommen "
                            "genug Spenden zusammen, können wir uns vorstellen, "
                            "Mitwirkende auch zu unterstützen.",
                            "Whether it's 3D models, sound, writing, translation or UI "
                            "design: your work ends up in a real, running game for "
                            "everyone to see. Our aim is for everything creative to come "
                            "from people, with AI only writing the code.\n\n"
                            "On the Contributors page, everyone who builds with us can "
                            "introduce themselves, with a link to their own portfolio. "
                            "Right now everyone works as a volunteer. Once our "
                            "public-benefit status is recognised and enough donations "
                            "come in, we can imagine supporting contributors as well.",
                        ),
                    ),
                    node(
                        "SpaceGameWindowPlugin",
                        title=L("KI und Menschen", "AI and people"),
                        text=L(
                            "Den Code schreiben wir mit KI und sichern ihn mit Tests ab. "
                            "Alle 3D-Modelle und Landschaften bauen Menschen, die "
                            "Geschichten schreibt die Community. KI-Stimmen hörst du nur "
                            "im Funk und bei Durchsagen.",
                            "We write the code with AI and back it up with tests. All 3D "
                            "models and landscapes are built by people, and the community "
                            "writes the stories. The only AI voices you'll hear are on "
                            "the radio and in announcements.",
                        ),
                    ),
                    node(
                        "SpaceGameWindowPlugin",
                        [
                            btn(
                                L("twitch.tv/monkeycab ↗", "twitch.tv/monkeycab ↗"),
                                "https://www.twitch.tv/monkeycab",
                            ),
                        ],
                        title=L("Live auf Twitch", "Live on Twitch"),
                        text=L("", "The streams are in German."),
                        items=L(
                            "Donnerstags, 18–21 Uhr: Rückblick auf die Woche, eure "
                            "Fragen und gemeinsames Spielen.\n"
                            "Samstags, 17–20 Uhr: Live-Workshop zur Technik hinter dem "
                            "Spiel. Komm einfach dazu und frag, was du wissen willst.",
                            "Thursdays, 18:00–21:00 German time: the week in review, "
                            "your questions and playing together.\n"
                            "Saturdays, 17:00–20:00 German time: a live workshop on the "
                            "tech behind the game. Drop in and ask whatever you like.",
                        ),
                    ),
                    node(
                        "SpaceGameWindowPlugin",
                        [
                            btn(
                                L("Unser Weg dorthin ↗", "Our road there (German) ↗"),
                                "https://monkey.cab/#weg",
                            ),
                        ],
                        title=L("Für immer kostenlos", "Free forever"),
                        text=L(
                            "Space Game soll für immer kostenlos bleiben. Deshalb "
                            "streben wir die Gemeinnützigkeit an: Das Spiel soll einer "
                            "gemeinnützigen Gesellschaft gehören, wenn das Finanzamt "
                            "zustimmt. Anerkannt ist sie noch nicht, Spenden nehmen wir "
                            "deshalb erst danach an.\n\n"
                            "Bis dahin trägt Christopher die laufenden Kosten selbst, "
                            "etwa den Server.",
                            "Space Game is meant to stay free forever. That's why we're "
                            "working towards public-benefit status under German law "
                            "(Gemeinnützigkeit): the game should belong to a "
                            "public-benefit company, if the tax office agrees. The "
                            "status hasn't been granted yet, so we'll only accept "
                            "donations once it has.\n\n"
                            "Until then, Christopher covers the running costs himself, "
                            "such as the server.",
                        ),
                    ),
                ],
            ),
            JOIN_CTA,
        ],
    },
)


# -- Download -----------------------------------------------------------------


def platform(key, title, description, filename, instructions, button_label):
    return node(
        "SpaceGameLauncherPlatformPlugin",
        [
            (
                "TextLinkPlugin",
                {
                    "name": L(f"{button_label.de} ↓", f"{button_label.en} ↓"),
                    "link": {
                        "external_link": L(
                            f"/launcher/{key}/?language=de",
                            f"/launcher/{key}/?language=en",
                        ),
                    },
                    "template": "default",
                    "link_type": "btn",
                    "link_context": "primary",
                    "link_size": "",
                    "target": "",
                },
                [],
            ),
        ],
        platform=key,
        title=title,
        description=description,
        download_url=f"{LAUNCHER_BASE}{filename}",
        filename=filename,
        instructions=instructions,
        native_button=True,
    )


MAC_INSTALL = L(
    "Der Launcher ist signiert. Beim ersten Start fragt dein Mac einmal nach.",
    "The launcher is signed. Your Mac asks once on first start.",
)

DOWNLOAD = PageSpec(
    key="download",
    lookup={"reverse_id": "download"},
    slug="download",
    title=L("Download", "Download"),
    menu_title=L("Download", "Download"),
    page_title=L("Download – Space Game", "Download – Space Game"),
    template="cms/download.html",
    placeholders={
        "download_header": [
            node(
                "SpaceGameDownloadHeaderPlugin",
                eyebrow=L("Download · Open Alpha", "Download · Open Alpha"),
                title=L("Launcher", "Launcher"),
                subtitle=L(
                    "Ein Launcher für alles: Er installiert das Spiel (etwa 9 GB) und "
                    "hält es danach von selbst aktuell. Dein Konto legst du direkt im "
                    "Launcher an.",
                    "One launcher for everything: it installs the game (about 9 GB) and "
                    "keeps it up to date on its own. You create your account right "
                    "inside the launcher.",
                ),
            ),
        ],
        "download_steps": [
            node(
                "SpaceGameDownloadStepsPlugin",
                [
                    node(
                        "SpaceGameDownloadStepPlugin",
                        title=L("Plattform wählen", "Pick your platform"),
                        description=L(
                            "Windows, Linux oder Mac",
                            "Windows, Linux or Mac",
                        ),
                    ),
                    node(
                        "SpaceGameDownloadStepPlugin",
                        title=L("Launcher starten", "Start the launcher"),
                        description=L(
                            "Konto direkt im Launcher anlegen",
                            "Create your account right there",
                        ),
                    ),
                    node(
                        "SpaceGameDownloadStepPlugin",
                        title=L("Spiel installieren", "Install the game"),
                        description=L(
                            "Etwa 9 GB, Updates kommen von selbst",
                            "About 9 GB, updates arrive on their own",
                        ),
                    ),
                ],
                title=L("So startest du", "How to get started"),
            ),
        ],
        "launcher": [
            node(
                "SpaceGameLauncherPlugin",
                [
                    platform(
                        "win",
                        L("Windows", "Windows"),
                        L("Installer (.exe)", "Installer (.exe)"),
                        "SpaceGameLauncher-Windows.exe",
                        L(
                            "Beim ersten Start fragt Windows eventuell nach. Klicke dann "
                            "auf „Weitere Informationen“ und „Trotzdem ausführen“. Ein "
                            "signierter Launcher kommt mit einem der nächsten Updates.",
                            "Windows may ask for confirmation on first start. Click "
                            "“More info”, then “Run anyway”. A signed launcher is coming "
                            "with one of the next updates.",
                        ),
                        L("Herunterladen · Windows", "Download · Windows"),
                    ),
                    platform(
                        "linux",
                        L("Linux", "Linux"),
                        L("Archiv (.tar.gz)", "Archive (.tar.gz)"),
                        "SpaceGameLauncher-Linux.tar.gz",
                        L(
                            "Archiv entpacken und ./SpaceGameLauncher/SpaceGameLauncher "
                            "starten.",
                            "Unpack the archive and run "
                            "./SpaceGameLauncher/SpaceGameLauncher.",
                        ),
                        L("Herunterladen · Linux", "Download · Linux"),
                    ),
                    platform(
                        "mac-arm",
                        L("Mac · Apple Silicon", "Mac · Apple Silicon"),
                        L(
                            "Macs mit M-Chip (.zip)",
                            "Macs with an M-series chip (.zip)",
                        ),
                        "SpaceGameLauncher-Mac-AppleSilicon.zip",
                        MAC_INSTALL,
                        L(
                            "Herunterladen · Mac · Apple Silicon",
                            "Download · Mac · Apple Silicon",
                        ),
                    ),
                    platform(
                        "mac-intel",
                        L("Mac · Intel", "Mac · Intel"),
                        L(
                            "Macs mit Intel-Chip (.zip)",
                            "Macs with an Intel chip (.zip)",
                        ),
                        "SpaceGameLauncher-Mac-Intel.zip",
                        MAC_INSTALL,
                        L("Herunterladen · Mac · Intel", "Download · Mac · Intel"),
                    ),
                ],
                title=L("Plattform wählen", "Choose your platform"),
                platform_label=L("Betriebssystem", "Operating system"),
                file_label=L("Datei", "File"),
                size_label=L("Größe", "Size"),
                version_label=L("Version", "Version"),
                checksum_label=L("SHA-256", "SHA-256"),
                download_label=L("Herunterladen", "Download"),
                install_label=L("Installation", "Installation"),
            ),
        ],
        "download_sidebar": [
            node(
                "SpaceGameDownloadInfoPlugin",
                [btn(L("Zum Discord", "Join the Discord"), DISCORD)],
                title=L("Discord? Freiwillig.", "Discord? Optional."),
                description=L(
                    "Zum Spielen brauchst du keinen Discord. Dort kommen Neuigkeiten "
                    "aber zuerst an, und dort hören wir zu.",
                    "You don't need Discord to play. But that's where news arrives "
                    "first, and where we listen.",
                ),
                items=L(
                    "Fehler melden, Ideen loswerden\nUpdates als Erstes mitbekommen\n"
                    "Mit uns und der Community reden",
                    "Report bugs, share ideas\nHear about updates first\n"
                    "Talk to us and the community",
                ),
            ),
            node(
                "SpaceGameDownloadInfoPlugin",
                [
                    btn(L("Systemanforderungen", "System requirements"), "/faq/"),
                    btn(
                        L(
                            "Anleitung und Prüfsummen ↗",
                            "Guide and checksums (German) ↗",
                        ),
                        "https://spacegame.monkey.cab/download/",
                    ),
                ],
                title=L("Läuft es bei dir?", "Will it run?"),
                description=L(
                    "Du brauchst eine eigene Grafikkarte, etwa ab Nvidia RTX 2080. Alles "
                    "Weitere steht bei den Systemanforderungen.",
                    "You'll need a dedicated graphics card, around Nvidia RTX 2080 or "
                    "better. The details are in the system requirements.",
                ),
            ),
            node(
                "SpaceGameDownloadInfoPlugin",
                [btn(L("Zur Roadmap", "See the roadmap"), "/roadmap/")],
                title=L("Staffeln und Resets", "Seasons and resets"),
                description=L(
                    "Staffel 1 läuft bis zum 6. Dezember. Am 17. Dezember soll mit dem "
                    "Weihnachts-Update Staffel 2 starten: Neustart für alle, dazu "
                    "überarbeitetes Balancing.",
                    "Season 1 runs until 6 December. Season 2 is set to start on 17 "
                    "December with the Christmas update: a fresh start for everyone, "
                    "plus reworked balancing.",
                ),
                items=L(
                    "Resets gibt es nur bei großen Updates\n"
                    "Wir kündigen sie mindestens 14 Tage vorher an\n"
                    "Mit Version 1.0 kommt der letzte",
                    "Resets only come with major updates\n"
                    "We announce them at least 14 days ahead\n"
                    "The last one comes with version 1.0",
                ),
            ),
        ],
    },
)


# -- System & FAQ -------------------------------------------------------------


def requirement(title, minimum, recommended):
    return node(
        "SpaceGameRequirementPlugin",
        title=title,
        minimum=minimum,
        recommended=recommended,
    )


def faq_item(question, answer, initially_open=False):
    return node(
        "SpaceGameFAQItemPlugin",
        question=question,
        answer=answer,
        initially_open=initially_open,
    )


FAQ = PageSpec(
    key="faq",
    lookup={"reverse_id": "faq"},
    slug="faq",
    title=L("System & FAQ", "System & FAQ"),
    menu_title=L("System & FAQ", "System & FAQ"),
    page_title=L("System & FAQ – Space Game", "System & FAQ – Space Game"),
    template="cms/faq.html",
    placeholders={
        "support_header": [
            node(
                "SpaceGameSupportHeaderPlugin",
                eyebrow=L("Support", "Support"),
                title=L("System & FAQ", "System & FAQ"),
                subtitle=L(
                    "Was dein Rechner können sollte, und Antworten auf die Fragen, die "
                    "uns am häufigsten erreichen.",
                    "What your computer needs, and answers to the questions we get "
                    "asked most.",
                ),
            ),
        ],
        "system_requirements": [
            node(
                "SpaceGameRequirementsPlugin",
                [
                    requirement(
                        L("Betriebssystem", "Operating system"),
                        L("Windows, Linux oder macOS", "Windows, Linux or macOS"),
                        L(
                            "Mac mit Apple Silicon und mit Intel-Chip",
                            "Mac on Apple Silicon and Intel",
                        ),
                    ),
                    requirement(
                        L("Grafikkarte", "Graphics card"),
                        L(
                            "Eigene Grafikkarte, etwa ab Nvidia RTX 2080",
                            "Dedicated card, around Nvidia RTX 2080 or better",
                        ),
                        L(
                            "Eine integrierte Grafik reicht nicht",
                            "Integrated graphics won't do",
                        ),
                    ),
                    requirement(
                        L("Speicherplatz", "Storage"),
                        L("Etwa 9 GB", "About 9 GB"),
                        L(
                            "Der Launcher installiert das Spiel und hält es aktuell",
                            "The launcher installs the game and keeps it up to date",
                        ),
                    ),
                    requirement(
                        L("Internet", "Internet"),
                        L("Dauerhafte Verbindung", "Permanent connection"),
                        L(
                            "Space Game ist ein Online-Spiel",
                            "Space Game is an online game",
                        ),
                    ),
                    requirement(
                        L("Steuerung", "Controls"),
                        L("Maus und Tastatur", "Mouse and keyboard"),
                        L(
                            "Dein Schiff steuerst du wie einen MMO-Charakter",
                            "You steer your ship like an MMO character",
                        ),
                    ),
                    requirement(
                        L("Sprachen", "Languages"),
                        L("Deutsch, Englisch, Französisch", "German, English, French"),
                        L("Im Spiel und im Launcher", "In the game and the launcher"),
                    ),
                ],
                title=L("Systemanforderungen", "System requirements"),
                component_label=L("Komponente", "Component"),
                minimum_label=L("Was du brauchst", "What you need"),
                recommended_label=L("Gut zu wissen", "Good to know"),
                note=L(
                    "Open Alpha: Die Anforderungen können sich bis zum Release noch "
                    "ändern.",
                    "Open Alpha: requirements may still change before release.",
                ),
            ),
        ],
        "faq": [
            node(
                "SpaceGameFAQPlugin",
                [
                    faq_item(
                        L(
                            "Brauche ich ein Discord-Konto für den Download?",
                            "Do I need a Discord account to download?",
                        ),
                        L(
                            "Nein. Den Launcher lädst du ohne Anmeldung herunter, dein "
                            "Spielkonto legst du danach im Launcher an. Discord ist "
                            "freiwillig, Neuigkeiten gibt es dort aber zuerst.",
                            "No. You download the launcher without signing in, then "
                            "create your game account inside the launcher. Discord is "
                            "optional, but news lands there first.",
                        ),
                        initially_open=True,
                    ),
                    faq_item(
                        L(
                            "Gibt es eine Version für macOS?",
                            "Is there a macOS version?",
                        ),
                        L(
                            "Ja, für Macs mit Apple Silicon und für Macs mit Intel-Chip. "
                            "Der Launcher ist signiert, beim ersten Start fragt dein Mac "
                            "einmal nach.",
                            "Yes, for Macs with Apple Silicon and for Macs with an Intel "
                            "chip. The launcher is signed; your Mac asks once on first "
                            "start.",
                        ),
                    ),
                    faq_item(
                        L(
                            "Wie installiere ich den Launcher unter Linux?",
                            "How do I install the launcher on Linux?",
                        ),
                        L(
                            "Archiv herunterladen, entpacken und "
                            "./SpaceGameLauncher/SpaceGameLauncher starten. Alles "
                            "Weitere übernimmt der Launcher.",
                            "Download the archive, unpack it and run "
                            "./SpaceGameLauncher/SpaceGameLauncher. The launcher takes "
                            "care of the rest.",
                        ),
                    ),
                    faq_item(
                        L(
                            "Bleibt mein Spielstand bei Updates erhalten?",
                            "Will my progress survive updates?",
                        ),
                        L(
                            "Bei normalen Updates ja. Zurückgesetzt wird nur bei großen "
                            "Updates, und das kündigen wir mindestens 14 Tage vorher an. "
                            "Mit Version 1.0 kommt der letzte Reset, danach keiner mehr.",
                            "With regular updates, yes. Resets only happen with major "
                            "updates, and we announce them at least 14 days in advance. "
                            "The last reset comes with version 1.0, and then never again.",
                        ),
                    ),
                    faq_item(
                        L("Wo melde ich Fehler?", "Where do I report bugs?"),
                        L(
                            "In unserem Discord. Eure Bug-Reports kommen bei uns gerade "
                            "zuerst dran.",
                            "On our Discord. Right now, your bug reports come first.",
                        ),
                    ),
                ],
                title=L("Häufige Fragen", "Frequently asked questions"),
                single_open=True,
            ),
        ],
    },
)


# -- Roadmap (new page) -------------------------------------------------------

CREWS = (
    ("#8be0ec", L("Brücke", "The Bridge"), L("Kurs des Spiels", "The game's course")),
    (
        "#62f568",
        L("Werft", "Shipyard"),
        L("Modelle, Schiffe, Stationen", "Models, ships, stations"),
    ),
    (
        "#ff8a3d",
        L("Maschinenraum", "Engineering"),
        L("Code und Mechaniken", "Code and mechanics"),
    ),
    (
        "#598cff",
        L("Optik", "Optics"),
        L("Effekte und Animationen", "Effects and animations"),
    ),
    (
        "#cd7aff",
        L("Kartografie", "Cartography"),
        L("Systeme und Orte", "Systems and places"),
    ),
    ("#fde868", L("Navigation", "Navigators"), L("Lore und Texte", "Lore and texts")),
    (
        "#5eb5ff",
        L("Funk", "Comms"),
        L("Übersetzung und Community", "Translation and community"),
    ),
    (
        "#3fc9a5",
        L("Klang", "Sound Deck"),
        L("Sound-FX und Musik", "Sound effects and music"),
    ),
    (
        "#d6b07a",
        L("Kontor", "Quartermasters"),
        L("Balancing und Wirtschaft", "Balancing and economy"),
    ),
    (
        "#ff7eb6",
        L("Sicherheit", "Security"),
        L(
            "Server und Spiel von außen prüfen",
            "Testing the server and game from outside",
        ),
    ),
)
CREW_INTRO = L(
    "Wer mitbaut, gehört zu einem Team an Bord. Wer als Erster einen neuen Weg "
    "ausprobiert, gehört zur Vorhut.",
    "Everyone who builds with us joins a crew on board. Those who try a new path "
    "first join the Vanguard.",
)


def crews():
    return [
        node("SpaceGameCrewPlugin", name=name, task=task, color=color)
        for color, name, task in CREWS
    ]


def step(color, phase, title, items, state="", anchor="", more=None):
    config = {
        "color": color,
        "phase": phase,
        "title": title,
        "items": items,
        "state": state,
        "anchor": anchor,
    }
    if more:
        config["more_text"], config["more_url"] = more
    return ("SpaceGameRoadmapStepPlugin", config, [])


def lines(de, en):
    return L("\n".join(de), "\n".join(en))


ROADMAP = PageSpec(
    key="roadmap",
    lookup={"reverse_id": "roadmap"},
    slug="roadmap",
    title=L("Roadmap", "Roadmap"),
    menu_title=L("Roadmap", "Roadmap"),
    page_title=L("Roadmap – Space Game", "Roadmap – Space Game"),
    placeholders={
        "hero": [
            node(
                "SpaceGameHeroPlugin",
                eyebrow=L("Roadmap", "Roadmap"),
                title=L("Der Kurs", "The course"),
                description=L(
                    "Wohin die Reise geht, in acht Schritten.",
                    "Where the journey goes, in eight steps.",
                ),
                note=L(
                    "Open Alpha · Staffel 1 · 4 Sternsysteme · Free-to-Play",
                    "Open Alpha · Season 1 · 4 star systems · Free to play",
                ),
                image=Img("roadmap-kopf-2560.webp"),
                image_alt=L("", ""),
            ),
        ],
        "content": [
            node(
                "SpaceGameRoadmapPlugin",
                [
                    node(
                        "SpaceGameRoadmapCrewPlugin",
                        crews(),
                        title=L("Die Crew", "The crew"),
                        text=CREW_INTRO,
                        color="#62f568",
                    ),
                    node(
                        "SpaceGameRoadmapTilePlugin",
                        eyebrow=L("Mitbauen", "Build with us"),
                        title=L("Die Crew", "The crew"),
                        text=L(
                            "Wer in welcher Abteilung mitbaut.",
                            "Who builds in which department.",
                        ),
                        url=f"{TEST_ROADMAP}crew/",
                        color="#62f568",
                        icon="crew",
                        funnel_from_crew=True,
                    ),
                    node(
                        "SpaceGameRoadmapTilePlugin",
                        eyebrow=L("Jetzt · bis Weihnachten", "Now · until Christmas"),
                        title=L("Weihnachts-Board", "Christmas board"),
                        text=L(
                            "Die Details zum Weihnachts-Update: alle Pakete und wie weit "
                            "sie sind.",
                            "The details of the Christmas update: every package and how "
                            "far along it is. In German for now.",
                        ),
                        url=f"{TEST_ROADMAP}board/",
                        color="#598cff",
                        icon="board",
                        funnel_to_step="weihnachten",
                    ),
                    node(
                        "SpaceGameRoadmapTilePlugin",
                        eyebrow=L("Für Einsteiger", "For beginners"),
                        title=L("Mitbauen mit Git", "Building with Git"),
                        text=L(
                            "So kommt deine Arbeit ins Spiel, Schritt für Schritt mit "
                            "Bildern: Zweig, Commit, Pull Request.",
                            "How your work gets into the game, step by step with "
                            "pictures: branch, commit, pull request. In German for now.",
                        ),
                        url=f"{TEST_ROADMAP}anleitung/",
                        color="#ffb454",
                        icon="git",
                    ),
                    step(
                        "#50f883",
                        L("Erledigt", "Done"),
                        L("Alpha gestartet", "Alpha launched"),
                        lines(
                            [
                                "4 Sternsysteme, verbunden über Sternentore",
                                "Bergbau, Schrott, Kampf und Agrarkolonie",
                                "Markt, Flotten und Chat",
                                "Konten und Launcher mit Updates",
                                "Spiel und Launcher auf Englisch und Französisch, "
                                "Mac-Version signiert",
                            ],
                            [
                                "4 star systems linked by stargates",
                                "Mining, salvage, combat and an agri colony",
                                "Market, fleets and chat",
                                "Accounts and a launcher with updates",
                                "Game and launcher in English and French, Mac version "
                                "signed",
                            ],
                        ),
                        state="done",
                    ),
                    step(
                        "#8be0ec",
                        L("Jetzt", "Now"),
                        L("Staffel 1", "Season 1"),
                        lines(
                            [
                                "Eure Bug-Reports zuerst",
                                "Regelmäßige Updates",
                                "Signierte Updates für Windows sind beantragt",
                                "Staffel 1 endet am 6. Dezember",
                            ],
                            [
                                "Your bug reports first",
                                "Regular updates",
                                "Signed updates for Windows are being applied for",
                                "Season 1 ends on December 6",
                            ],
                        ),
                        state="now",
                    ),
                    step(
                        "#598cff",
                        L("Bis 17. Dezember · sportlich", "By December 17 · ambitious"),
                        L("Weihnachts-Update", "Christmas update"),
                        lines(
                            [
                                "Lesezeichen und Favoriten: eigene Warp-Punkte statt "
                                "Kisten",
                                "Kisten im All verschwinden nach einiger Zeit",
                                "Weihnachts-Event mit Geschenken",
                                "Grafikoptimierungen",
                                "Weitere Sprachen mit euch",
                                "Neue Schiffe: mindestens eines, und ihr stimmt über ihre "
                                "Rolle ab",
                                "Staffel 2: Neustart für alle mit überarbeitetem "
                                "Balancing, am 17.12.",
                                "Ein zweiter Weg ins Zentrum: ob schon zu Weihnachten, "
                                "sagen wir am 14.12.",
                            ],
                            [
                                "Bookmarks and favorites: your own warp points instead of "
                                "crates",
                                "Crates in space disappear after a while",
                                "Christmas event with gifts",
                                "Graphics optimizations",
                                "More languages with your help",
                                "New ships: at least one, and you vote on their role",
                                "Season 2: a fresh start for all with reworked "
                                "balancing, on Dec 17",
                                "A second way to the center: whether by Christmas, we'll "
                                "say on Dec 14",
                            ],
                        ),
                        state="now",
                        anchor="weihnachten",
                        more=(
                            L(
                                "Alle Details im Weihnachts-Board",
                                "All details on the Christmas board",
                            ),
                            f"{TEST_ROADMAP}board/",
                        ),
                    ),
                    step(
                        "#62f568",
                        L("Als Nächstes", "Up next"),
                        L("Werkstatt: Mitbauen", "Workshop: Build with us"),
                        lines(
                            [
                                "Mitmach-Liste, dann Schritt für Schritt auf Einladung",
                                "Erste Modelle aus der Community, abgenommen im Showroom",
                                "Inhalte und Werkzeuge werden offen, der Server bleibt "
                                "bei uns",
                                "In Teams an Bord: Werft, Funk, Navigation, Klang und mehr",
                            ],
                            [
                                "Sign-up list, then step by step by invitation",
                                "First community models, approved in the showroom",
                                "Content and tools become open; the server stays with us",
                                "In crews on board: Shipyard, Comms, Navigators, Sound "
                                "Deck and more",
                            ],
                        ),
                    ),
                    step(
                        "#d6b07a",
                        L("Danach", "After that"),
                        L("Biome", "Biomes"),
                        lines(
                            [
                                "Gemeinsam festlegen, Entscheidung im Stream",
                                "Jedes Biom fühlt sich anders an",
                                "Systeme ausbauen, auch mit euren Ideen",
                                "Kauf- und Verkaufsaufträge, Munition, Märzbach",
                            ],
                            [
                                "Defined together, decided on stream",
                                "Every biome feels different",
                                "Building out systems, with your ideas too",
                                "Buy and sell orders, ammo, the Märzbach",
                            ],
                        ),
                    ),
                    step(
                        "#cd7aff",
                        L("Später", "Later"),
                        L("Größeres Universum", "A bigger universe"),
                        lines(
                            [
                                "Transitsysteme zwischen den Biomen",
                                "Neue Stationen aus Bauteilen",
                                "Siedlungen im Fels",
                                "Eigene Experimentier-Bereiche für eure Ideen",
                            ],
                            [
                                "Transit systems between the biomes",
                                "New stations built from parts",
                                "Settlements carved into rock",
                                "Experiment zones for your own ideas",
                            ],
                        ),
                    ),
                    step(
                        "#5eb5ff",
                        L("Beta", "Beta"),
                        L("Steam", "Steam"),
                        lines(
                            [
                                "Shopseite zum Vormerken",
                                "Tests über Steam",
                                "Ein guter Einstieg für Neue",
                                "Early Access, weiter Free-to-Play",
                            ],
                            [
                                "Store page to wishlist",
                                "Tests through Steam",
                                "A good start for new players",
                                "Early Access, still free to play",
                            ],
                        ),
                    ),
                    step(
                        "#fde868",
                        L("Version 1.0", "Version 1.0"),
                        L("Release", "Release"),
                        lines(
                            [
                                "Questreihen und Tutorials",
                                "Charakter-Designer und eigene Wohnstation",
                                "Letzter Reset, danach keiner mehr",
                                "Free-to-Play. Für immer.",
                            ],
                            [
                                "Quest lines and tutorials",
                                "Character designer and your own home station",
                                "Last reset, then never again",
                                "Free to play. Forever.",
                            ],
                        ),
                    ),
                    node(
                        "SpaceGameRoadmapInfoPlugin",
                        title=L("Termine", "Dates"),
                        text=L(
                            "Ein Ziel mit Datum, den 17. Dezember: Über die Feiertage "
                            "haben viele Zeit für ein neues Spiel. Für alles danach ist "
                            "es zu früh für seriöse Aussagen: Es hängt daran, wie viele "
                            "mitmachen und wie es mit den Ämtern läuft.",
                            "One goal with a date, December 17: over the holidays many "
                            "people have time for a new game. For everything after that "
                            "it's too early to say anything reliable: it depends on how "
                            "many people join in and how things go with the authorities.",
                        ),
                    ),
                    node(
                        "SpaceGameRoadmapInfoPlugin",
                        title=L("Dein Fortschritt", "Your progress"),
                        text=L(
                            "Reset nur zu großen Updates, mindestens 14 Tage vorher "
                            "angekündigt. Spätestens mit 1.0 der letzte.",
                            "Resets only with major updates, announced at least 14 days "
                            "ahead. The last one comes with 1.0 at the latest.",
                        ),
                    ),
                    node(
                        "SpaceGameRoadmapInfoPlugin",
                        title=L("Mitreden", "Have your say"),
                        text=L(
                            "Große Fragen: Vorschlag auf Discord, eine Woche Diskussion, "
                            "Entscheidung im Stream.",
                            "Big questions: a proposal on Discord, a week of discussion, "
                            "a decision on stream.",
                        ),
                    ),
                ],
                overview_label=L("Alles auf einen Blick", "Everything at a glance"),
                steps_label=L(
                    "Der Kurs in acht Schritten",
                    "The course in eight steps",
                ),
                band_image=Img("roadmap-bord-2560.webp"),
                band_alt=L("", ""),
                footnote=L(
                    "Stand der Entwicklung, kann sich ändern. Stand: 29.11.2026. Fragen "
                    "und Ideen gern auf unserem",
                    "Work in progress, may change. As of 29 November 2026. Questions and "
                    "ideas welcome on our",
                ),
                footnote_link_text=L("Discord", "Discord"),
                footnote_url=DISCORD,
            ),
        ],
    },
)


# -- Contributors -------------------------------------------------------------

CONTRIBUTORS = PageSpec(
    key="contributor",
    lookup={"application_namespace": "team"},
    slug="contributor",
    title=L("Mitwirkende", "Contributors"),
    menu_title=L("Mitwirkende", "Contributors"),
    page_title=L("Mitwirkende – Space Game", "Contributors – Space Game"),
    placeholders={
        "content": [
            node(
                "SpaceGameCrewListPlugin",
                crews(),
                eyebrow=L("Crews", "Crews"),
                title=L("Zehn Teams an Bord", "Ten crews on board"),
                intro=CREW_INTRO,
                anchor="crews",
            ),
            JOIN_CTA,
        ],
    },
)
# Heading of the team section on the contributor page (team app, not a plugin).
CONTRIBUTOR_SECTION_TITLE = L("Mitwirkende", "Contributors")


# -- Menu-only pages ----------------------------------------------------------

STORIES = PageSpec(
    key="stories",
    lookup={"reverse_id": "stories"},
    title=L("Logbuch", "Stories"),
    menu_title=L("Logbuch", "Logbook"),
)
PRESS = PageSpec(
    key="presse",
    lookup={"slug": "presse"},
    slug="presse",
    title=L("Presse", "Press"),
    menu_title=L("Presse", "Press"),
    template="cms/default.html",
    redirect="/stories/tag/presse/",
)

# Order of the main menu (and of the page tree).
MENU_ORDER = (
    "home",
    "about",
    "stories",
    "presse",
    "roadmap",
    "download",
    "faq",
    "contributor",
)
PAGES = (HOME, ABOUT, STORIES, PRESS, ROADMAP, DOWNLOAD, FAQ, CONTRIBUTORS)
