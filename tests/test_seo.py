"""sitemap.xml, robots.txt, llms.txt and the meta tags of a page."""

import re
from datetime import timedelta
from html import unescape
from http import HTTPStatus
from io import BytesIO
from pathlib import Path

import pytest
from cms.models import PageContent
from django.conf import settings as django_settings
from django.contrib.sites.models import Site
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.utils.timezone import now
from djangocms_stories.cms_appconfig import StoriesConfig
from djangocms_stories.models import Post
from djangocms_stories.models import PostContent
from djangocms_versioning.models import Version
from filer.models import Image
from PIL import Image as PILImage

from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def cms_site():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    return user


def publish_story(user, title, slug, *, publish=True, **post_fields):
    post = Post.objects.create(
        author=user,
        app_config=StoriesConfig.objects.get(namespace="stories"),
        **post_fields,
    )
    content = PostContent.objects.with_user(user).create(
        post=post,
        language="en",
        title=title,
        slug=slug,
        meta_description=f"About {title}",
    )
    if publish:
        Version.objects.get_for_content(content).publish(user)
    return content


def test_sitemap_lists_published_pages_and_stories(cms_site, client):
    published = publish_story(cms_site, "First mission", "first-mission")
    publish_story(cms_site, "Secret draft", "secret-draft", publish=False)
    publish_story(
        cms_site,
        "Future launch",
        "future-launch",
        date_published=now() + timedelta(days=3),
    )

    origin = f"https://{Site.objects.get_current().domain}"
    response = client.get("/sitemap.xml")
    assert response.status_code == HTTPStatus.OK
    assert response["Content-Type"].startswith("application/xml")
    body = response.content.decode()
    assert f"<loc>{origin}/</loc>" in body
    assert f"<loc>{origin}/about/</loc>" in body
    assert f"<loc>{origin}/stories/</loc>" in body
    assert f"<loc>{origin}{published.get_absolute_url()}</loc>" in body
    assert "secret-draft" not in body
    assert "future-launch" not in body
    assert body.count(f"<loc>{origin}/about/</loc>") == 1


def test_robots_txt_points_to_the_sitemap(client, settings):
    settings.ADMIN_URL = "hidden-control-room/"
    origin = f"https://{Site.objects.get_current().domain}"
    response = client.get("/robots.txt")
    assert response.status_code == HTTPStatus.OK
    assert response["Content-Type"] == "text/plain; charset=utf-8"
    body = response.content.decode()
    assert body.startswith("User-agent: *\n")
    assert "Disallow: /api/\n" in body
    assert f"Sitemap: {origin}/sitemap.xml" in body
    assert "hidden-control-room" not in body


def test_llms_txt_summarises_pages_and_stories(cms_site, client):
    story = publish_story(cms_site, "First mission", "first-mission")
    publish_story(cms_site, "Secret draft", "secret-draft", publish=False)

    origin = f"https://{Site.objects.get_current().domain}"
    response = client.get("/llms.txt")
    assert response.status_code == HTTPStatus.OK
    assert response["Content-Type"] == "text/plain; charset=utf-8"
    body = response.content.decode()
    assert body.startswith("# Space Game\n\n> ")
    assert "## Pages" in body
    assert f"]({origin}/about/)" in body
    assert "## Stories" in body
    assert (
        f"- [First mission]({origin}{story.get_absolute_url()}): About First mission"
    ) in body
    assert "Secret draft" not in body


PUBLIC = "https://space-game.gg"


@pytest.fixture
def public_domain(settings):
    settings.META_SITE_PROTOCOL = "https"
    site = Site.objects.get_current()
    site.domain = "space-game.gg"
    site.save()
    Site.objects.clear_cache()
    yield
    Site.objects.clear_cache()


@pytest.mark.parametrize("path", ["/sitemap.xml", "/robots.txt", "/llms.txt"])
def test_crawler_files_name_the_public_domain(
    cms_site,
    public_domain,
    client,
    settings,
    path,
):
    """The request arrives over HTTP on the IP address, the links must not."""
    settings.ALLOWED_HOSTS = ["localhost"]
    publish_story(cms_site, "First mission", "first-mission")
    body = client.get(path, headers={"host": "localhost:8080"}).content.decode()
    assert f"{PUBLIC}/" in body
    assert "localhost" not in body
    assert "http://space-game.gg" not in body


