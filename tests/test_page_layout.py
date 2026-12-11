"""Every page: header, full-width hero, one content container, footer."""

import importlib
import re

import pytest
from cms.api import add_plugin
from cms.models import PageContent
from cms.models import Placeholder
from django.core.exceptions import ValidationError
from django.core.management import call_command

from space_game.control import cms_services as cms
from space_game.control import insight_services as insight
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

HERO = "SpaceGameHeroPlugin"


@pytest.fixture
def manager():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    return user


def about_page(user):
    created = cms.pages(
        user,
        "create",
        values={
            "title": "Layout",
            "slug": "layout-test",
            "template": "cms/default.html",
        },
    )
    return cms.versions(user, "draft", "page", created["id"])["id"]


def test_mcp_puts_heroes_only_into_the_hero_slot(manager):
    draft = about_page(manager)
    with pytest.raises(ValidationError, match="slot 'hero'"):
        cms.plugins(
            manager,
            "add",
            draft,
            "content",
            plugin_type=HERO,
            values={"title": "Hi"},
        )
    added = cms.plugins(
        manager,
        "add",
        draft,
        "hero",
        plugin_type=HERO,
        values={"title": "Hi"},
    )
    assert added["type"] == HERO
    # The editor offers the hero only where it belongs, too.
    content = PageContent.admin_manager.get(pk=draft)
    assert HERO not in cms.placeholder_rules(content, "content")["allowed_plugins"]
    assert HERO in cms.placeholder_rules(content, "hero")["allowed_plugins"]


def test_page_renders_hero_full_width_and_one_container(manager, client):
    draft = about_page(manager)
    cms.plugins(
        manager,
        "add",
        draft,
        "hero",
        plugin_type=HERO,
        values={"title": "Über uns"},
    )
    page_content = PageContent.admin_manager.get(pk=draft)
    slot = Placeholder.objects.get_for_obj(page_content).get(slot="content")
    add_plugin(slot, "TextPlugin", "en", body="<p>Hallo Crew</p>")
    cms.versions(manager, "publish", "page", draft)
    client.force_login(manager)
    html = client.get(
        PageContent.admin_manager.get(pk=draft).page.get_absolute_url("en"),
    ).content.decode()
    main = html[html.index('<main id="main-content"') : html.index("</main>")]
    assert main.index("space-hero") < main.index('class="container site-content"')
    content = main[main.index('class="container site-content"') :]
    assert "space-hero" not in content
    assert "Hallo Crew" in content


def test_migration_moves_heroes_out_of_content(manager):
    draft = about_page(manager)
    content = PageContent.admin_manager.get(pk=draft)
    slot = Placeholder.objects.get_for_obj(content).get(slot="content")
    add_plugin(slot, "TextPlugin", "en", body="<p>Vorher</p>")
    hero = add_plugin(slot, HERO, "en", config={"title": "Verrutscht"})
    add_plugin(slot, "TextPlugin", "en", body="<p>Nachher</p>")

    migration = importlib.import_module(
        "space_game.theme.migrations.0011_move_heroes_to_hero_slot",
    )
    migration.move_heroes(None, None)

    hero.refresh_from_db()
    assert hero.placeholder.slot == "hero"
    assert hero.position == 1
    left = list(
        slot.get_plugins("en").order_by("position").values_list("position", flat=True),
    )
    assert left == [1, 2]


def test_nested_containers_do_not_narrow_the_page():
    scss = open("space_game/static/scss/_orbit.scss", encoding="utf-8").read()  # noqa: PTH123, SIM115
    assert re.search(
        r"\.site-content :is\(\.container,[^)]*\)\s*\{\s*max-width: none;",
        scss,
    )


def _page(user, slug, template):
    created = cms.pages(
        user,
        "create",
        values={"title": slug, "slug": slug, "template": template},
    )
    draft = cms.versions(user, "draft", "page", created["id"])["id"]
    content = PageContent.admin_manager.get(pk=draft)
    return draft, content


def _migration():
    return importlib.import_module(
        "space_game.theme.migrations.0011_move_heroes_to_hero_slot",
    )


def test_migration_uses_the_slot_the_template_renders_and_can_go_back(manager):
    _, contributors = _page(manager, "crew-test", "cms/contributors.html")
    crew_hero = add_plugin(
        Placeholder.objects.get_for_obj(contributors).get(slot="content"),
        HERO,
        "en",
        config={"title": "Crew"},
    )
    _, standard = _page(manager, "plain-test", "cms/default.html")
    content_slot = Placeholder.objects.get_for_obj(standard).get(slot="content")
    add_plugin(content_slot, "TextPlugin", "en", body="<p>Text</p>")
    plain_hero = add_plugin(content_slot, HERO, "en", config={"title": "Plain"})

    _migration().move_heroes(None, None)
    crew_hero.refresh_from_db()
    plain_hero.refresh_from_db()
    assert crew_hero.placeholder.slot == "contributor_hero"
    assert plain_hero.placeholder.slot == "hero"

    _migration().restore_heroes(None, None)
    crew_hero.refresh_from_db()
    plain_hero.refresh_from_db()
    assert crew_hero.placeholder.slot == "contributor_hero"  # renders there anyway
    assert (plain_hero.placeholder.slot, plain_hero.position) == ("content", 1)


def test_copies_cannot_smuggle_a_nested_hero_into_content(manager):
    source_draft, source = _page(manager, "source-test", "cms/default.html")
    grid = add_plugin(
        Placeholder.objects.get_for_obj(source).get(slot="content"),
        "GridContainerPlugin",
        "en",
    )
    add_plugin(grid.placeholder, HERO, "en", target=grid, config={"title": "Nested"})
    target_draft, _ = _page(manager, "target-test", "cms/default.html")
    with pytest.raises(ValidationError, match="slot 'hero'"):
        cms.plugins(
            manager,
            "copy",
            target_draft,
            "content",
            source={"kind": "page", "content_id": source_draft, "slot": "content"},
        )


def test_template_resource_lists_the_exclusions():
    slots = {slot["slot"]: slot for slot in insight.template_slots("cms/default.html")}
    assert HERO in slots["content"]["excluded_plugins"]
    assert slots["hero"]["excluded_plugins"] == []


@pytest.mark.parametrize(
    ("config", "unshaded"),
    [({}, False), ({"image_shade": True}, False), ({"image_shade": False}, True)],
)
def test_hero_image_shade_can_be_switched_off(manager, client, config, unshaded):
    draft = about_page(manager)
    page_content = PageContent.admin_manager.get(pk=draft)
    slot = Placeholder.objects.get_for_obj(page_content).get(slot="hero")
    add_plugin(slot, HERO, "en", config={"title": "Schatten", **config})
    cms.versions(manager, "publish", "page", draft)
    client.force_login(manager)
    html = client.get(page_content.page.get_absolute_url("en")).content.decode()
    assert "space-hero" in html
    assert ("space-hero-unshaded" in html) is unshaded
