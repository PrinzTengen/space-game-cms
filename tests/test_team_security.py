"""Security hardening of the team bot API (findings of the security review)."""

import json
from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.cache import cache
from django.core.management import CommandError
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from space_game.control.models import AuditEvent
from space_game.team.models import BotApiKey
from space_game.team.models import Person
from space_game.team.models import TeamEvent
from space_game.team.tasks import prune_events
from space_game.users.tests.factories import UserFactory
from tests.test_team_api import ADMIN
from tests.test_team_api import BASE
from tests.test_team_api import MIRA
from tests.test_team_api import Bot
from tests.test_team_api import make_key
from tests.test_team_api import team  # noqa: F401 - fixture

PROFILE = {"display_name": "Mira", "responsibilities": ["game"]}


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    cache.clear()


@pytest.fixture
def bot(client, team):  # noqa: F811
    return Bot(client, make_key())


@pytest.mark.django_db
def test_key_is_refused_over_plain_http_when_https_is_required(bot, client, settings):
    settings.TEAM_API_REQUIRE_HTTPS = True
    response = bot("get", "/platforms", user=None)
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "https_required"
    secure = client.get(
        BASE + "/platforms",
        headers={"Authorization": f"Bearer {bot.raw}"},
        secure=True,
    )
    assert secure.status_code == HTTPStatus.OK


@pytest.mark.django_db
def test_oversized_and_malformed_bodies_are_rejected(bot, settings):
    settings.TEAM_API_MAX_BODY = 200
    response = bot("put", "/me", {**PROFILE, "bio_de": "x" * 400})
    assert response.status_code == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    assert response.json()["error"]["code"] == "too_large"

    settings.TEAM_API_MAX_BODY = 6 * 1024 * 1024
    deep = "[" * 5000 + "]" * 5000
    response = bot.client.put(
        BASE + "/me",
        data=deep,
        content_type="application/json",
        headers={
            "Authorization": f"Bearer {bot.raw}",
            "X-Discord-User-Id": MIRA[0],
            "X-Discord-User-Name": MIRA[1],
        },
    )
    assert response.status_code == HTTPStatus.BAD_REQUEST
    response = bot("put", "/me", {**PROFILE, "links": [1, None]})
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert {error["code"] for error in response.json()["errors"]} == {"invalid_item"}
    response = bot("put", "/me", {**PROFILE, "links": "Instagram @mira"})
    assert response.json()["error"]["code"] == "invalid_type"


@pytest.mark.django_db
def test_auto_approve_creates_live_profiles(bot, team):  # noqa: F811
    team.auto_approve = True
    team.save()
    response = bot("put", "/me", PROFILE)
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["status"] == "active"
    assert response.json()["review"]["kind"] is None


@pytest.mark.django_db
def test_approval_needs_the_version_the_admin_saw(bot):
    bot("put", "/me", PROFILE)
    claimed = bot("post", f"/people/{MIRA[0]}/claim", user=ADMIN)
    seen = claimed.headers["ETag"]
    assert claimed.json()["review"]["reviewing_by"]

    # The member changes the profile while the admin is looking at it.
    edited = bot("put", "/me", {"bio_de": "Plötzlich ganz anders."}).json()
    assert edited["review"]["reviewing_by"] is None  # the claim is gone

    stale = bot("post", f"/people/{MIRA[0]}/approve", user=ADMIN, **{"If-Match": seen})
    assert stale.status_code == HTTPStatus.PRECONDITION_FAILED
    assert Person.objects.get().status == Person.PENDING
    fresh = bot("get", f"/people/{MIRA[0]}").headers["ETag"]
    approved = bot(
        "post",
        f"/people/{MIRA[0]}/approve",
        user=ADMIN,
        **{"If-Match": fresh},
    )
    assert approved.json()["status"] == "active"


