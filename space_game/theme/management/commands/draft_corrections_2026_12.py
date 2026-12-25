"""Prepare the corrections of 25.12.2026 as CMS drafts.

    python manage.py draft_corrections_2026_12 --username ADMIN

The command copies the published version of the download, FAQ and roadmap pages
and of the logbook posts, and corrects the copy. It never publishes. A page or
post that already has an open draft is skipped, so nobody's work is changed;
running the command twice is therefore safe. It edits single fields and leaves
everything else as it is on the site, and reports texts it did not find.
"""

from cms import api
from cms.models import PageContent
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction
from django.utils import translation
from django.utils.formats import date_format
from djangocms_stories.models import PostContent
from djangocms_versioning.constants import DRAFT
from djangocms_versioning.models import Version

from space_game.theme import content_corrections_2026_12 as content
from space_game.theme.content_2026_12 import btn

LANGUAGES = ("de", "en")


class Command(BaseCommand):
    help = "Prepare the corrections of 25.12.2026 as drafts, without publishing."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["username"]).first()
        if user is None:
            msg = f"User {options['username']!r} not found."
            raise CommandError(msg)
        pages = {
            "download": self.correct_download,
            "faq": self.correct_faq,
            "roadmap": self.correct_roadmap,
        }
        with transaction.atomic():
            for language in LANGUAGES:
                for key, correct in pages.items():
                    published = PageContent.objects.filter(
                        page__reverse_id=key,
                        language=language,
                    ).first()
                    self.draft(f"{key} [{language}]", published, user, correct)
                for slug, correct in self.posts():
                    published = PostContent.objects.filter(
                        slug=slug,
                        language=language,
                    ).first()
                    self.draft(f"{slug} [{language}]", published, user, correct)
        self.stdout.write(self.style.SUCCESS("Drafts ready. Nothing was published."))

    def warn(self, message):
        self.stdout.write(self.style.WARNING(f"  {message}"))

    def draft(self, name, published, user, correct):
        if published is None:
            self.warn(f"{name}: no published version, skipped")
            return
        grouper = "page" if isinstance(published, PageContent) else "post"
        open_drafts = type(published).admin_manager.filter(
            language=published.language,
            versions__state=DRAFT,
            **{grouper: getattr(published, grouper)},
        )
        if open_drafts.exists():
            self.warn(f"{name}: has an open draft, skipped")
            return
        self.name = name
        version = Version.objects.get_for_content(published)
        content_object = version.copy(user).content
        correct(content_object, content_object.language)
        self.stdout.write(f"  {name}: draft created")

    # -- plugins --------------------------------------------------------------

    @staticmethod
    def plugins(draft, plugin_type):
        return [
            plugin.get_plugin_instance()[0]
            for placeholder in draft.get_placeholders()
            for plugin in placeholder.get_plugins(draft.language)
            if plugin.plugin_type == plugin_type
        ]

    def update(self, instance, **config):
        instance.config.update(config)
        instance.save()

    def replace(self, instances, key, contains, value):
        """Set ``key`` wherever its text contains one of the given old phrases."""
        hits = [
            item
            for item in instances
            if any(phrase in str(item.config.get(key) or "") for phrase in contains)
        ]
        for item in hits:
            self.update(item, **{key: value})
        if not hits:
            self.warn(f"{self.name}: {contains[0]!r} not found in {key!r}")

    def add(self, placeholder, language, plugin_type, config, target=None):
        return api.add_plugin(
            placeholder,
            plugin_type,
            language,
            target=target,
            config=config,
        )

    def add_button(self, target, name, url, language, context="secondary"):
        plugin_type, config, _children = btn(name, url, context)
        self.add(target.placeholder, language, plugin_type, config, target=target)

    # -- pages ----------------------------------------------------------------

    def correct_download(self, draft, language):
        def text(value):
            return getattr(value, language)

        def card(slot, data):
            return self.add(
                draft.get_placeholders().get(slot=slot),
                language,
                "SpaceGameDownloadInfoPlugin",
                {key: text(value) for key, value in data.items()},
            )

        headers = self.plugins(draft, "SpaceGameDownloadHeaderPlugin")
        self.replace(headers, "subtitle", ["9 GB"], text(content.DOWNLOAD_SUBTITLE))
        guide = card("download_header", content.GUIDE_CARD)
        self.add_button(
            guide,
            text(content.GUIDE_BUTTON),
            content.GUIDE,
            language,
            context="primary",
        )
        steps = self.plugins(draft, "SpaceGameDownloadStepPlugin")
        self.replace(
            steps,
            "description",
            ["Konto direkt im Launcher", "Create your account right there"],
            text(content.STEP_ACCOUNT),
        )
        self.replace(steps, "description", ["9 GB"], text(content.STEP_SIZE))
        for launcher in self.plugins(draft, "SpaceGameLauncherPlugin"):
            self.update(launcher, checksum_label=text(content.CHECKSUM_LABEL))
        for platform in self.plugins(draft, "SpaceGameLauncherPlatformPlugin"):
            key = platform.config.get("platform", "").split("-")[0]
            if key in content.INSTALL:
                self.update(platform, instructions=text(content.INSTALL[key]))
        self.replace(
            self.plugins(draft, "SpaceGameDownloadInfoPlugin"),
            "description",
            ["RTX 2080"],
            text(content.GRAPHICS_CARD_INFO),
        )
        card("download_sidebar", content.CHECKSUM_CARD)

    def correct_faq(self, draft, language):
        def text(value):
            return getattr(value, language)

        rows = self.plugins(draft, "SpaceGameRequirementPlugin")
        minimum, recommended = content.STORAGE_ROW
        self.replace(
            [row for row in rows if "9 GB" in row.config.get("minimum", "")],
            "recommended",
            ["Launcher", "launcher"],
            text(recommended),
        )
        self.replace(rows, "minimum", ["9 GB"], text(minimum))
        self.replace(
            rows,
            "recommended",
            ["integrierte Grafik", "Integrated graphics"],
            text(content.GRAPHICS_ROW_HINT),
        )
        items = self.plugins(draft, "SpaceGameFAQItemPlugin")
        self.replace(
            items,
            "answer",
            ["Spielkonto legst du danach", "create your game account inside"],
            text(content.FAQ_DISCORD_ANSWER),
        )
        self.replace(
            items,
            "answer",
            ["Eure Bug-Reports", "your bug reports come first"],
            text(content.FAQ_BUGS_ANSWER),
        )
        groups = self.plugins(draft, "SpaceGameFAQPlugin")
        if not groups:
            self.warn(f"{self.name}: no FAQ plugin, new questions not added")
            return
        for question, answer, button in content.NEW_FAQ_ITEMS:
            item = self.add(
                groups[0].placeholder,
                language,
                "SpaceGameFAQItemPlugin",
                {
                    "question": text(question),
                    "answer": text(answer),
                    "initially_open": False,
                },
                target=groups[0],
            )
            if button:
                self.add_button(item, text(button[0]), button[1], language)

    def correct_roadmap(self, draft, language):
        def target(url):
            if not url.startswith(content.DEAD_ROADMAP):
                return url
            return content.ROADMAP_LINKS.get(url.removeprefix(content.DEAD_ROADMAP), "")

        for tile in self.plugins(draft, "SpaceGameRoadmapTilePlugin"):
            self.update(tile, url=target(tile.config.get("url") or ""))
        old, new = (getattr(value, language) for value in content.ROADMAP_SIGNED)
        for step in self.plugins(draft, "SpaceGameRoadmapStepPlugin"):
            url = step.config.get("more_url") or ""
            if url and not target(url):
                self.update(step, more_url="", more_text="")
            items = step.config.get("items") or ""
            if old in items:
                self.update(step, items=items.replace(old, new))

    # -- logbook --------------------------------------------------------------

    def posts(self):
        yield from ((slug, self.add_notice) for slug in content.HISTORICAL_POSTS)
        yield from ((slug, self.rewrite) for slug in content.REWRITTEN_POSTS)
        yield from ((slug, self.reword) for slug in content.WORDING_POSTS)

    def add_notice(self, draft, language):
        if getattr(content.NOTICE_MARK, language) in draft.post_text:
            return
        pattern = "j. F Y" if language == "de" else "j F Y"
        with translation.override(language):
            date = date_format(draft.post.date_published, pattern)
        notice = getattr(content.NOTICE, language).format(date=date)
        draft.post_text = notice + draft.post_text
        draft.save()

    def rewrite(self, draft, language):
        texts = content.REWRITTEN_POSTS[draft.slug]
        summary = getattr(texts["summary"], language)
        draft.title = getattr(texts["title"], language)
        draft.abstract = f"<p>{summary}</p>"
        draft.meta_description = summary
        draft.post_text = getattr(texts["post_text"], language)
        draft.save()

    def reword(self, draft, language):
        for old, new in content.WORDING_POSTS[draft.slug]:
            before, after = getattr(old, language), getattr(new, language)
            found = False
            for field in ("abstract", "meta_description", "post_text"):
                value = getattr(draft, field)
                if before in value:
                    setattr(draft, field, value.replace(before, after))
                    found = True
            if not found:
                self.warn(f"{self.name}: {before!r} not found")
        draft.save()
