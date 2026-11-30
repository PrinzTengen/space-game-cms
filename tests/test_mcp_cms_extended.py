"""MCP coverage for everything the CMS admin can edit: aliases (footer), page
settings and tree, plugin trees/copies, version compare/revert, admin inlines,
translated records, previews, search, audit and transfer.
"""

import pytest
from cms.models import Page
from cms.models import PageContent
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.core.management import call_command
from djangocms_alias.models import Category
from djangocms_cookie_love.models import Cookie
from djangocms_cookie_love.models import CookieGroup

from space_game.control import cms_services as cms
from space_game.control import insight_services as insight
from space_game.control import services
from space_game.theme.footer import footer_alias
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    return user


def home(language="en"):
    return PageContent.objects.get(page__is_home=True, language=language)


def german_home(user):
    return cms.pages(
        user,
        "translate",
        content_id=home().pk,
        language="de",
        values={"title": "Start"},
    )


def find(nodes, plugin_type):
    for node in nodes:
        if node["type"] == plugin_type:
            return node
        if found := find(node["children"], plugin_type):
            return found
    return None


def test_footer_alias_links_are_editable_and_publishable(manager, client):
    call_command("install_footer", username=manager.username)
    footer = next(
        item for item in cms.aliases(manager, "list") if item["static_code"] == "footer"
    )
    en = next(c for c in footer["contents"] if c["language"] == "en")
    draft = cms.versions(manager, "draft", "alias", en["id"])
    assert draft["kind"] == "alias"
    slots = cms.plugins(manager, "list", draft["id"], kind="alias")
    assert [slot["slot"] for slot in slots] == ["footer"]
    legal = find(slots[0]["plugins"], "SpaceGameFooterLegalPlugin")
    link = cms.plugins(
        manager,
        "add",
        draft["id"],
        "footer",
        kind="alias",
        plugin_type="TextLinkPlugin",
        parent_id=legal["id"],
        values={"name": "Press kit", "link": {"external_link": "https://ex.com/p"}},
    )
    assert link["parent_id"] == legal["id"]
    assert b"Press kit" not in client.get("/").content
    rules = cms.plugins(manager, "types", draft["id"], "footer", kind="alias")
    assert rules[0]["allowed_root_plugins"] == ["SpaceGameFooterPlugin"]
    cms.versions(manager, "publish", "alias", draft["id"])
    assert b"Press kit" in client.get("/").content
    # Slot whitelists apply to root plugins only.
    with pytest.raises(ValidationError):
        cms.plugins(
            manager,
            "add",
            cms.versions(manager, "draft", "alias", draft["id"])["id"],
            "footer",
            kind="alias",
            plugin_type="TextLinkPlugin",
            values={"name": "Root", "link": {"external_link": "https://ex.com"}},
        )


def test_alias_create_translate_and_delete(manager):
    created = cms.aliases(manager, "create", values={"name": "Promo"})
    assert created["state"] == "draft"
    translated = cms.aliases(
        manager,
        "translate",
        content_id=created["id"],
        values={"name": "Aktion"},
        language="de",
    )
    assert translated["language"] == "de"
    renamed = cms.aliases(
        manager,
        "update",
        content_id=created["id"],
        values={"name": "Promo 2"},
    )
    assert renamed["title"] == "Promo 2"
    cms.aliases(manager, "delete", alias_id=created["alias_id"])
    assert not any(
        a["alias_id"] == created["alias_id"] for a in cms.aliases(manager, "list")
    )