@pytest.mark.django_db
def test_member_names_are_decoded_and_cleaned(bot):
    encoded = "M%C3%BCller%E2%80%AE%20(Discord%201)"
    response = bot("put", "/me", PROFILE, user=(MIRA[0], encoded))
    assert response.json()["discord_name"] == "Müller (Discord 1)"
    audit = AuditEvent.objects.filter(source="bot", model="team.person").first()
    assert f"Discord {MIRA[0]}" in audit.client  # the real ID, not the name


@pytest.mark.django_db
def test_self_deletion_is_rate_limited_per_key(bot, settings):
    settings.TEAM_API_RATES = {**settings.TEAM_API_RATES, "self_delete": "1/hour"}
    bot("put", "/me", PROFILE)
    bot("put", "/me", PROFILE, user=ADMIN)
    assert bot("delete", "/me").status_code == HTTPStatus.NO_CONTENT
    response = bot("delete", "/me", user=ADMIN)
    assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
    assert Person.objects.filter(discord_id=ADMIN[0]).exists()


@pytest.mark.django_db
def test_events_forget_deleted_people_and_are_pruned(bot):
    bot("put", "/me", {**PROFILE, "bio_de": "Privater Text."})
    bot("delete", "/me")
    for event in TeamEvent.objects.all():
        assert "Privater Text." not in json.dumps(event.payload)
    old = TeamEvent.objects.first()
    TeamEvent.objects.filter(pk=old.pk).update(
        created=timezone.now() - timedelta(days=91),
    )
    assert prune_events() == 1
    assert not TeamEvent.objects.filter(pk=old.pk).exists()


@pytest.mark.django_db
def test_revoked_keys_never_work_again_with_their_old_secret(capsys, client):
    with pytest.raises(CommandError, match="--scopes"):
        call_command("create_bot_key", "no-scopes")
    call_command("create_bot_key", "bot", "--scopes", "team:self")
    old = capsys.readouterr().out.splitlines()[1]
    call_command("create_bot_key", "bot", "--revoke")
    call_command("create_bot_key", "bot", "--scopes", "team:self", "team:events")
    new = capsys.readouterr().out.splitlines()[-2]
    assert BotApiKey.authenticate(old) is None
    assert BotApiKey.authenticate(new).scopes == ["team:events", "team:self"]

    key = BotApiKey.objects.get(name="bot")
    key.active = False
    key.save()
    admin_user = UserFactory(is_superuser=True, is_staff=True)
    client.force_login(admin_user)
    response = client.post(
        reverse("admin:team_botapikey_change", args=[key.pk]),
        {"name": "bot", "scopes": ["team:self"], "active": "on"},
        follow=True,
    )
    shown = [str(message) for message in response.context["messages"]]
    assert any("sgk_" in message for message in shown)
    assert BotApiKey.authenticate(new) is None


@pytest.mark.django_db
def test_the_bot_in_the_docker_network_may_use_plain_http(bot, client, settings):
    settings.TEAM_API_REQUIRE_HTTPS = True
    settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, "django", "space-game.gg"]
    auth = {"Authorization": f"Bearer {bot.raw}"}
    internal = client.get(BASE + "/platforms", headers=auth, HTTP_HOST="django:5000")
    assert internal.status_code == HTTPStatus.OK

    # Through nginx/Traefik (X-Forwarded-For is always set) a forged Host does not help.
    proxied = client.get(
        BASE + "/platforms",
        headers={**auth, "X-Forwarded-For": "203.0.113.7"},
        HTTP_HOST="django",
    )
    assert proxied.json()["error"]["code"] == "https_required"
    public = client.get(BASE + "/platforms", headers=auth, HTTP_HOST="space-game.gg")
    assert public.json()["error"]["code"] == "https_required"

    settings.TEAM_API_INTERNAL_HOSTS = []
    closed = client.get(BASE + "/platforms", headers=auth, HTTP_HOST="django")
    assert closed.json()["error"]["code"] == "https_required"
