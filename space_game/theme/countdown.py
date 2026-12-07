"""Event countdown: times entered in the CMS, phases and the words around the clock.

Editors type wall-clock times for Europe/Berlin (settings.TIME_ZONE) into
``datetime-local`` inputs. They are stored as ``YYYY-MM-DDTHH:MM`` in the
plugin config and rendered with their UTC offset, so the browser counts down
to the same instant for every visitor, whatever their own time zone.

Phases, in order:

``countdown``  before ``starts_at``: days, hours, minutes and seconds left.
``open``       from ``starts_at`` until ``open_until`` (skipped without it).
``live``       after that until ``hide_at`` (forever without it).
``ended``      from ``hide_at`` on: hidden for visitors, greyed out in the editor.
"""

from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

COUNTDOWN_PLUGIN = "SpaceGameCountdownPlugin"
STORAGE_FORMAT = "%Y-%m-%dT%H:%M"
PHASES = ("countdown", "open", "live", "ended")

# Words around the clock. The page language picks the set, like the rest of
# the editorial copy, which is entered per language in the CMS.
WORDS = {
    "de": {
        "day": "Tag",
        "days": "Tage",
        "hours": "Std",
        "minutes": "Min",
        "seconds": "Sek",
        "prefix": "noch",
        "ended": "Timer abgelaufen. Besucher sehen ihn nicht mehr.",
    },
    "en": {
        "day": "day",
        "days": "days",
        "hours": "hrs",
        "minutes": "min",
        "seconds": "sec",
        "prefix": "in",
        "ended": "Timer ended. Visitors no longer see it.",
    },
}


def words(language):
    return WORDS["de" if (language or "").startswith("de") else "en"]


def parse(value):
    """Stored wall-clock string -> aware datetime in TIME_ZONE, or None."""
    if not value:
        return None
    try:
        naive = datetime.strptime(value, STORAGE_FORMAT)  # noqa: DTZ007
    except TypeError, ValueError:
        return None
    return timezone.make_aware(naive, timezone.get_default_timezone())


class LocalDateTimeField(forms.DateTimeField):
    """A ``datetime-local`` input stored as a JSON-friendly wall-clock string."""

    widget = forms.DateTimeInput(
        attrs={"type": "datetime-local", "step": 60},
        format=STORAGE_FORMAT,
    )

    def __init__(self, **kwargs):
        kwargs.setdefault("help_text", _("Time in Germany (Europe/Berlin)."))
        super().__init__(**kwargs)

    def prepare_value(self, value):
        # Stored strings come back as initial data; show them unchanged.
        return value

    def clean(self, value):
        moment = super().clean(value)
        if moment is None:
            return ""
        return timezone.localtime(moment).strftime(STORAGE_FORMAT)


@dataclass(frozen=True)
class Schedule:
    starts_at: datetime
    open_until: datetime | None = None
    hide_at: datetime | None = None

    @classmethod
    def from_config(cls, config):
        starts_at = parse(config.get("starts_at"))
        if starts_at is None:
            return None
        return cls(
            starts_at=starts_at,
            open_until=parse(config.get("open_until")),
            hide_at=parse(config.get("hide_at")),
        )

    def boundaries(self):
        return [t for t in (self.starts_at, self.open_until, self.hide_at) if t]

    def phase(self, now=None):
        now = now or current_time()
        if self.hide_at and now >= self.hide_at:
            return "ended"
        if now < self.starts_at:
            return "countdown"
        if self.open_until and now < self.open_until:
            return "open"
        return "live"

    def seconds_until_change(self, now=None):
        """Seconds until the next phase starts, None when nothing changes anymore."""
        now = now or current_time()
        upcoming = [t for t in self.boundaries() if t > now]
        if not upcoming:
            return None
        return max(1, int((min(upcoming) - now) / timedelta(seconds=1)))

    def remaining(self, now=None):
        """Days, hours, minutes and seconds until ``starts_at`` (zeros afterwards)."""
        now = now or current_time()
        total = max(0, int((self.starts_at - now).total_seconds()))
        days, rest = divmod(total, 86400)
        hours, rest = divmod(rest, 3600)
        minutes, seconds = divmod(rest, 60)
        return days, hours, minutes, seconds


def bar_time(remaining, language):
    """The short form in the bar, e.g. "3 days 04:05:06" (same as the browser)."""
    days, hours, minutes, seconds = remaining
    clock = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    if not days:
        return clock
    w = words(language)
    return f"{days} {w['day'] if days == 1 else w['days']} {clock}"


def current_time():
    """The clock the plugin renders with; tests pin it to a fixed moment."""
    return timezone.now()


def iso(moment):
    return moment.isoformat() if moment else ""


def render_data(instance, *, edit_mode=False):
    """Everything the countdown templates need, or None without a valid start."""
    schedule = Schedule.from_config(instance.config)
    if schedule is None:
        return None
    remaining = schedule.remaining()
    return {
        "schedule": schedule,
        "phase": schedule.phase(),
        "remaining": remaining,
        "bar_time": bar_time(remaining, instance.language),
        "starts_at": iso(schedule.starts_at),
        "open_until": iso(schedule.open_until),
        "hide_at": iso(schedule.hide_at),
        "words": words(instance.language),
        "details": [
            line.strip()
            for line in (instance.config.get("details") or "").splitlines()
            if line.strip()
        ],
        "edit_mode": edit_mode,
    }


def home_bar(language):
    """The countdown whose bar the home hero shows, for the bar on other pages.

    Only the published home page counts, and only a countdown in its hero
    placeholder that has the bar switched on and has not ended yet.
    """
    # Imported here: models are not ready when the theme modules load.
    from cms.models import PageContent  # noqa: PLC0415
    from django.conf import settings  # noqa: PLC0415

    home = (
        PageContent.objects.filter(
            page__is_home=True,
            page__site_id=settings.SITE_ID,
            language=language,
        )
        .select_related("page")
        .first()
    )
    if home is None:
        return None
    placeholder = home.get_placeholders().filter(slot="hero").first()
    if placeholder is None:
        return None
    plugins = placeholder.get_plugins(language=language).filter(
        plugin_type=COUNTDOWN_PLUGIN,
    )
    for plugin in plugins.order_by("position"):
        instance = plugin.get_plugin_instance()[0]
        if instance is None or not instance.config.get("show_bar"):
            continue
        data = render_data(instance)
        if data and data["phase"] != "ended":
            return instance, data
    return None