def test_page_settings_tree_and_home(manager):
    parent = cms.pages(manager, "create", values={"title": "Parent", "slug": "parent"})
    child = cms.pages(
        manager,
        "create",
        values={"title": "Child", "slug": "child", "meta_description": "SEO"},
    )
    assert child["meta_description"] == "SEO"
    updated = cms.pages(
        manager,
        "update",
        content_id=child["id"],
        values={"slug": "kid", "menu_title": "Kid", "in_navigation": False},
    )
    assert updated["slug"] == "kid"
    assert updated["menu_title"] == "Kid"
    assert updated["in_navigation"] is False
    with pytest.raises(ValidationError):
        cms.pages(manager, "update", content_id=child["id"], values={"reverse_id": "x"})
    settings_result = cms.pages(
        manager,
        "settings",
        content_id=child["id"],
        values={"reverse_id": "kid-page"},
    )
    assert settings_result["page"]["reverse_id"] == "kid-page"
    with pytest.raises(ValidationError):
        cms.pages(manager, "move", content_id=child["id"], parent_id=parent["page_id"])
    cms.versions(manager, "publish", "page", child["id"])
    cms.versions(manager, "publish", "page", parent["id"])
    moved = cms.pages(
        manager,
        "move",
        content_id=child["id"],
        parent_id=parent["page_id"],
        position=0,
    )
    assert moved["page"]["parent_id"] == parent["page_id"]
    copy = cms.pages(manager, "duplicate", content_id=parent["id"])
    assert copy["page_id"] != parent["page_id"]
    assert Page.objects.get(pk=copy["page_id"]).get_descendants().count() == 1
    cms.pages(manager, "set_home", content_id=parent["id"])
    assert Page.objects.get(pk=parent["page_id"]).is_home


def test_plugin_tree_copy_schema_and_types(manager):
    draft = cms.versions(manager, "draft", "page", home().pk)
    result = cms.plugins(
        manager,
        "tree",
        draft["id"],
        "content",
        tree=[
            {
                "plugin_type": "SpaceGameFAQPlugin",
                "values": {"title": "Tree FAQ"},
                "children": [
                    {
                        "plugin_type": "SpaceGameFAQItemPlugin",
                        "values": {"question": "Q1?", "answer": "A1"},
                    },
                    {
                        "type": "SpaceGameFAQItemPlugin",
                        "values": {"question": "Q2?", "answer": "A2"},
                    },
                ],
            },
        ],
    )
    group = result["created"][0]
    assert len(group["children"]) == 2  # noqa: PLR2004
    with pytest.raises(ValidationError):
        cms.plugins(
            manager,
            "tree",
            draft["id"],
            "content",
            tree=[{"plugin_type": "SpaceGameFAQItemPlugin", "values": {}}],
        )
    german = german_home(manager)
    copied = cms.plugins(
        manager,
        "copy",
        german["id"],
        "content",
        source={
            "kind": "page",
            "content_id": draft["id"],
            "slot": "content",
            "plugin_id": group["id"],
        },
    )
    faq = copied["created"][0]
    assert faq["type"] == "SpaceGameFAQPlugin"
    assert [c["values"]["question"] for c in faq["children"]] == ["Q1?", "Q2?"]
    schema = cms.plugins(manager, "schema", plugin_type="SpaceGameFAQItemPlugin")
    assert "question" in schema["fields"]
    compact = cms.plugins(manager, "types")
    assert all("fields" not in item for item in compact)
    slots = cms.plugins(manager, "types", draft["id"], "hero")
    assert slots[0]["limits"] == {"SpaceGameHeroPlugin": 1}


def test_versions_compare_and_revert(manager):
    draft = cms.versions(manager, "draft", "page", home().pk)
    cms.pages(manager, "update", content_id=draft["id"], values={"title": "Changed"})
    diff = cms.versions(manager, "compare", "page", draft["id"])
    assert diff["fields"]["title"]["this"] == "Changed"
    assert not diff["identical"]
    published = cms.versions(manager, "publish", "page", draft["id"])
    history = cms.versions(manager, "list", "page", published["id"])
    archived = next(
        item for item in history if item["state"] in {"archived", "unpublished"}
    )
    reverted = cms.versions(manager, "revert", "page", archived["object_id"])
    assert reverted["state"] == "draft"
    assert PageContent.admin_manager.get(pk=reverted["id"]).title != "Changed"


