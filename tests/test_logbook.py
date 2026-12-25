"""Editable apphook headers and safe, published-only search content."""

from http import HTTPStatus

import pytest
from cms.models import PageContent
from cms.models import PageUrl
from cms.toolbar.utils import get_object_edit_url
from cms.utils.apphook_reload import reload_urlconf
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.urls import reverse
from djangocms_stories.cms_appconfig import StoriesConfig
from djangocms_stories.models import Post
from djangocms_stories.models import PostCategory
from djangocms_stories.models import PostContent
from djangocms_versioning.models import Version

from space_game.theme.templatetags.design_tags import post_search_text
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def logbook_site():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    reload_urlconf()  # drops the logbook URLs of the previous test
    return user


def logbook(language="en"):
    return PageContent.objects.get(page__reverse_id="stories", language=language)


def header(content):
    plugin = content.get_placeholders().get(slot="logbook_header").get_plugins().get()
    return plugin.get_plugin_instance()[0]


def test_bilingual_headers_are_stored_in_cms(client):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    for lang, heading in [("en", "Logbook"), ("de", "Logbuch")]:
        content = logbook(lang)
        assert content.template == "cms/logbook.html"
        assert header(content).config["title"] == heading
        client.post(reverse("set_language"), {"language": lang, "next": "/stories/"})
        response = client.get("/stories/")
        assert response.status_code == HTTPStatus.OK
        assert f"<h1>{heading}</h1>".encode() in response.content
        assert b'id="logbook-search"' in response.content


