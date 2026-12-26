"""Corrections of 25.12.2026: drafts only, field by field."""

import pytest
from cms.models import PageContent
from django.core.management import call_command
from django.urls import reverse
from djangocms_stories.models import PostContent
from djangocms_versioning.constants import DRAFT
from djangocms_versioning.constants import PUBLISHED
from djangocms_versioning.models import Version
from PIL import Image as PILImage

from space_game.theme import content_2026_12
from space_game.theme import content_corrections_2026_12 as content
from space_game.theme.management.commands.install_content_2026_12 import image_names
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def site(tmp_path):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    call_command("seed_stories", username=user.username)
    for name in set(image_names([s.placeholders for s in content_2026_12.PAGES])):
        PILImage.new("RGB", (16, 9), "navy").save(tmp_path / name, "WEBP")
    call_command(
        "install_content_2026_12",
        username=user.username,
        images=str(tmp_path),
    )
    return user


def page(key, language, state=DRAFT):
    return PageContent.admin_manager.get(
        page__reverse_id=key,
        language=language,
        versions__state=state,
    )


def configs(page_content, plugin_type):
    return [
        plugin.get_plugin_instance()[0].config
        for placeholder in page_content.get_placeholders()
        for plugin in placeholder.get_plugins(page_content.language)
        if plugin.plugin_type == plugin_type
    ]


def test_corrections_are_drafts_and_leave_the_site_alone(site):
    dead = f"{content.DEAD_ROADMAP}anleitung/"
    live = page("roadmap", "de", PUBLISHED)
    placeholder = live.get_placeholders().get(slot="content")
    for plugin in placeholder.get_plugins("de"):
        if plugin.plugin_type == "SpaceGameRoadmapTilePlugin":
            tile = plugin.get_plugin_instance()[0]
            tile.config["url"] = dead
            tile.save()
    published = Version.objects.filter(state=PUBLISHED).count()

    call_command("draft_corrections_2026_12", username=site.username)

    assert Version.objects.filter(state=PUBLISHED).count() == published
    assert {tile["url"] for tile in configs(live, "SpaceGameRoadmapTilePlugin")} == {
        dead,
    }
    for tile in configs(page("roadmap", "de"), "SpaceGameRoadmapTilePlugin"):
        assert tile["url"] == ""
    for language, size in (("de", "11,6 GB"), ("en", "11.6 GB")):
        download = page("download", language)
        assert size in configs(download, "SpaceGameDownloadHeaderPlugin")[0]["subtitle"]
        for platform in configs(download, "SpaceGameLauncherPlatformPlugin"):
            assert len(platform["instructions"].splitlines()) > 1
        faq = page("faq", language)
        answers = [item["answer"] for item in configs(faq, "SpaceGameFAQItemPlugin")]
        assert any("#alpha-bugs" in answer for answer in answers)
        assert any(content.GAP_MARKS[language == "en"] in answer for answer in answers)
        old = "9 GB"
        for plugin_type, key in (
            ("SpaceGameDownloadHeaderPlugin", "subtitle"),
            ("SpaceGameDownloadStepPlugin", "description"),
        ):
            assert not any(old in item[key] for item in configs(download, plugin_type))
        for row in configs(faq, "SpaceGameRequirementPlugin"):
            assert old not in row["minimum"]


def test_age_rating_is_an_exchangeable_image_next_to_the_heading(site, client):
    call_command("draft_corrections_2026_12", username=site.username)
    for language, alt in (("de", "Ab 12 Jahren"), ("en", "Ages 12 and up")):
        draft = page("download", language)
        assert len(configs(draft, "ImagePlugin")) == 1
        Version.objects.get_for_content(draft).publish(site)
        client.cookies.clear()
        html = client.get("/download/", headers={"accept-language": language})
        header = html.content.decode().split("sg-page-header-media")[1]
        header = header.split("</header>")[0]
        assert f"age-rating-{language}.png" in header
        assert f'alt="{alt}' in header

    client.force_login(site)
    copy = Version.objects.get_for_content(draft).copy(site).content
    image = next(
        plugin
        for placeholder in copy.get_placeholders()
        for plugin in placeholder.get_plugins(language)
        if plugin.plugin_type == "ImagePlugin"
    )
    form = client.get(reverse("admin:cms_placeholder_edit_plugin", args=[image.pk]))
    assert b'id="id_picture"' in form.content


def test_posts_get_a_notice_or_current_instructions(site):
    call_command("draft_corrections_2026_12", username=site.username)
    drafts = PostContent.admin_manager.filter(versions__state=DRAFT)
    for language in ("de", "en"):
        mark = getattr(content.NOTICE_MARK, language)
        for slug in content.HISTORICAL_POSTS:
            original = PostContent.objects.get(slug=slug, language=language)
            draft = drafts.get(slug=slug, language=language)
            assert mark in draft.post_text
            assert 'href="/download/"' in draft.post_text
            assert draft.post_text.endswith(original.post_text)
            assert draft.title == original.title
        for slug in [*content.REWRITTEN_POSTS, *content.WORDING_POSTS]:
            draft = drafts.get(slug=slug, language=language)
            text = f"{draft.title}{draft.abstract}{draft.meta_description}"
            text += draft.post_text
            assert "Pre-Alpha" not in text
            assert "AppImage" not in text


def test_open_drafts_are_never_touched(site):
    published = page("faq", "de", PUBLISHED)
    draft = Version.objects.get_for_content(published).copy(site).content
    before = configs(draft, "SpaceGameFAQItemPlugin")
    call_command("draft_corrections_2026_12", username=site.username)
    versions = Version.objects.count()
    call_command("draft_corrections_2026_12", username=site.username)
    assert Version.objects.count() == versions
    assert configs(page("faq", "de"), "SpaceGameFAQItemPlugin") == before
