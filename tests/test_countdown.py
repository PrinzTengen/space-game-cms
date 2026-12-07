"""Event countdown: phases, form, rendering in the hero and the install command."""

from datetime import datetime
from datetime import timedelta
from http import HTTPStatus

import pytest
from cms.api import add_plugin
from cms.models import PageContent
from cms.plugin_pool import plugin_pool
from django.core.management import call_command
from django.utils import timezone
from djangocms_versioning.constants import PUBLISHED
from djangocms_versioning.models import Version

from space_game.theme import countdown
from space_game.users.tests.factories import UserFactory

BERLIN = timezone.get_default_timezone()


def at(text):
    return timezone.make_aware(datetime.fromisoformat(text), BERLIN)


SCHEDULE = countdown.Schedule(
    starts_at=at("2026-12-17T19:45"),
    open_until=at("2026-12-17T20:30"),
    hide_at=at("2026-12-18T00:30"),
)


@pytest.mark.parametrize(
    ("moment", "phase"),
    [
        ("2026-12-07T12:00", "countdown"),
        ("2026-12-17T19:44:59", "countdown"),
        ("2026-12-17T19:45", "open"),
        ("2026-12-17T20:29", "open"),
        ("2026-12-17T20:30", "live"),
        ("2026-12-18T00:29", "live"),
        ("2026-12-18T00:30", "ended"),
    ],
)
def test_phases(moment, phase):
    assert SCHEDULE.phase(at(moment)) == phase


def test_optional_times():
    only_start = countdown.Schedule(starts_at=at("2026-12-17T19:45"))
    assert only_start.phase(at("2026-12-17T19:45")) == "live"
    assert only_start.phase(at("2027-06-01T00:00")) == "live"
    assert only_start.seconds_until_change(at("2026-12-17T20:00")) is None


def test_remaining_and_next_change():
    now = at("2026-12-07T18:44:30")
    assert SCHEDULE.remaining(now) == (10, 1, 0, 30)
    assert SCHEDULE.seconds_until_change(now) == int(
        timedelta(days=10, hours=1, seconds=30).total_seconds(),
    )
    assert SCHEDULE.seconds_until_change(at("2026-12-17T20:00")) == 30 * 60
    assert SCHEDULE.remaining(at("2026-12-17T21:00")) == (0, 0, 0, 0)


def test_times_are_berlin_wall_clock():
    # Winter time: 19:45 in Berlin is 18:45 UTC.
    assert (
        countdown.iso(countdown.parse("2026-12-17T19:45"))
        == "2026-12-17T19:45:00+01:00"
    )
    assert countdown.parse("not a date") is None
    assert countdown.parse("") is None


def form(**data):
    plugin = plugin_pool.get_plugin("SpaceGameCountdownPlugin")
    base = {"title": "Battle", "starts_at": "2026-12-17T19:45"}
    return plugin.form(data={**base, **data})


@pytest.mark.django_db
def test_form_stores_wall_clock_strings():
    f = form(open_until="2026-12-17T20:30", hide_at="2026-12-18T00:30")
    assert f.is_valid(), f.errors
    config = f.cleaned_data["config"]
    assert config["starts_at"] == "2026-12-17T19:45"
    assert config["hide_at"] == "2026-12-18T00:30"


@pytest.mark.django_db
def test_form_rejects_times_in_the_wrong_order():
    f = form(open_until="2026-12-17T19:00", hide_at="2026-12-17T18:00")
    assert not f.is_valid()
    assert "open_until" in f.errors
    assert "hide_at" in f.errors
    assert not form(starts_at="").is_valid()
    assert not form(link="javascript:alert(1)").is_valid()


@pytest.fixture
def site_user():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    return user


def home_hero(language="en"):
    home = PageContent.objects.get(page__is_home=True, language=language)
    placeholder = home.get_placeholders().get(slot="hero")
    hero = placeholder.get_plugins(language=language).get(
        plugin_type="SpaceGameHeroPlugin",
        parent=None,
    )
    return home, placeholder, hero


def publish_with_countdown(user, **config):
    home, _placeholder, _hero = home_hero()
    draft = Version.objects.get_for_content(home).copy(user)
    placeholder = draft.content.get_placeholders().get(slot="hero")
    hero = placeholder.get_plugins(language="en").get(
        plugin_type="SpaceGameHeroPlugin",
        parent=None,
    )
    add_plugin(
        placeholder,
        "SpaceGameCountdownPlugin",
        "en",
        target=hero,
        config={
            "title": "Battle for Luyten’s Star",
            "link": "https://twitch.example/",
            **config,
        },
    )
    draft.publish(user)


def iso_in(delta):
    return timezone.localtime(timezone.now() + delta).strftime(countdown.STORAGE_FORMAT)


