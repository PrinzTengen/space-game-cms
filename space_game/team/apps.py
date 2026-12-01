from django.apps import AppConfig


class TeamConfig(AppConfig):
    name = "space_game.team"
    verbose_name = "Team"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from space_game.team import signals  # noqa: F401, PLC0415