def test_records_inline_rows_and_translated_models(manager):
    call_command("install_cookie_consent")
    group = CookieGroup.objects.get(slug="essential")
    schema = services.records(manager, "schema", "djangocms_cookie_love.cookiegroup")
    prefix = next(iter(schema["inlines"]))
    record = services.records(
        manager,
        "get",
        "djangocms_cookie_love.cookiegroup",
        object_id=group.pk,
    )
    rows = record["inlines"][prefix]
    first, second = rows[0], rows[1]
    services.records(
        manager,
        "update",
        "djangocms_cookie_love.cookiegroup",
        object_id=group.pk,
        values={
            "inlines": {
                prefix: [
                    {"id": first["id"], "purpose": "Changed via MCP"},
                    {"id": second["id"], "DELETE": True},
                    {
                        "name": "sg_extra",
                        "slug": "sg-extra",
                        "provider": "Space Game",
                        "duration": "1 day",
                        "purpose": "Test",
                        "is_required": True,
                        "order": 9,
                    },
                ],
            },
        },
    )
    assert Cookie.objects.get(pk=first["id"]).purpose == "Changed via MCP"
    assert not Cookie.objects.filter(pk=second["id"]).exists()
    assert Cookie.objects.filter(group=group, slug="sg-extra").exists()
    assert Cookie.objects.filter(group=group).count() == len(rows)
    with pytest.raises(ValidationError):
        services.records(
            manager,
            "update",
            "djangocms_cookie_love.cookiegroup",
            object_id=group.pk,
            values={"inlines": {"nope": []}},
        )

    category = Category.objects.create(name="Blocks")
    services.records(
        manager,
        "update",
        "djangocms_alias.category",
        object_id=category.pk,
        values={"name": "Bausteine"},
        language="de",
    )
    category.refresh_from_db()
    assert category.safe_translation_getter("name", language_code="de") == "Bausteine"
    assert category.safe_translation_getter("name", language_code="en") == "Blocks"
    german = services.records(
        manager,
        "get",
        "djangocms_alias.category",
        object_id=category.pk,
        language="de",
    )
    assert german["fields"]["name"] == "Bausteine"


def test_overview_preview_search_audit_and_transfer(manager):
    overview = insight.site_overview(manager)
    assert any(page["is_home"] for page in overview["pages"])
    assert any(t["template"] == "cms/home.html" for t in overview["templates"])
    draft = cms.versions(manager, "draft", "page", home().pk)
    cms.plugins(
        manager,
        "add",
        draft["id"],
        "content",
        plugin_type="SpaceGameFAQPlugin",
        values={"title": "Zebra questions"},
    )
    rendered = insight.preview(manager, "page", draft["id"])
    assert any(
        "Zebra questions" in slot.get("text", "")
        for slot in rendered["placeholders"].values()
    )
    hits = insight.search(manager, "zebra")["hits"]
    assert any(
        hit["content_id"] == draft["id"] and hit.get("plugin_id") for hit in hits
    )
    events = insight.audit_log(manager, mine=True, tool="plugins.", grouped=False)
    assert events
    assert events[0]["tool"] == "plugins.add"

    exported = insight.transfer(manager, "export", "page", draft["id"], slot="content")
    assert any(p["plugin_type"] == "SpaceGameFAQPlugin" for p in exported["plugins"])
    german = german_home(manager)
    result = insight.transfer(
        manager,
        "import",
        "page",
        german["id"],
        slot="content",
        data={"plugins": exported["plugins"]},
    )
    assert result["imported"] == len(exported["plugins"])
    with pytest.raises(ValidationError):
        insight.transfer(
            manager,
            "import",
            "page",
            home().pk,
            slot="content",
            data={"plugins": exported["plugins"]},
        )


def test_restricted_staff_cannot_use_new_operations(manager):
    user = UserFactory(is_staff=True)
    with pytest.raises(PermissionDenied):
        insight.site_overview(user)
    with pytest.raises(PermissionDenied):
        insight.audit_log(user)
    with pytest.raises(PermissionDenied):
        cms.aliases(user, "create", values={"name": "Nope"})
    with pytest.raises(PermissionDenied):
        cms.pages(user, "settings", content_id=home().pk, values={"reverse_id": "x"})
    alias = footer_alias()
    assert alias.static_code == "footer"
