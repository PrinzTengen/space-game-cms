from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from space_game.team.models import TeamEvent


class Command(BaseCommand):
    help = "Delete team events older than --days (default 90)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=max(options["days"], 1))
        deleted, _ = TeamEvent.objects.filter(created__lt=cutoff).delete()
        self.stdout.write(self.style.SUCCESS(f"{deleted} event(s) deleted."))
