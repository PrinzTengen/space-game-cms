"""Bot API of the team page: keys, scopes, Discord user, errors, events."""

import io
import json
from http import HTTPStatus

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test.client import BOUNDARY
from django.test.client import MULTIPART_CONTENT
from django.test.client import encode_multipart
from django.urls import reverse
from PIL import Image as PILImage

from space_game.control.models import AuditEvent
from space_game.team import events as team_events
from space_game.team import images
from space_game.team.models import BotApiKey
from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import Responsibility
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamEvent
from space_game.team.models import TeamPage

BASE = "/api/v1/team"
MIRA = ("123456789012345678", "Mira")
ADMIN = ("223456789012345678", "Ada Admin")


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    cache.clear()


# The list migration 0003 seeds; tests that flush the database lose it.
RESPONSIBILITIES = [
    ("moderation", "Moderation", "Moderation"),
    ("web", "Webentwicklung", "Web Development"),
    ("game", "Spielentwicklung", "Game Development"),
    ("design", "Game Design", "Game Design"),
    ("community", "Community", "Community"),
    ("accessibility", "Barrierefreiheit", "Accessibility"),
]


@pytest.fixture
def team(db):
    for order, (key, de, en) in enumerate(RESPONSIBILITIES):
        Responsibility.objects.get_or_create(
            key=key,
            defaults={"label_de": de, "label_en": en, "order": order},
        )
    page = TeamPage.current()
    contributors = Section.objects.create(
        team_page=page,
        key="contributors",
        title_en="Contributors",
        order=10,
    )
    SectionRole.objects.create(section=contributors, key="member", label_en="Member")
    engineering = Section.objects.create(
        team_page=page,
        key="engineering",
        title_en="Engineering",
        order=0,
    )
    SectionRole.objects.create(section=engineering, key="lead", label_en="Team Lead")
    SectionRole.objects.create(
        section=engineering,
        key="member",
        label_en="Member",
        order=1,
    )
    page.default_section = contributors
    page.save()
    return page


def make_key(scopes=("team:self", "team:admin", "team:events"), name="bot"):
    key = BotApiKey(name=name, scopes=list(scopes))
    raw = key.issue()
    key.save()
    return raw


@pytest.fixture
def key(db):
    return make_key()


class Bot:
    def __init__(self, client, raw):
        self.client, self.raw = client, raw

    def __call__(self, method, path, data=None, *, user=MIRA, files=None, **headers):
        headers = {"Authorization": f"Bearer {self.raw}", **headers}
        if user:
            headers["X-Discord-User-Id"], headers["X-Discord-User-Name"] = user
        call = getattr(self.client, method)
        if files is not None and method == "post":
            return call(BASE + path, data={**(data or {}), **files}, headers=headers)
        if files is not None:
            return call(
                BASE + path,
                data=encode_multipart(BOUNDARY, {**(data or {}), **files}),
                content_type=MULTIPART_CONTENT,
                headers=headers,
            )
        if data is None:
            return call(BASE + path, headers=headers)
        return call(
            BASE + path,
            data=json.dumps(data),
            content_type="application/json",
            headers=headers,
        )


@pytest.fixture
def bot(client, key):
    return Bot(client, key)


def png(width=800, height=600, color=(200, 40, 40)):
    buffer = io.BytesIO()
    PILImage.new("RGB", (width, height), color).save(buffer, "PNG")
    buffer.seek(0)
    buffer.name = "avatar.png"
    return buffer


@pytest.mark.django_db
def test_keys_scopes_and_discord_user_are_checked(client, team):
    response = client.get(BASE + "/me")
    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.json()["error"]["message_de"]

    wrong = Bot(client, "sgk_000000000000_nope")
    assert wrong("get", "/me").status_code == HTTPStatus.UNAUTHORIZED

    events_only = Bot(client, make_key(["team:events"], name="feed"))
    response = events_only("get", "/me")
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "forbidden"
    assert events_only("get", "/events").status_code == HTTPStatus.OK

    raw = make_key(name="old")
    BotApiKey.objects.filter(name="old").update(active=False)
    assert Bot(client, raw)("get", "/platforms").status_code == HTTPStatus.UNAUTHORIZED

    bot = Bot(client, make_key(name="full"))
    response = bot("get", "/me", user=None)
    assert response.json()["error"]["code"] == "discord_user_missing"
    response = bot("get", "/me", user=("abc", "Mira"))
    assert response.json()["error"]["code"] == "discord_user_invalid"
    response = bot("get", "/me")
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["code"] == "profile_not_found"


