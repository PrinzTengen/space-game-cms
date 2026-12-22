"""Run the launcher checksum sync now instead of waiting for Celery beat."""

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError

from space_game.theme.launcher_sync import sync_all
from space_game.theme.models import LauncherArtifact


class Command(BaseCommand):
    help = "Update size and SHA-256 of the launcher files on the download server."

    def handle(self, *args, **options):
        results = sync_all()
        checksums = dict(LauncherArtifact.objects.values_list("url", "sha256"))
        for url, result in results.items():
            self.stdout.write(f"{result:<9} {checksums.get(url) or '-'} {url}")
        if {"failed", "busy"} & set(results.values()):
            msg = "Some launcher files were not checked (failed: see the log)."
            raise CommandError(msg)
