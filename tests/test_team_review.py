"""Responsibilities, edits of live profiles through review, and review claims."""

from http import HTTPStatus

import pytest
from django.core.cache import cache

from space_game.team.models import Person
from space_game.team.models import Responsibility
from space_game.team.models import TeamEvent
from tests.test_team_api import ADMIN
from tests.test_team_api import MIRA
from tests.test_team_api import Bot
from tests.test_team_api import make_key
from tests.test_team_api import png
from tests.test_team_api import team  # noqa: F401 - fixture

PROFILE = {
    "display_name": "Mira Keller",
    "bio_de": "Baut Shader.",
    "responsibilities": ["game"],
    "links": ["Instagram @mira"],
}


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    cache.clear()


@pytest.fixture
def bot(client, team):  # noqa: F811
    return Bot(client, make_key())


@pytest.fixture
def live(bot):
    """Mira's approved profile with an uploaded image."""
    bot("put", "/me", PROFILE)
    bot("put", "/me/image", {"source": "upload"}, files={"image": png()})
    bot("post", f"/people/{MIRA[0]}/approve", user=ADMIN)
    return Person.objects.get(discord_id=MIRA[0])


@pytest.mark.django_db
def test_responsibilities_are_chosen_from_the_list(bot):
    listing = bot("get", "/responsibilities", user=None).json()
    assert listing["max"] == 3  # noqa: PLR2004
    assert [item["key"] for item in listing["results"]][:3] == [
        "moderation",
        "web",
        "game",
    ]
    response = bot("put", "/me", {"display_name": "Mira"})
    assert response.json()["error"]["field"] == "responsibilities"
    response = bot(
        "put",
        "/me",
        {"display_name": "Mira", "responsibilities": ["game", "web", "design", "x"]},
    )
    assert response.json()["error"]["code"] == "too_many_responsibilities"
    response = bot("put", "/me", {"display_name": "Mira", "responsibilities": ["x"]})
    assert response.json()["error"]["code"] == "responsibility_not_found"
    assert "„x“" in response.json()["error"]["message_de"]

    created = bot(
        "post",
        "/responsibilities",
        {"label_de": "Grafik", "label_en": "Art"},
    )
    assert created.status_code == HTTPStatus.CREATED
    assert created.json()["key"] == "art"
    response = bot("put", "/me", {"display_name": "Mira", "responsibilities": ["art"]})
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["responsibilities"][0]["label_de"] == "Grafik"
    bot("patch", "/responsibilities/art", {"active": False})
    assert "art" not in [
        item["key"] for item in bot("get", "/responsibilities").json()["results"]
    ]
    events_only = Bot(bot.client, make_key(["team:self"], name="self-only"))
    assert events_only("post", "/responsibilities", {"label_de": "X"}).status_code == (
        HTTPStatus.FORBIDDEN
    )


@pytest.mark.django_db
def test_edits_of_a_live_profile_wait_for_review(bot, live, client):
    first_image = live.image
    response = bot(
        "put",
        "/me",
        {
            "bio_de": "Baut Shader und Nebel.",
            "responsibilities": ["game", "design"],
            "links": ["Instagram @mira", "ArtStation mirakeller"],
        },
    )
    data = response.json()
    assert data["bio_de"] == "Baut Shader."  # live version unchanged
    assert data["review"]["kind"] == "changes"
    pending = data["pending_changes"]
    assert pending["bio_de"] == {"old": "Baut Shader.", "new": "Baut Shader und Nebel."}
    assert [r["key"] for r in pending["responsibilities"]["new"]] == ["game", "design"]
    assert len(pending["links"]["new"]) == 2  # noqa: PLR2004
    assert "display_name" not in pending  # unchanged fields are left out
    assert TeamEvent.objects.filter(type="person.updated").last().payload["review"] == (
        "changes"
    )

    bot(
        "put",
        "/me/image",
        {"source": "discord"},
        files={"image": png(color=(0, 0, 0))},
    )
    live.refresh_from_db()
    assert live.image == first_image
    assert live.pending_image is not None

    response = bot("get", "/people?review=open")
    assert [p["display_name"] for p in response.json()["results"]] == ["Mira Keller"]

    claimed = bot("post", f"/people/{MIRA[0]}/claim", user=ADMIN)
    assert claimed.json()["review"]["reviewing_by"].startswith(f"discord:{ADMIN[0]}")
    event = TeamEvent.objects.get(type="person.review_started")
    assert event.payload["kind"] == "changes"
    assert event.as_dict()["actor"]["name"] == ADMIN[1]

    approved = bot("post", f"/people/{MIRA[0]}/approve", user=ADMIN).json()
    assert approved["bio_de"] == "Baut Shader und Nebel."
    assert approved["pending_changes"] is None
    assert approved["review"] == {
        "kind": None,
        "reviewing_by": None,
        "reviewing_at": None,
        "submitted_at": None,
    }
    assert approved["image"]["source"] == "discord"
    assert not type(first_image).objects.filter(pk=first_image.pk).exists()
    assert TeamEvent.objects.filter(type="person.approved").last().payload["kind"] == (
        "changes"
    )
    assert bot("post", f"/people/{MIRA[0]}/claim", user=ADMIN).status_code == (
        HTTPStatus.CONFLICT
    )


@pytest.mark.django_db
def test_rejected_changes_keep_the_live_profile(bot, live):
    bot("put", "/me", {"display_name": "Mira K."})
    bot("delete", "/me/image")
    response = bot(
        "post",
        f"/people/{MIRA[0]}/reject",
        {"reason": "Bitte den vollen Namen."},
        user=ADMIN,
    ).json()
    assert response["status"] == "active"
    assert response["display_name"] == "Mira Keller"
    assert response["image"]["source"] == "upload"
    assert response["pending_changes"] is None
    assert response["review_note"] == "Bitte den vollen Namen."
    event = TeamEvent.objects.filter(type="person.rejected").last()
    assert event.payload["kind"] == "changes"
    assert event.payload["note"] == "Bitte den vollen Namen."

    # Submitting the same values as live leaves nothing to review.
    response = bot("put", "/me", {"display_name": "Mira Keller"}).json()
    assert response["pending_changes"] is None
    assert response["review"]["kind"] is None


@pytest.mark.django_db
def test_new_profiles_change_directly_and_card_shows_responsibility(bot, client):
    bot("put", "/me", PROFILE)
    response = bot("put", "/me", {"bio_de": "Neu."}).json()
    assert response["bio_de"] == "Neu."
    assert response["review"]["kind"] == "profile"
    claimed = bot("post", f"/people/{MIRA[0]}/claim", user=ADMIN).json()
    assert claimed["review"]["reviewing_by"]
    approved = bot("post", f"/people/{MIRA[0]}/approve", user=ADMIN).json()
    assert approved["review"]["reviewing_by"] is None
    assert Responsibility.objects.get(key="game").people.count() == 1
