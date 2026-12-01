"""Create, rotate, revoke or list API keys of the Discord bot.

    manage.py create_bot_key discord-bot --scopes team:self team:admin team:events
    manage.py create_bot_key discord-bot --rotate
    manage.py create_bot_key discord-bot --revoke
    manage.py create_bot_key --list

The key is printed once; only its hash is stored.
"""

from django.core.management.base import BaseCommand
from django.core.management.base import CommandError

from space_game.team.models import BotApiKey

ALL_SCOPES = [scope for scope, _ in BotApiKey.SCOPES]


class Command(BaseCommand):
    help = "Create, rotate, revoke or list bot API keys."

    def add_arguments(self, parser):
        parser.add_argument("name", nargs="?")
        parser.add_argument("--scopes", nargs="+", choices=ALL_SCOPES)
        parser.add_argument("--rotate", action="store_true")
        parser.add_argument("--revoke", action="store_true")
        parser.add_argument("--list", action="store_true")

    def handle(self, *args, **options):
        if options["list"]:
            for key in BotApiKey.objects.order_by("name"):
                state = "active" if key.active else "revoked"
                self.stdout.write(
                    f"{key.name}: {state}, scopes {' '.join(key.scopes)}, "
                    f"last used {key.last_used_at or 'never'}",
                )
            return
        name = options["name"]
        if not name:
            msg = "Pass a key name or --list."
            raise CommandError(msg)
        key = BotApiKey.objects.filter(name=name).first()
        if options["revoke"]:
            if key is None:
                raise CommandError(f"No key named {name}.")  # noqa: EM102, TRY003
            key.active = False
            key.save()
            self.stdout.write(self.style.SUCCESS(f"Key {name} revoked."))
            return
        if key is not None and not options["rotate"] and not options["scopes"]:
            msg = f"Key {name} exists. Use --rotate for a new secret or --scopes."
            raise CommandError(msg)
        if key is None and not options["scopes"]:
            # One key with every scope is one leak away from full admin access.
            msg = "Pass --scopes for a new key, e.g. --scopes team:self team:events."
            raise CommandError(msg)
        key = key or BotApiKey(name=name)
        if options["scopes"]:
            key.scopes = sorted(set(options["scopes"]))
        # A revoked key never comes back with its old (maybe leaked) secret.
        renew = options["rotate"] or key.pk is None or not key.active
        raw = key.issue() if renew else None
        key.active = True
        key.save()
        if raw is None:
            self.stdout.write(self.style.SUCCESS(f"Scopes of {name}: {key.scopes}"))
            return
        self.stdout.write(self.style.SUCCESS(f"Key {name} ({' '.join(key.scopes)}):"))
        self.stdout.write(raw)
        self.stdout.write("Store it in the bot as CMS_API_KEY. It is not shown again.")