@pytest.mark.django_db
def test_hero_renders_bar_and_box_before_the_heading(site_user, client):
    publish_with_countdown(
        site_user,
        eyebrow="PvE event",
        starts_at=iso_in(timedelta(days=3, hours=2)),
        details="Thu 17 Dec · warp open\nMedal for all",
        show_bar=True,
    )
    html = client.get("/").content.decode()
    assert html.count("data-sg-countdown") == 1
    assert 'data-phase="countdown"' in html
    assert 'class="sg-event-bar" href="https://twitch.example/" rel="noopener"' in html
    assert html.index("sg-countdown-box") < html.index("<h1>")
    assert '<span data-unit="days">03</span>' in html
    assert "Medal for all" in html
    # Links of the hero still render as buttons, the countdown not among them.
    buttons = html.split('class="sg-component-buttons"')[1].split("</div>")[0]
    assert "sg-countdown" not in buttons


@pytest.mark.django_db
def test_live_phase_and_ended_timer(site_user, client):
    publish_with_countdown(
        site_user,
        starts_at=iso_in(-timedelta(hours=1)),
        live_label="Live now",
        show_bar=False,
    )
    html = client.get("/").content.decode()
    assert 'data-phase="live"' in html
    assert 'class="sg-event-bar"' not in html

    home, _placeholder, _hero = home_hero()
    draft = Version.objects.get_for_content(home).copy(site_user)
    placeholder = draft.content.get_placeholders().get(slot="hero")
    plugin = (
        placeholder.get_plugins(language="en")
        .get(
            plugin_type="SpaceGameCountdownPlugin",
        )
        .get_plugin_instance()[0]
    )
    plugin.config.update(
        starts_at=iso_in(-timedelta(hours=3)),
        hide_at=iso_in(-timedelta(hours=1)),
    )
    plugin.save()
    draft.publish(site_user)
    assert "data-sg-countdown" not in client.get("/").content.decode()


@pytest.mark.django_db
def test_install_command_adds_the_event_once_per_language(
    site_user,
    client,
    monkeypatch,
):
    monkeypatch.setattr(countdown, "current_time", lambda: at("2026-12-07T12:00"))
    call_command("install_event_countdown", username=site_user.username)
    call_command("install_event_countdown", username=site_user.username)
    for language, title in (
        ("de", "Kampf um Luytens Stern"),
        ("en", "Battle for Luyten’s Star"),
    ):
        home, placeholder, hero = home_hero(language)
        assert Version.objects.get_for_content(home).state == PUBLISHED
        countdowns = placeholder.get_plugins(language=language).filter(
            plugin_type="SpaceGameCountdownPlugin",
        )
        assert countdowns.count() == 1
        child = countdowns.get().get_plugin_instance()[0]
        assert child.parent_id == hero.pk
        siblings = placeholder.get_plugins(language=language).filter(parent=hero)
        assert siblings.order_by("position").first().pk == child.pk
        assert child.config["title"] == title
        assert child.config["starts_at"] == "2026-12-17T19:45"
    response = client.get("/", HTTP_ACCEPT_LANGUAGE="de-DE,de;q=0.9")
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    assert "Kampf um Luytens Stern" in html
    assert 'data-starts-at="2026-12-17T19:45:00+01:00"' in html


@pytest.mark.django_db
def test_bar_of_the_home_hero_shows_on_every_other_page(site_user, client):
    publish_with_countdown(
        site_user,
        starts_at=iso_in(timedelta(days=2)),
        details="Thu 17 Dec · warp open",
        show_bar=True,
    )
    home = client.get("/").content.decode()
    assert "sg-site-event-bar" not in home
    assert home.count('class="sg-event-bar"') == 1

    for path in ("/download/", "/faq/", "/about/"):
        html = client.get(path).content.decode()
        assert html.count("sg-site-event-bar") == 1, path
        assert 'class="sg-event-bar" href="https://twitch.example/"' in html
        assert "Battle for Luyten’s Star" in html
        # Right under the navbar, before the main content.
        assert html.index("site-header") < html.index("sg-site-event-bar")
        assert html.index("sg-site-event-bar") < html.index('id="main-content"')


@pytest.mark.django_db
def test_no_bar_on_other_pages_without_bar_or_after_the_event(site_user, client):
    assert "sg-site-event-bar" not in client.get("/faq/").content.decode()

    publish_with_countdown(
        site_user,
        starts_at=iso_in(timedelta(days=2)),
        show_bar=False,
    )
    assert "sg-site-event-bar" not in client.get("/faq/").content.decode()

    publish_with_countdown(
        site_user,
        starts_at=iso_in(-timedelta(hours=3)),
        hide_at=iso_in(-timedelta(hours=1)),
        show_bar=True,
    )
    assert "sg-site-event-bar" not in client.get("/faq/").content.decode()