@pytest.mark.django_db
def test_own_profile_lifecycle_with_review_and_audit(bot, team, client):
    response = bot(
        "put",
        "/me",
        {
            "display_name": "Mira Keller",
            "bio_de": "Baut Shader.",
            "responsibilities": ["game", "design"],
            "links": [
                {"text": "Instagram https://instagram.com/mira"},
                {"platform": "github", "value": "@mira"},
            ],
        },
    )
    assert response.status_code == HTTPStatus.CREATED, response.json()
    data = response.json()
    assert data["status"] == "pending"
    assert data["discord_id"] == MIRA[0]
    assert data["discord_name"] == "Mira"
    assert [link["url"] for link in data["links"]] == [
        "https://instagram.com/mira",
        "https://github.com/mira",
    ]
    assert data["memberships"][0]["section"] == "contributors"
    assert response.headers["ETag"] == data["etag"]

    event = TeamEvent.objects.get(type="person.created")
    assert event.actor_discord_id == MIRA[0]
    assert event.as_dict()["person"]["display_name"] == "Mira Keller"
    audit = AuditEvent.objects.filter(source="bot", model="team.person").first()
    assert audit.actor_name == f"Mira (Discord {MIRA[0]})"
    assert audit.client == f"Bot key: bot · Discord {MIRA[0]}"

    response = bot(
        "put",
        "/me",
        {"bio_en": "x" * 501, "links": ["Instagram @ok", "website javascript:x"]},
    )
    assert response.status_code == HTTPStatus.BAD_REQUEST
    errors = {error["field"]: error for error in response.json()["errors"]}
    assert errors["bio_en"]["code"] == "too_long"
    assert errors["links[1]"]["code"] == "insecure"
    assert errors["links[1]"]["message_de"] == "Nur https-Links sind erlaubt."
    assert bot("put", "/me", {"nickname": "x"}).json()["error"]["code"] == (
        "unknown_fields"
    )

    response = bot("post", "/people/" + MIRA[0] + "/reject", {"reason": "Bio fehlt"})
    assert response.json()["status"] == "rejected"
    assert response.json()["review_note"] == "Bio fehlt"
    response = bot("put", "/me", {"bio_en": "Builds shaders."})
    assert response.status_code == HTTPStatus.OK
    assert response.json()["status"] == "pending"
    assert TeamEvent.objects.filter(type="person.updated").last().payload["resubmitted"]

    response = bot(
        "post",
        "/people/" + MIRA[0] + "/approve",
        {"memberships": [{"section": "engineering", "role": "lead"}]},
        user=ADMIN,
    )
    assert response.status_code == HTTPStatus.OK
    assert response.json()["status"] == "active"
    assert response.json()["reviewed_by"].startswith(f"discord:{ADMIN[0]}")
    assert [m["section"] for m in response.json()["memberships"]] == ["engineering"]

    assert bot("delete", "/me").status_code == HTTPStatus.NO_CONTENT
    assert not Person.objects.exists()
    assert TeamEvent.objects.filter(type="person.deleted").exists()