def test_feed_uses_the_scheme_reported_by_the_proxy(
    cms_site,
    public_domain,
    client,
    settings,
):
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    story = publish_story(cms_site, "First mission", "first-mission")
    response = client.get("/stories/feed/", headers={"x-forwarded-proto": "https"})
    assert response.status_code == HTTPStatus.OK
    body = response.content.decode()
    assert f"<link>{PUBLIC}{story.get_absolute_url()}</link>" in body
    assert "http://space-game.gg" not in body


def test_proxy_and_deploy_keep_https_and_the_domain():
    root = Path(django_settings.BASE_DIR)
    proxy = (root / "compose/production/nginx/proxy.conf").read_text("utf-8")
    assert "proxy_set_header X-Forwarded-Proto $forwarded_proto;" in proxy
    assert "proxy_set_header X-Forwarded-Proto $scheme;" not in proxy
    deploy = (root / "deploy/deploy.ps1").read_text("utf-8-sig")
    assert '[string]$Domain = "space-game.gg"' in deploy
    assert "SITE_DOMAIN='$SiteDomain'" in deploy
    remote = (root / "deploy/remote-deploy.sh").read_text("utf-8")
    # A restored dump brings its own domain, so ours has to be set afterwards.
    assert remote.index("pg_restore -U") < remote.index("Site.objects.update_or_create")


def head(client, path):
    response = client.get(path)
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode().split("</head>")[0]
    tags = dict(
        re.findall(r'<meta (?:name|property)="([^"]+)"\s+content="([^"]*)"', html),
    )
    title = re.search(r"<title>(.*?)</title>", html, re.DOTALL)[1]
    return unescape(title), {key: unescape(value) for key, value in tags.items()}


def set_page(user, reverse_id, **fields):
    content = PageContent.objects.get(page__reverse_id=reverse_id, language="en")
    draft = Version.objects.get_for_content(content).copy(user)
    for key, value in fields.items():
        setattr(draft.content, key, value)
    draft.content.save()
    draft.publish(user)


def test_page_meta_uses_the_cms_fields(cms_site, public_domain, client):
    set_page(
        cms_site,
        "about",
        page_title='The "crew"',
        meta_description="Who builds <Space> Game?",
    )
    title, tags = head(client, "/about/")
    assert title == 'The "crew" | Space Game'
    assert tags["og:title"] == tags["twitter:title"] == title
    assert "Who builds" in tags["description"]
    assert tags["og:description"] == tags["description"]
    assert tags["og:url"] == f"{PUBLIC}/about/"
    assert tags["og:type"] == "website"
    assert tags["og:image"].startswith(f"{PUBLIC}/static/")
    assert "share-default" in tags["og:image"]
    assert tags["twitter:card"] == "summary_large_image"


@pytest.mark.parametrize("path", ["/", "/about/", "/stories/", "/stories/tag/x/"])
def test_meta_description_is_never_none(cms_site, client, path):
    title, tags = head(client, path)
    assert "Space Game" in title
    for key in ("description", "og:description", "twitter:description"):
        assert tags[key]
        assert tags[key] != "None"


def test_story_meta_has_title_description_and_image(cms_site, public_domain, client):
    buffer = BytesIO()
    PILImage.new("RGB", (1600, 900), "navy").save(buffer, "PNG")
    image = Image.objects.create(
        owner=cms_site,
        original_filename="cover.png",
        file=ContentFile(buffer.getvalue(), name="cover.png"),
    )
    story = publish_story(
        cms_site,
        "First mission",
        "first-mission",
        main_image=image,
    )
    client.get("/")  # loads the URLs of the logbook page created by the fixture
    title, tags = head(client, story.get_absolute_url())
    assert title == "First mission | Space Game"
    assert tags["og:title"] == title
    assert tags["og:description"] == "About First mission"
    assert tags["og:type"] == "article"
    assert tags["og:url"] == f"{PUBLIC}{story.get_absolute_url()}"
    assert "cover" in tags["og:image"]
    assert tags["og:image"].startswith("http")
    assert (tags["og:image:width"], tags["og:image:height"]) == ("1200", "630")
    assert "article:published_time" in tags


def test_error_pages_render_without_page_data(client):
    response = client.get("/does-not-exist/")
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert b"<title>Page not found</title>" in response.content