@pytest.mark.parametrize("translation_published", [True, False])
def test_story_language_switch_uses_published_translation(
    logbook_site,
    client,
    translation_published,
):
    call_command("apply_design_system", username=logbook_site.username)
    post = Post.objects.create(
        author=logbook_site,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    contents = {}
    for language, slug, title in [
        ("en", "the-mission", "The Mission"),
        ("de", "die-mission", "Die Mission"),
    ]:
        content = PostContent.objects.with_user(logbook_site).create(
            post=post,
            language=language,
            slug=slug,
            title=title,
        )
        if language == "en" or translation_published:
            Version.objects.get_for_content(content).publish(logbook_site)
        contents[language] = content

    english_url = contents["en"].get_absolute_url(language="en")
    response = client.post(
        reverse("set_language"),
        {"language": "de", "next": f"{english_url}?source=logbook#details"},
    )
    if not translation_published:
        assert response["Location"] == reverse("stories:posts-latest")
        assert b"Die Mission" not in client.get(response["Location"]).content
        return

    german_content = PostContent.objects.get(pk=contents["de"].pk)
    german_url = german_content.get_absolute_url(language="de")
    assert german_url.endswith("/die-mission/")
    assert response["Location"] == f"{german_url}?source=logbook#details"
    german_page = client.get(german_url)
    assert german_page.status_code == HTTPStatus.OK
    assert b"Die Mission" in german_page.content

    response = client.post(
        reverse("set_language"),
        {"language": "en", "next": german_url},
    )
    assert response["Location"] == english_url
    assert b"The Mission" in client.get(english_url).content


def test_header_edit_dialog_and_page_editor(logbook_site, client):
    draft = Version.objects.get_for_content(logbook()).copy(logbook_site)
    client.force_login(logbook_site)
    response = client.get(
        reverse("admin:cms_placeholder_edit_plugin", args=[header(draft.content).pk]),
    )
    assert response.status_code == HTTPStatus.OK
    for field in ["eyebrow", "title", "subtitle"]:
        assert f'id="id_{field}"'.encode() in response.content
    response = client.get(get_object_edit_url(draft.content))
    assert response.status_code == HTTPStatus.OK
    assert b"<h1>Logbook</h1>" in response.content
    assert f"cms-plugin-{header(draft.content).pk}".encode() in response.content


@pytest.mark.parametrize("language", ["en", "de"])
def test_public_logbook_has_working_versioned_edit_button(language, client):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    client.force_login(user)
    client.post(reverse("set_language"), {"language": language, "next": "/stories/"})
    response = client.get("/stories/")
    content = logbook(language)
    assert response.wsgi_request.toolbar.get_object() == content
    edit_url = reverse(
        "admin:djangocms_versioning_pagecontentversion_edit_redirect",
        args=[Version.objects.get_for_content(content).pk],
    )
    assert edit_url.encode() in response.content
    assert b"cms-versioning-js-edit-btn" in response.content
    response = client.post(edit_url, follow=True)
    assert response.status_code == HTTPStatus.OK
    draft = PageContent.admin_manager.get(
        page=content.page,
        language=language,
        versions__state="draft",
    )
    assert f"cms-plugin-{header(draft).pk}".encode() in response.content
    assert header(draft).config["title"].encode() in response.content
    assert Version.objects.get_for_content(content).state == "published"


def test_staff_without_page_permissions_has_no_edit_button(logbook_site, client):
    client.force_login(UserFactory(is_staff=True))
    response = client.get("/stories/")
    assert response.status_code == HTTPStatus.OK
    assert b"cms-versioning-js-edit-btn" not in response.content


def test_publishing_header_keeps_drafts_private_and_escapes_text(logbook_site, client):
    draft = Version.objects.get_for_content(logbook()).copy(logbook_site)
    instance = header(draft.content)
    instance.config.update(
        eyebrow="Mission updates",
        title="Our <Logbook>",
        subtitle='Development & "more" <script>alert(1)</script>',
    )
    instance.save()
    assert b"Our &lt;Logbook&gt;" not in client.get("/stories/").content
    draft.publish(logbook_site)
    response = client.get("/stories/")
    assert b"<h1>Our &lt;Logbook&gt;</h1>" in response.content
    assert b"Development &amp; &quot;more&quot; &lt;script&gt;" in response.content
    assert b"Mission updates" in response.content


def test_installer_upgrades_legacy_page_and_preserves_custom_header(logbook_site):
    content = logbook()
    content.get_placeholders().get(slot="logbook_header").delete()
    content.template = "cms/default.html"
    content.save()
    draft = Version.objects.get_for_content(content).copy(logbook_site)
    call_command("install_logbook_header", username=logbook_site.username)
    assert Version.objects.get(pk=draft.pk).state == "published"
    assert logbook().template == "cms/logbook.html"
    assert header(logbook()).config["title"] == "Logbook"
    instance = header(logbook())
    instance.config["title"] = "Custom editorial heading"
    instance.save()
    versions = Version.objects.count()
    call_command("install_logbook_header", username=logbook_site.username)
    assert Version.objects.count() == versions
    assert header(logbook()).config["title"] == "Custom editorial heading"


def test_installer_protects_edited_drafts(logbook_site):
    content = logbook()
    content.get_placeholders().get(slot="logbook_header").delete()
    draft = Version.objects.get_for_content(content).copy(logbook_site)
    draft.content.title = "An unfinished edit"
    draft.content.save()
    with pytest.raises(CommandError, match="unpublished edited draft"):
        call_command("install_logbook_header", username=logbook_site.username)
    assert Version.objects.get(pk=draft.pk).state == "draft"
    assert Version.objects.get_for_content(content).state == "published"
    assert not draft.content.placeholders.filter(slot="logbook_header").exists()


def test_search_contains_full_text_and_tags_without_leaking_drafts(
    logbook_site,
    client,
):
    post = Post.objects.create(
        author=logbook_site,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    post.tags.add("devlog", "Engineering")
    content = PostContent.objects.with_user(logbook_site).create(
        post=post,
        language="en",
        title="A published update",
        slug="a-published-update",
        subtitle="Devlog",
        abstract="Visible summary",
        post_text='<p>BodyOnlyMarker &amp; spaces</p><p>Next "paragraph".</p>',
    )
    assert "BodyOnlyMarker" not in client.get("/stories/").content.decode()
    Version.objects.get_for_content(content).publish(logbook_site)
    text = post_search_text(content)
    assert 'BodyOnlyMarker & spaces Next "paragraph".' in text
    assert "Engineering" in text
    response = client.get("/stories/")
    assert (
        b"BodyOnlyMarker &amp; spaces Next &quot;paragraph&quot;." in response.content
    )
    assert b"<p>BodyOnlyMarker" not in response.content
    draft = Version.objects.get_for_content(content).copy(logbook_site)
    draft.content.post_text = "SecretDraftMarker"
    draft.content.save()
    response = client.get("/stories/")
    assert b"BodyOnlyMarker" in response.content
    assert b"SecretDraftMarker" not in response.content
    assert b"BodyOnlyMarker" not in client.get("/").content


def test_logbook_filter_lists_created_tags(logbook_site, client):
    call_command("apply_design_system", username=logbook_site.username)
    post = Post.objects.create(
        author=logbook_site,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    post.tags.add("Patch Notes", "devlog")
    content = PostContent.objects.with_user(logbook_site).create(
        post=post,
        language="en",
        slug="patch-1",
        title="Patch 1",
    )
    Version.objects.get_for_content(content).publish(logbook_site)
    client.post(reverse("set_language"), {"language": "en", "next": "/stories/"})
    response = client.get("/stories/")
    assert response.status_code == HTTPStatus.OK
    assert b'data-post-filter="patch-notes"' in response.content
    assert response.content.count(b'data-post-filter="devlog"') == 1
    assert b'data-post-tags="devlog patch-notes"' in response.content


def test_logbook_filter_lists_tags_without_published_posts(logbook_site, client):
    """Older ?type=presse links land on the filter before any press post is live."""
    call_command("apply_design_system", username=logbook_site.username)
    post = Post.objects.create(
        author=logbook_site,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    post.tags.add("Presse")
    PostContent.objects.with_user(logbook_site).create(
        post=post,
        language="en",
        slug="press-draft",
        title="PressDraftMarker",
    )
    client.post(reverse("set_language"), {"language": "en", "next": "/stories/"})
    response = client.get("/stories/")
    assert response.status_code == HTTPStatus.OK
    assert b'data-post-filter="presse"' in response.content
    assert b"PressDraftMarker" not in response.content


def _published_story(user, slug, title, *tags):
    post = Post.objects.create(
        author=user,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    post.tags.add(*tags)
    content = PostContent.objects.with_user(user).create(
        post=post,
        language="en",
        slug=slug,
        title=title,
    )
    Version.objects.get_for_content(content).publish(user)


def test_press_tag_page_lists_only_press_stories(logbook_site, client):
    call_command("apply_design_system", username=logbook_site.username)
    _published_story(logbook_site, "press-1", "PressStoryMarker", "Presse")
    _published_story(logbook_site, "devlog-1", "DevlogStoryMarker", "devlog")
    client.post(reverse("set_language"), {"language": "en", "next": "/stories/"})
    response = client.get("/stories/tag/presse/")
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    assert "PressStoryMarker" in html
    assert "DevlogStoryMarker" not in html
    assert "<h1>Press</h1>" in html
    assert "<h1>Logbook</h1>" not in html
    assert 'data-post-filter="devlog"' not in html
    # The full logbook still lists both.
    html = client.get("/stories/").content.decode()
    assert "PressStoryMarker" in html
    assert "DevlogStoryMarker" in html


def test_other_tag_pages_use_the_tag_name(logbook_site, client):
    call_command("apply_design_system", username=logbook_site.username)
    _published_story(logbook_site, "patch-2", "PatchStoryMarker", "Patch Notes")
    client.post(reverse("set_language"), {"language": "en", "next": "/stories/"})
    html = client.get("/stories/tag/patch-notes/").content.decode()
    assert "<h1>Patch Notes</h1>" in html
    assert "PatchStoryMarker" in html


def test_press_tag_page_includes_the_press_category(logbook_site, client):
    call_command("apply_design_system", username=logbook_site.username)
    config = StoriesConfig.objects.get(namespace="stories")
    category = PostCategory.objects.create(app_config=config)
    category.set_current_language("en")
    category.name = "Presse"
    category.slug = "presse"
    category.save()
    post = Post.objects.create(author=logbook_site, app_config=config)
    post.categories.add(category)
    content = PostContent.objects.with_user(logbook_site).create(
        post=post,
        language="en",
        slug="press-category",
        title="CategoryPressMarker",
    )
    Version.objects.get_for_content(content).publish(logbook_site)
    _published_story(logbook_site, "devlog-2", "OtherStoryMarker", "devlog")
    client.post(reverse("set_language"), {"language": "en", "next": "/stories/"})
    html = client.get("/stories/tag/presse/").content.decode()
    assert html.count("CategoryPressMarker") >= 1
    assert "OtherStoryMarker" not in html


@pytest.fixture
def two_paths(logbook_site):
    """Like the live site: /logbuch/ in German, /stories/ in English."""
    call_command("apply_design_system", username=logbook_site.username)
    PageUrl.objects.filter(page__reverse_id="stories", language="de").update(
        slug="logbuch",
        path="logbuch",
    )
    reload_urlconf()
    yield logbook_site
    reload_urlconf()


def translated_story(user, **slugs):
    post = Post.objects.create(
        author=user,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    post.tags.add("Presse")
    urls = {}
    for language, slug in slugs.items():
        content = PostContent.objects.with_user(user).create(
            post=post,
            language=language,
            slug=slug,
            title=f"Marker {language}",
        )
        Version.objects.get_for_content(content).publish(user)
    for language in slugs:
        content = PostContent.objects.get(post=post, language=language)
        urls[language] = content.get_absolute_url(language=language)
    return urls


def visit(path, language):
    return Client(headers={"accept-language": language}).get(path)


@pytest.mark.parametrize(("sender", "reader"), [("en", "de"), ("de", "en")])
@pytest.mark.parametrize("german_slug", ["devlog-9", "stationen"])
def test_shared_story_link_works_in_both_languages(
    two_paths,
    sender,
    reader,
    german_slug,
):
    urls = translated_story(two_paths, en="devlog-9", de=german_slug)
    assert urls["de"].startswith("/logbuch/")
    assert urls["en"].startswith("/stories/")
    response = visit(f"{urls[sender]}?utm=x", reader)
    assert response.status_code == HTTPStatus.FOUND
    assert response["Location"] == f"{urls[reader]}?utm=x"
    assert "Accept-Language" in response["Vary"]
    assert "Cookie" in response["Vary"]
    page = visit(urls[reader], reader)
    assert page.status_code == HTTPStatus.OK
    assert f"Marker {reader}" in page.content.decode()


def test_untranslated_story_is_shown_in_its_own_language(two_paths):
    urls = translated_story(two_paths, de="nur-deutsch")
    client = Client(headers={"accept-language": "en"})
    response = client.get(urls["de"])
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    assert "Marker de" in html
    assert '<html lang="de"' in html
    assert response["Content-Language"] == "de"
    # The visitor keeps reading English everywhere else.
    assert '<html lang="en"' in client.get("/").content.decode()


@pytest.mark.parametrize(
    "path",
    ["", "tag/presse/", "tag/presse/feed/", "feed/", "2026/", "2026/11/"],
)
def test_overview_tag_and_feed_links_work_in_both_languages(two_paths, path):
    translated_story(two_paths, en="devlog-9", de="devlog-9")
    for source, reader, target in [
        ("stories", "de", "logbuch"),
        ("logbuch", "en", "stories"),
    ]:
        response = visit(f"/{source}/{path}", reader)
        assert response.status_code == HTTPStatus.FOUND
        assert response["Location"].endswith(f"/{target}/{path}")
        assert visit(f"/{target}/{path}", reader).status_code == HTTPStatus.OK


@pytest.mark.parametrize("language", ["de", "en"])
def test_unknown_and_unpublished_stories_stay_missing(two_paths, language):
    post = Post.objects.create(
        author=two_paths,
        app_config=StoriesConfig.objects.get(namespace="stories"),
    )
    PostContent.objects.with_user(two_paths).create(
        post=post,
        language="de",
        slug="geheimer-entwurf",
        title="SecretDraftMarker",
    )
    for path in [
        "/stories/2026/11/13/gibt-es-nicht/",
        "/logbuch/2026/11/13/gibt-es-nicht/",
        "/logbuch/2026/11/13/geheimer-entwurf/",
        "/stories/category/gibt-es-nicht/",
        "/gibt-es-nicht/",
    ]:
        response = visit(path, language)
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert b"SecretDraftMarker" not in response.content


@pytest.mark.parametrize(
    ("language", "path", "notice"),
    [
        ("de", "/logbuch/tag/presse/", "Noch keine Presseartikel"),
        ("en", "/stories/tag/presse/", "No press coverage yet"),
        ("de", "/logbuch/tag/patch-notes/", "Hier ist noch nichts"),
    ],
)
def test_empty_tag_page_explains_itself(two_paths, language, path, notice):
    response = visit(path, language)
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    assert notice in html
    assert 'id="logbook-search"' not in html
