"""Site copy of 01.12.2026: install command, new components and page titles."""

import re
from http import HTTPStatus

import pytest
from cms.models import Page
from cms.models import PageContent
from django.core.management import call_command
from djangocms_stories.cms_appconfig import StoriesConfig
from djangocms_stories.models import PostCategory
from djangocms_versioning.constants import PUBLISHED
from PIL import Image as PILImage

from space_game.theme import content_2026_12 as content
from space_game.theme.management.commands.install_content_2026_12 import image_names
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
ROADMAP_STEPS = 8
ABOUT_IMAGES = 3


@pytest.fixture
def images(tmp_path):
    for name in set(image_names([spec.placeholders for spec in content.PAGES])):
        PILImage.new("RGB", (16, 9), "navy").save(tmp_path / name, "WEBP")
    return tmp_path


@pytest.fixture
def installed(images):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    call_command("install_content_2026_12", username=user.username, images=str(images))
    return user


def page_html(client, path, language):
    client.cookies.clear()  # the language cookie of the last request would win
    response = client.get(path, headers={"accept-language": language})
    assert response.status_code == HTTPStatus.OK, path
    return response.content.decode()


def test_every_page_is_published_in_both_languages(installed):
    for spec in content.PAGES:
        for language in ("de", "en"):
            assert PageContent.admin_manager.filter(
                page__reverse_id=spec.key,
                language=language,
                versions__state=PUBLISHED,
            ).exists() or spec.key in {"home", "contributor"}, (spec.key, language)


def test_menu_follows_the_content_order(installed):
    keys = {spec.key: spec for spec in content.PAGES}
    titles = []
    for page in Page.objects.order_by("path"):
        page_content = PageContent.objects.filter(page=page, language="de").first()
        if page_content is not None:
            titles.append(page_content.menu_title or page_content.title)
    expected = [keys[key].menu_title.de for key in content.MENU_ORDER]
    assert [title for title in titles if title in expected] == expected


def test_pages_show_the_new_copy(installed, client):
    home = page_html(client, "/", "de")
    assert "Hier bestimmen die Spieler." in home
    assert "Abbauen. Handeln. Erkunden. Kämpfen." in home
    assert "<title>Space Game – ein Weltraum-MMO aus der Community</title>" in " ".join(
        home.split(),
    ).replace("<title> ", "<title>").replace(" </title>", "</title>")

    about = page_html(client, "/about/", "de")
    assert "Ruhig, taktisch, und der Markt gehört den Spielern." in about
    assert '<h2 class="h5 mb-3">Live auf Twitch</h2>' in about
    assert "Donnerstags, 18–21 Uhr" in about

    about_en = page_html(client, "/about/", "en")
    assert "<p>The streams are in German.</p>" in about_en

    roadmap = page_html(client, "/roadmap/", "de")
    assert "Der Kurs in acht Schritten" in roadmap
    assert 'id="weihnachten"' in roadmap
    assert roadmap.count('class="rm-step') == ROADMAP_STEPS

    download = page_html(client, "/download/", "en")
    assert "Download · Mac · Intel ↓" in download
    assert "Seasons and resets" in download


def test_titles_that_name_the_site_get_no_suffix(installed, client):
    html = " ".join(page_html(client, "/faq/", "de").split())
    assert "<title> System &amp; FAQ – Space Game </title>" in html
    assert "| Space Game" not in html.split("</title>")[0]


def test_press_redirects_to_the_press_tag_list(installed, client):
    client.cookies.clear()
    response = client.get("/presse/", headers={"accept-language": "en"})
    assert response.status_code == HTTPStatus.FOUND
    assert response["Location"].endswith("/stories/tag/presse/")


def test_running_twice_keeps_one_set_of_plugins(installed, images, client):
    call_command(
        "install_content_2026_12",
        username=installed.username,
        images=str(images),
    )
    html = page_html(client, "/about/", "de")
    assert html.count("Lust, mitzubauen?") == 1


def test_about_text_sections_show_images_beside_the_text(installed, client):
    html = page_html(client, "/about/", "de")
    assert html.count('<figure class="sg-split-media') == ABOUT_IMAGES
    assert html.count('class="sg-split sg-split-left"') == 1
    assert 'alt="Ein Bergbauschiff feuert' in html


def test_install_single_page_keeps_other_pages(installed):
    def published(key):
        return PageContent.admin_manager.get(
            page__reverse_id=key,
            language="de",
            versions__state=PUBLISHED,
        )

    faq_before = published("faq").pk
    about_before = published("about").pk
    # Every image is imported now, so no image folder is needed.
    call_command("install_content_2026_12", username=installed.username, page=["about"])
    assert published("faq").pk == faq_before
    assert published("about").pk != about_before


def nav_current(html):
    """Menu titles of the main navigation marked as the open page."""
    nav = html[html.index("<nav") : html.index("</nav>")]
    return re.findall(r'aria-current="page"[^>]*>([^<]+)</a>', nav)


@pytest.mark.parametrize(
    ("path", "language", "title"),
    [
        ("/stories/", "de", "Logbuch"),
        ("/stories/", "en", "Logbook"),
        ("/stories/tag/presse/", "de", "Presse"),
        ("/stories/tag/presse/", "en", "Press"),
    ],
)
def test_menu_underlines_logbook_and_press(installed, client, path, language, title):
    # A category without a German name falls back to /stories/ in the menu
    # and used to steal the highlight from the Logbuch page.
    category = PostCategory.objects.create(app_config=StoriesConfig.objects.first())
    category.set_current_language("en")
    category.name = "Presse"
    category.slug = "presse"
    category.save()
    assert nav_current(page_html(client, path, language)) == [title]
