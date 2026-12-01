"""Install editable public downloads without overwriting editorial drafts."""

from cms.models import PageContent
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction
from djangocms_versioning.models import Version

from space_game.theme.design import catalog
from space_game.theme.downloads import DOWNLOAD_PLUGIN_TYPES
from space_game.theme.downloads import add_default_download_plugins
from space_game.theme.downloads import add_missing_launcher_platforms
from space_game.theme.downloads import missing_launcher_platforms
from space_game.theme.install import unchanged_frontend_draft

# Former stock copy of the homepage hero note and CTA text. Exact matches are
# replaced with the current catalog copy; edited texts are never touched.
LEGACY_COPY = {
    "en": {
        "note": (
            "Pre-Alpha for Windows & Linux · Sign in with Discord",
            "Pre-Alpha for Windows & Linux · No account required",
        ),
        "description": (
            "Sign in with Discord and download the launcher for Windows or Linux.",
            "Download the launcher for Windows or Linux. No account required.",
        ),
    },
    "de": {
        "note": (
            "Pre-Alpha für Windows & Linux · Anmeldung über Discord",
            "Pre-Alpha für Windows & Linux · Kein Konto erforderlich",
        ),
        "description": (
            (
                "Melde dich mit Discord an und lade den Launcher "
                "für Windows oder Linux herunter."
            ),
            (
                "Lade den Launcher für Windows oder Linux herunter. "
                "Kein Konto erforderlich."
            ),
        ),
    },
}


class Command(BaseCommand):
    help = (
        "Install download plugins, optionally add missing launcher platforms and "
        "replace outdated stock homepage copy."
    )

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument(
            "--add-missing-platforms",
            action="store_true",
            help=(
                "Add launcher platforms (e.g. both Mac variants) that existing "
                "download pages lack, as a new published version per language."
            ),
        )

    @staticmethod
    def draft_for(content):
        return PageContent.admin_manager.filter(
            page=content.page,
            language=content.language,
            versions__state="draft",
        ).first()

    @staticmethod
    def editable_version(content, draft, user):
        return (
            Version.objects.get_for_content(draft)
            if draft
            else Version.objects.get_for_content(content).copy(user)
        )

    @transaction.atomic
    def handle(self, *args, **options):
        user = (
            get_user_model()
            .objects.filter(
                username=options["username"],
                is_active=True,
                is_superuser=True,
            )
            .first()
        )
        if user is None:
            msg = "Pass an existing active superuser with --username."
            raise CommandError(msg)
        changed = 0
        for content in PageContent.objects.filter(
            page__reverse_id="download",
            page__site_id=settings.SITE_ID,
        ):
            if content.placeholders.filter(
                cmsplugin__plugin_type__in=DOWNLOAD_PLUGIN_TYPES,
            ).exists():
                continue
            draft = self.draft_for(content)
            if draft and not unchanged_frontend_draft(content, draft):
                msg = f"Download ({content.language}) has an unpublished edited draft."
                raise CommandError(msg)
            version = self.editable_version(content, draft, user)
            add_default_download_plugins(version.content)
            version.publish(user)
            changed += 1
        if options["add_missing_platforms"]:
            self.add_platforms(user)
        self.update_home_copy(user)
        self.stdout.write(
            self.style.SUCCESS(
                f"Installed public download plugins on {changed} page(s).",
            ),
        )

    def add_platforms(self, user):
        for content in PageContent.objects.filter(
            page__reverse_id="download",
            page__site_id=settings.SITE_ID,
        ):
            if not any(missing_launcher_platforms(content)):
                continue
            draft = self.draft_for(content)
            if draft and not unchanged_frontend_draft(content, draft):
                self.stderr.write(
                    f"Preserved edited download draft ({content.language}); "
                    "add the missing launcher platforms manually.",
                )
                continue
            version = self.editable_version(content, draft, user)
            added = add_missing_launcher_platforms(version.content)
            version.publish(user)
            self.stdout.write(
                f"Added launcher platforms {', '.join(added)} ({content.language}).",
            )

    def update_home_copy(self, user):
        for content in PageContent.objects.filter(
            page__is_home=True,
            page__site_id=settings.SITE_ID,
        ):
            if not self.stock_copy_changes(content):
                continue
            draft = self.draft_for(content)
            if draft and not unchanged_frontend_draft(content, draft):
                self.stderr.write(
                    f"Preserved edited homepage draft ({content.language}); "
                    "update the outdated stock copy manually.",
                )
                continue
            version = self.editable_version(content, draft, user)
            for instance, field, replacement in self.stock_copy_changes(
                version.content,
            ):
                instance.config[field] = replacement
                instance.save()
            version.publish(user)

    @staticmethod
    def stock_copy_changes(content):
        legacy = LEGACY_COPY.get(content.language, {})
        strings = catalog()["strings"][content.language]["home"]
        changes = []
        for placeholder in content.placeholders.all():
            for plugin in placeholder.get_plugins().filter(
                plugin_type__in=["SpaceGameHeroPlugin", "SpaceGameCTAPlugin"],
            ):
                instance = plugin.get_plugin_instance()[0]
                field = (
                    "note"
                    if plugin.plugin_type == "SpaceGameHeroPlugin"
                    else "description"
                )
                if instance.config.get(field) in legacy.get(field, ()):
                    changes.append(
                        (
                            instance,
                            field,
                            strings["note" if field == "note" else "ctaText"],
                        ),
                    )
        return changes
