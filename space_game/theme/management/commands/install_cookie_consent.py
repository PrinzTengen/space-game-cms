"""Configure the Cookie Love banner with the cookies this website sets."""

from django.core.management.base import BaseCommand

from space_game.theme.cookies import install_cookie_consent


class Command(BaseCommand):
    help = "Create the active cookie consent configuration unless one exists."

    def handle(self, *args, **options):
        if install_cookie_consent():
            self.stdout.write(self.style.SUCCESS("Installed the cookie banner."))
        else:
            self.stdout.write("An active cookie banner configuration exists; kept it.")
