"""Put the countdown of the PvE event "Battle for Luyten's Star" into the home hero.

Like the other install commands it publishes a new version per language and
leaves edited, unpublished drafts alone. Homepages that already have a
countdown in their hero are skipped, so running it twice changes nothing.
Later events are set in the CMS: open the countdown in the hero and change
name, times and texts.
"""

from cms.api import add_plugin
from cms.models import PageContent
from cms.utils.placeholder import rescan_placeholders_for_obj
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction
from djangocms_versioning.constants import DRAFT
from djangocms_versioning.constants import PUBLISHED
from djangocms_versioning.models import Version

from space_game.theme.cms_components import COUNTDOWN_PLUGIN
from space_game.theme.install import unchanged_frontend_draft
from space_game.theme.layout import HERO_PLUGIN

TWITCH = "https://www.twitch.tv/monkeycab"
TIMES = {
    "starts_at": "2026-12-17T19:45",
    "open_until": "2026-12-17T20:30",
    "hide_at": "2026-12-18T00:30",
}
EVENT = {
    "de": {
        "eyebrow": "PvE-Event",
        "title": "Kampf um Luytens Stern",
        "details": "Do 17.12. · Warp offen 19:45–20:30\nMedaille für alle · live auf Twitch",
        "open_label": "Jetzt warpen",
        "open_text": "offen bis 20:30",
        "live_label": "Jetzt live",
        "live_text": "Neustart ins Weihnachts-Update",
    },
    "en": {
        "eyebrow": "PvE event",
        "title": "Battle for Luyten’s Star",
        "details": "Thu 17 Dec · warp open 7:45–8:30 pm CET\nMedal for all · live on Twitch",
        "open_label": "Warp in now",
        "open_text": "open until 8:30 pm",
        "live_label": "Live now",
        "live_text": "fresh start into the Christmas update",
    },
}


def event_config(language):
    return {
        **EVENT["de" if language.startswith("de") else "en"],
        **TIMES,
        "link": TWITCH,
        "show_bar": True,
    }


def add_countdown(content):
    """Add the event countdown as first child of the hero; False without a hero."""
    placeholder = content.get_placeholders().get(slot="hero")
    hero = (
        placeholder.get_plugins(language=content.language)
        .filter(
            plugin_type=HERO_PLUGIN,
            parent=None,
        )
        .first()
    )
    if hero is None:
        return False
    add_plugin(
        placeholder,
        COUNTDOWN_PLUGIN,
        content.language,
        target=hero,
        position="first-child",
        config=event_config(content.language),
    )
    return True


class Command(BaseCommand):
    help = "Add the countdown for the PvE event on 17 Dec 2026 to the home hero."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        user = (
            get_user_model()
            .objects.filter(
                username=options["username"],
                is_superuser=True,
                is_active=True,
            )
            .first()
        )
        if user is None:
            msg = "Pass an existing active superuser with --username."
            raise CommandError(msg)

        contents = PageContent.admin_manager.filter(
            page__is_home=True,
            page__site_id=settings.SITE_ID,
        )
        changed = 0
        for content in contents:
            version = Version.objects.get_for_content(content)
            if version.state != PUBLISHED:
                continue
            placeholder = rescan_placeholders_for_obj(content).get("hero")
            if placeholder is None:
                continue
            if (
                placeholder.get_plugins(language=content.language)
                .filter(
                    plugin_type=COUNTDOWN_PLUGIN,
                )
                .exists()
            ):
                continue
            draft = contents.filter(
                page=content.page,
                language=content.language,
                versions__state=DRAFT,
            ).first()
            if draft:
                rescan_placeholders_for_obj(draft)
                if not unchanged_frontend_draft(content, draft):
                    msg = (
                        f"Homepage ({content.language}) has an unpublished draft. "
                        "Add the Space Game Countdown to its hero and publish it."
                    )
                    raise CommandError(msg)
                new_version = Version.objects.get_for_content(draft)
            else:
                new_version = version.copy(user)
            if not add_countdown(new_version.content):
                msg = f"Homepage ({content.language}) has no Space Game Hero."
                raise CommandError(msg)
            new_version.publish(user)
            changed += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Installed the event countdown on {changed} homepage(s).",
            ),
        )