@pytest.mark.django_db
def test_images_are_cropped_cleaned_and_replaceable(
    bot,
    team,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    bot("put", "/me", {"display_name": "Mira", "responsibilities": ["game"]})
    response = bot("put", "/me/image", {"source": "discord"}, files={"image": png()})
    assert response.status_code == HTTPStatus.OK, response.json()
    data = response.json()["image"]
    assert data["source"] == "discord"
    assert data["url"].endswith(".webp")
    person = Person.objects.get()
    first = person.image
    with first.file.open() as handle, PILImage.open(handle) as stored:
        assert stored.size == (images.PORTRAIT_SIZE, images.PORTRAIT_SIZE)
        assert stored.format == "WEBP"
    assert first.folder.name == "Team"

    with django_capture_on_commit_callbacks(execute=True):
        response = bot("put", "/me/image", {"source": "upload"}, files={"image": png()})
    assert response.json()["image"]["source"] == "upload"
    assert not type(first).objects.filter(pk=first.pk).exists()  # old one deleted

    bad = io.BytesIO(b"not an image")
    bad.name = "x.png"
    response = bot("put", "/me/image", files={"image": bad})
    assert response.json()["error"]["code"] == "image_invalid"
    response = bot("put", "/me/image", files={"image": png(20, 20)})
    assert response.json()["error"]["code"] == "image_dimensions"
    gif = io.BytesIO()
    PILImage.new("RGB", (100, 100)).save(gif, "GIF")
    gif.seek(0)
    gif.name = "x.gif"
    assert bot("put", "/me/image", files={"image": gif}).json()["error"]["code"] == (
        "image_format"
    )
    monkeypatch.setattr(images, "MAX_BYTES", 10)
    response = bot("put", "/me/image", files={"image": png()})
    assert response.json()["error"]["code"] == "image_too_large"
    assert bot("put", "/me/image", {"source": "web"}, files={"image": png()}).json()[
        "error"
    ]["code"] in {"image_source", "image_too_large"}

    response = bot("delete", "/me/image")
    assert response.json()["image"] == {"url": None, "source": "none"}


@pytest.mark.django_db
def test_admin_manages_people_and_memberships(bot, team):
    bot("put", "/me", {"display_name": "Mira", "responsibilities": ["game"]})
    created = bot("post", "/people", {"display_name": "Hand Made", "status": "active"})
    assert created.status_code == HTTPStatus.CREATED
    slug = created.json()["slug"]

    response = bot("get", "/people?status=pending")
    assert [p["display_name"] for p in response.json()["results"]] == ["Mira"]
    assert bot("get", "/people?q=hand").json()["count"] == 1

    response = bot(
        "post",
        f"/people/{MIRA[0]}/memberships",
        {"section": "engineering", "role": "member"},
        user=ADMIN,
    )
    sections = {m["section"]: m["role"] for m in response.json()["memberships"]}
    assert sections == {"contributors": "member", "engineering": "member"}
    response = bot("delete", f"/people/{MIRA[0]}/memberships/contributors", user=ADMIN)
    assert [m["section"] for m in response.json()["memberships"]] == ["engineering"]
    response = bot(
        "put",
        f"/people/{MIRA[0]}/memberships",
        [{"section": "engineering", "role": "nope"}],
        user=ADMIN,
    )
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert response.json()["error"]["code"] == "role_not_found"
    assert response.json()["error"]["field"] == "memberships[0]"

    person = bot("get", f"/people/{slug}")
    response = bot(
        "patch",
        f"/people/{slug}",
        {"responsibilities": ["moderation"]},
        user=ADMIN,
        **{"If-Match": '"stale"'},
    )
    assert response.status_code == HTTPStatus.PRECONDITION_FAILED
    response = bot(
        "patch",
        f"/people/{slug}",
        {"responsibilities": ["moderation"]},
        user=ADMIN,
        **{"If-Match": person.headers["ETag"]},
    )
    assert [r["key"] for r in response.json()["responsibilities"]] == ["moderation"]
    hidden = bot("post", f"/people/{slug}/hide", user=ADMIN)
    assert hidden.json().get("status") == "hidden", hidden.json()
    assert bot("post", f"/people/{slug}/restore", user=ADMIN).json()["status"] == (
        "active"
    )
    assert bot("post", f"/people/{slug}/restore", user=ADMIN).status_code == (
        HTTPStatus.CONFLICT
    )
    assert bot("get", "/people/unknown").status_code == HTTPStatus.NOT_FOUND
    assert bot("delete", f"/people/{slug}", user=ADMIN).status_code == (
        HTTPStatus.NO_CONTENT
    )
    response = bot("patch", f"/people/{MIRA[0]}", {"bio_de": "x"}, user=None)
    assert response.json()["error"]["code"] == "discord_user_missing"


@pytest.mark.django_db
def test_sections_and_roles(bot, team):
    response = bot(
        "post",
        "/sections",
        {"title_en": "Comms", "title_de": "Kommunikation"},
    )
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["key"] == "comms"
    assert [r["key"] for r in response.json()["roles"]] == ["member"]
    assert bot("post", "/sections", {"key": "comms"}).status_code == HTTPStatus.CONFLICT
    response = bot("post", "/sections", {"key": "Bad Key"})
    assert response.json()["error"]["code"] == "invalid_value"

    response = bot("post", "/sections/comms/roles", {"label_en": "Team Lead"})
    assert response.json()["key"] == "team-lead"
    response = bot("patch", "/sections/comms/roles/team-lead", {"order": 0})
    assert response.json()["order"] == 0
    response = bot("patch", "/sections/comms", {"layout": "featured", "visible": False})
    assert response.json()["layout"] == "featured"
    assert response.json()["visible"] is False
    assert bot("patch", "/sections/comms", {"layout": "x"}).status_code == (
        HTTPStatus.BAD_REQUEST
    )

    response = bot("post", "/sections/reorder", ["comms", "engineering"])
    assert response.json()["error"]["code"] == "invalid_order"
    order = ["comms", "engineering", "contributors"]
    response = bot("post", "/sections/reorder", {"order": order})
    assert response.status_code == HTTPStatus.OK
    assert [s["key"] for s in bot("get", "/sections").json()["results"]] == [
        "comms",
        "engineering",
        "contributors",
    ]

    response = bot("delete", "/sections/contributors")
    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["error"]["code"] == "default_section"
    person = Person.objects.create(display_name="Solo", status=Person.ACTIVE)
    Membership.objects.create(person=person, section=Section.objects.get(key="comms"))
    assert bot("delete", "/sections/comms/roles/member").status_code == (
        HTTPStatus.NO_CONTENT
    )
    assert bot("delete", "/sections/comms").status_code == HTTPStatus.NO_CONTENT
    assert person.memberships.get().section.key == "contributors"
    assert bot("get", "/sections/comms").status_code == HTTPStatus.NOT_FOUND
    assert set(
        TeamEvent.objects.values_list("type", flat=True),
    ) >= {"section.created", "section.updated", "section.reordered", "section.deleted"}


@pytest.mark.django_db
def test_page_settings_hero_image_and_preview(bot, team):
    page = bot("get", "/page")
    assert page.json()["default_section"] == "contributors"
    response = bot(
        "patch",
        "/page",
        {"seo_title_de": "Team | Space Game", "meta_description_en": "The crew."},
        **{"If-Match": page.headers["ETag"]},
    )
    assert response.status_code == HTTPStatus.OK
    assert response.json()["seo_title_de"] == "Team | Space Game"
    response = bot("patch", "/page", {"seo_title_de": "x" * 71})
    assert response.json()["error"] == {
        "code": "too_long",
        "field": "seo_title_de",
        "message_de": "„seo_title_de“ ist länger als 70 Zeichen.",
        "message_en": "“seo_title_de” is longer than 70 characters.",
    }
    response = bot("patch", "/page", {"default_section": "engineering"})
    assert response.json()["default_section"] == "engineering"
    response = bot("patch", "/page", {"default_section": "nope"})
    assert response.status_code == HTTPStatus.BAD_REQUEST

    response = bot(
        "put",
        "/page/hero-image",
        {"hero_image_alt_de": "Sterne"},
        files={"image": png(2400, 1200)},
    )
    assert response.status_code == HTTPStatus.OK, response.json()
    assert response.json()["hero_image"]["url"].endswith(".webp")
    assert response.json()["hero_image_alt_de"] == "Sterne"
    assert bot("delete", "/page/hero-image").json()["hero_image"]["url"] is None

    Person.objects.create(display_name="Visible", status=Person.ACTIVE)
    Person.objects.create(display_name="Waiting")
    preview = bot("get", "/page/preview?language=en").json()
    assert preview["people"]["pending"] == 1
    assert preview["sections"][0]["groups"][0]["people"][0]["display_name"] == (
        "Visible"
    )


@pytest.mark.django_db
def test_meta_endpoints(bot, team):
    assert any(
        p["key"] == "instagram" for p in bot("get", "/platforms").json()["results"]
    )
    limits = bot("get", "/limits").json()
    assert limits["links"]["max"] == 8  # noqa: PLR2004
    assert "PNG" in limits["image"]["formats"]
    response = bot("post", "/links/check", {"links": ["github mira", "x.com/mira"]})
    assert [link["url"] for link in response.json()["links"]] == [
        "https://github.com/mira",
        "https://x.com/mira",
    ]
    assert (
        bot("post", "/links/check", ["instagram https://evil.dev/x"]).json()["error"][
            "code"
        ]
        == "wrong_host"
    )


@pytest.mark.django_db
def test_event_feed_pages_and_reports_latest(bot, team):
    for name in ("A", "B", "C"):
        bot("post", "/people", {"display_name": name})
    first = bot("get", "/events?limit=2").json()
    assert [event["type"] for event in first["events"]] == ["person.created"] * 2
    assert first["has_more"] is True
    rest = bot("get", f"/events?after={first['last_id']}").json()
    assert len(rest["events"]) == 1
    assert rest["has_more"] is False
    assert rest["last_id"] == rest["latest_id"]
    assert rest["events"][0]["actor"] == {"name": "Mira", "discord_id": MIRA[0]}
    empty = bot("get", f"/events?after={rest['last_id']}").json()
    assert empty["events"] == []
    assert empty["last_id"] == rest["last_id"]


@pytest.mark.django_db
def test_changes_per_discord_user_are_rate_limited(bot, team, settings):
    settings.TEAM_API_RATES = {"key": "100/min", "discord_user": "2/min"}
    bot("put", "/me", {"display_name": "Mira", "responsibilities": ["game"]})
    bot("put", "/me", {"display_name": "Mira", "responsibilities": ["game"]})
    response = bot("put", "/me", {"display_name": "Mira", "responsibilities": ["game"]})
    assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
    assert response.json()["error"]["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) > 0
    assert bot("get", "/me").status_code == HTTPStatus.OK  # reads are not limited
    assert bot(
        "put",
        "/me",
        {"display_name": "Ada", "responsibilities": ["web"]},
        user=ADMIN,
    ).status_code == (HTTPStatus.CREATED)


@pytest.mark.django_db
def test_webhooks_are_off_by_default_and_signed_when_on(
    bot,
    team,
    settings,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    queued = []
    monkeypatch.setattr(
        "space_game.team.tasks.deliver_event.delay",
        queued.append,
    )
    with django_capture_on_commit_callbacks(execute=True):
        bot("post", "/people", {"display_name": "Quiet"})
    assert queued == []

    settings.TEAM_WEBHOOK_URL = "https://bot.example/hooks/team"
    settings.TEAM_WEBHOOK_SECRET = "s3cret"  # noqa: S105
    with django_capture_on_commit_callbacks(execute=True):
        bot("post", "/people", {"display_name": "Loud"})
    event = TeamEvent.objects.get(pk=queued[0])

    sent = {}

    class Answer:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout):
        sent.update(
            url=request.full_url,
            body=request.data,
            headers=dict(request.header_items()),
        )
        return Answer()

    monkeypatch.setattr(team_events.urllib.request, "urlopen", fake_urlopen)
    team_events.deliver(event)
    event.refresh_from_db()
    assert event.delivered_at is not None
    assert sent["url"] == settings.TEAM_WEBHOOK_URL
    stamp, digest = sent["headers"]["X-team-signature"].split(",")
    expected = team_events.signature(sent["body"], int(stamp[2:]), "s3cret")
    assert expected == sent["headers"]["X-team-signature"]
    assert digest.startswith("v1=")
    assert json.loads(sent["body"])["person"]["display_name"] == "Loud"

    settings.TEAM_WEBHOOK_URL = "http://plain.example/hook"
    settings.DEBUG = False
    assert team_events.webhooks_enabled() is False


@pytest.mark.django_db
def test_create_bot_key_command(capsys):
    call_command("create_bot_key", "discord-bot", "--scopes", "team:self")
    raw = capsys.readouterr().out.splitlines()[1]
    key = BotApiKey.authenticate(raw)
    assert key.scopes == ["team:self"]
    assert key.key_hash != raw
    call_command("create_bot_key", "discord-bot", "--rotate")
    new = capsys.readouterr().out.splitlines()[1]
    assert BotApiKey.authenticate(raw) is None
    assert BotApiKey.authenticate(new) == key
    call_command("create_bot_key", "discord-bot", "--revoke")
    assert BotApiKey.authenticate(new) is None
    call_command("create_bot_key", "--list")
    assert "revoked" in capsys.readouterr().out


@pytest.mark.django_db
def test_admin_shows_new_key_once_and_lists_events(client):
    from space_game.users.tests.factories import UserFactory  # noqa: PLC0415

    admin_user = UserFactory(is_superuser=True, is_staff=True)
    client.force_login(admin_user)
    response = client.post(
        reverse("admin:team_botapikey_add"),
        {"name": "bot", "scopes": ["team:self", "team:events"], "active": "on"},
        follow=True,
    )
    assert response.status_code == HTTPStatus.OK
    shown = [str(m) for m in response.context["messages"]]
    raw = next(m for m in shown if "sgk_" in m).rsplit(" ", 1)[-1]
    assert BotApiKey.authenticate(raw).name == "bot"
    assert (
        client.get(reverse("admin:team_teamevent_changelist")).status_code
        == HTTPStatus.OK
    )
