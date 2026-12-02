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
