"""Roadmap and crew list components, CTA anchors and crew colours."""

import re
from http import HTTPStatus

import pytest
from cms.api import add_plugin
from cms.models import PageContent
from cms.plugin_pool import plugin_pool
from django.core.exceptions import ValidationError
from django.core.management import call_command
from djangocms_versioning.models import Version

from space_game.team.models import Section
from space_game.team.models import TeamPage
from space_game.theme.palette import DEFAULT_COLOR
from space_game.theme.palette import safe_color
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def site_user():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    return user


def home_draft(user):
    home = PageContent.objects.get(page__is_home=True, language="en")
    draft = Version.objects.get_for_content(home).copy(user)
    return draft, draft.content.get_placeholders().get(slot="content")


def add(placeholder, plugin_type, target=None, **config):
    return add_plugin(placeholder, plugin_type, "en", target=target, config=config)


def test_roadmap_renders_grouped_children_with_funnels(site_user, client):
    draft, placeholder = home_draft(site_user)
    roadmap = add(
        placeholder,
        "SpaceGameRoadmapPlugin",
        overview_label="At a glance",
        steps_label="The course in eight steps",
        footnote="Work in progress.",
        footnote_link_text="Discord",
        footnote_url="https://discord.gg/example",
    )
    # Added out of display order: the template groups them by type.
    add(
        placeholder,
        "SpaceGameRoadmapInfoPlugin",
        roadmap,
        title="Dates",
        text="Dec 17",
    )
    add(
        placeholder,
        "SpaceGameRoadmapStepPlugin",
        roadmap,
        phase="Now",
        title="Christmas update",
        items="Bookmarks\n\nNew ships",
        state="now",
        color="#598cff",
        anchor="christmas",
        more_text="All details",
        more_url="https://test.example/board/",
    )
    crew = add(
        placeholder,
        "SpaceGameRoadmapCrewPlugin",
        roadmap,
        title="The crew",
        text="Everyone joins a crew.",
        color="#62f568",
    )
    add(
        placeholder,
        "SpaceGameCrewPlugin",
        crew,
        name="Shipyard",
        task="Ships",
        color="#62f568",
    )
    add(
        placeholder,
        "SpaceGameRoadmapTilePlugin",
        roadmap,
        eyebrow="Now",
        title="Christmas board",
        url="https://test.example/board/",
        color="#598cff",
        icon="board",
        funnel_to_step="christmas",
    )
    add(
        placeholder,
        "SpaceGameRoadmapTilePlugin",
        roadmap,
        title="Linkless tile",
        color="#62f568",
    )
    draft.publish(site_user)

    response = client.get("/")
    assert response.status_code == HTTPStatus.OK
    html = response.content.decode()
    order = [
        html.index(marker)
        for marker in ("data-rm-crew", "rm-hub", "rm-road", "rm-info")
    ]
    assert order == sorted(order)
    assert '<li style="--t: #62f568"><b>Shipyard</b>Ships</li>' in html
    assert 'data-rm-to-step="christmas"' in html
    assert 'id="christmas" data-rm-step="christmas"' in html
    assert "rm-step rm-now" in html
    assert html.count("<li>Bookmarks</li>") == 1
    assert "<li></li>" not in html
    # djLint puts each attribute on its own line, so allow any whitespace between them.
    assert re.search(
        r'href="https://test\.example/board/"\s+rel="noopener">All details →</a>',
        html,
    )
    assert "Work in progress." in html
    # A tile without a link is a plain box: no anchor, no arrow.
    assert re.search(r'<a class="rm-tile"\s+href="https://test\.example/board/"', html)
    assert re.search(r'<div class="rm-tile"\s+style="--c: #62f568"', html)
    assert html.count('class="rm-go"') == 1


def test_roadmap_rejects_unsafe_links_and_colours(site_user):
    form_class = plugin_pool.get_plugin("SpaceGameRoadmapTilePlugin").form
    form = form_class(
        data={
            "title": "Bad",
            "url": "javascript:alert(1)",
            "color": "red;background:url(x)",
        },
    )
    assert not form.is_valid()
    assert "url" in form.errors
    assert "color" in form.errors
    assert safe_color("red;}") == DEFAULT_COLOR
    assert safe_color("#ff7eb6") == "#ff7eb6"


def test_crew_list_and_cta_anchor(site_user, client):
    draft, placeholder = home_draft(site_user)
    crews = add(
        placeholder,
        "SpaceGameCrewListPlugin",
        eyebrow="Crews",
        title="Ten crews on board",
        intro="Everyone joins a crew.",
        anchor="crews",
    )
    add(
        placeholder,
        "SpaceGameCrewPlugin",
        crews,
        name="Security",
        task="Testing",
        color="#ff7eb6",
    )
    add(
        placeholder,
        "SpaceGameCTAPlugin",
        title="Want to build with us?",
        anchor="mitmachen",
    )
    draft.publish(site_user)

    html = client.get("/").content.decode()
    assert 'id="crews"' in html
    assert '<li style="--t: #ff7eb6"><b>Security</b>Testing</li>' in html
    assert 'id="mitmachen"' in html


def test_download_info_keeps_paragraphs(site_user, client):
    draft, placeholder = home_draft(site_user)
    add(
        placeholder,
        "SpaceGameDownloadInfoPlugin",
        title="Free forever",
        description="First paragraph.\n\nSecond paragraph.",
    )
    draft.publish(site_user)
    html = client.get("/").content.decode()
    assert "<p>First paragraph.</p>" in html
    assert "<p>Second paragraph.</p>" in html


def test_section_colour_is_limited_to_the_palette():
    section = Section(team_page=TeamPage.current(), key="shipyard", color="#62f568")
    section.full_clean()
    section.color = "#123456"
    with pytest.raises(ValidationError):
        section.full_clean()
