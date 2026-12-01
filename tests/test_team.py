"""Team apphook page: link validation, sections with roles, approval, import."""

from http import HTTPStatus

import pytest
from cms.api import add_plugin
from cms.api import create_page
from cms.api import create_page_content
from cms.models import PageContent
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from djangocms_versioning.models import Version

from space_game.control.models import AuditEvent
from space_game.team import links
from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import PersonLink
from space_game.team.models import Responsibility
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamPage
from space_game.users.tests.factories import UserFactory


@pytest.mark.parametrize(
    ("platform", "value", "expected"),
    [
        ("instagram", "@mira", "https://www.instagram.com/mira"),
        ("Insta", "https://instagram.com/mira/", "https://instagram.com/mira"),
        ("github", "http://www.github.com/mira", "https://www.github.com/mira"),
        ("twitter", "mira", "https://x.com/mira"),
        ("itch", "mira", "https://mira.itch.io"),
        ("itch", "https://mira.itch.io/", "https://mira.itch.io/"),
        ("website", "mira.dev", "https://mira.dev/"),
        ("Linked In", "mira-keller", "https://www.linkedin.com/in/mira-keller"),
    ],
)
def test_links_are_normalized(platform, value, expected):
    assert links.normalize(platform, value) == expected


@pytest.mark.parametrize(
    ("platform", "value", "code"),
    [
        ("instagram", "https://evil.example/mira", "wrong_host"),
        ("instagram", "https://instagram.com/", "missing_profile"),
        ("website", "https://127.0.0.1/x", "private_host"),
        ("website", "https://localhost/x", "private_host"),
        ("website", "https://user:pw@site.dev", "credentials"),
        ("website", "javascript:alert(1)", "insecure"),
        ("website", "@mira", "handle_not_supported"),
        ("instagram", "bad handle!", "invalid_handle"),
        ("myspace", "x", "unknown_platform"),
        ("website", "https://" + "a" * 200 + ".dev", "too_long"),
    ],
)
def test_bad_links_have_codes_and_german_messages(platform, value, code):
    with pytest.raises(ValidationError) as caught:
        links.normalize(platform, value)
    assert caught.value.code == code
    german, english = links.messages_of(caught.value)
    assert german
    assert english
    assert german != english


def test_link_lines_and_lists():
    assert links.parse_line("Instagram https://instagram.com/mira") == (
        "instagram",
        "https://instagram.com/mira",
    )
    assert links.parse_line("github: mira") == ("github", "https://github.com/mira")
    assert links.parse_line("https://bsky.app/profile/mira.dev") == (
        "bluesky",
        "https://bsky.app/profile/mira.dev",
    )
    with pytest.raises(ValidationError) as caught:
        links.clean_links(
            [
                {"text": "Instagram @mira"},
                {"platform": "instagram", "value": "@other"},
                {"platform": "github", "value": "https://gitlab.com/mira"},
            ],
        )
    assert set(caught.value.error_dict) == {"links[1]", "links[2]"}
    with pytest.raises(ValidationError):
        links.clean_links(["website https://a.dev"] * (links.MAX_LINKS + 1))
    assert {item["key"] for item in links.platform_catalog()} >= {
        "instagram",
        "website",
    }


@pytest.fixture
def team():
    page = TeamPage.current()
    core = Section.objects.create(
        team_page=page,
        key="core",
        title_de="Kernteam",
        title_en="Core Team",
        order=0,
    )
    engineering = Section.objects.create(
        team_page=page,
        key="engineering",
        title_en="Engineering",
        intro_en="Builds the game.",
        order=1,
        layout="featured",
    )
    contributors = Section.objects.create(
        team_page=page,
        key="contributors",
        title_de="Mitwirkende",
        title_en="Contributors",
        order=2,
    )
    roles = {
        "lead": SectionRole.objects.create(
            section=engineering,
            key="lead",
            label_en="Team Lead",
            label_de="Teamleitung",
        ),
        "member": SectionRole.objects.create(
            section=engineering,
            key="member",
            label_en="Member",
            order=1,
        ),
        "contributor": SectionRole.objects.create(
            section=contributors,
            key="member",
            label_en="Member",
        ),
    }
    page.default_section = contributors
    page.hero_title_en = "Meet the team"
    page.hero_title_de = "Das Team"
    page.seo_title_en = "Team | Space Game"
    page.meta_description_en = "The people behind Space Game."
    page.save()
    return (
        page,
        {"core": core, "engineering": engineering, "contributors": contributors},
        roles,
    )


@pytest.fixture
def team_url(team):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    page = create_page(
        "Contributor",
        "cms/contributors.html",
        "en",
        slug="contributor",
        created_by=user,
        in_navigation=True,
        apphook="TeamApphook",
        apphook_namespace="team",
    )
    content = PageContent.admin_manager.get(page=page, language="en")
    Version.objects.get_for_content(content).publish(user)
    german = create_page_content(
        "de",
        "Mitwirkende",
        page,
        slug="contributor",
        template="cms/contributors.html",
        created_by=user,
    )
    Version.objects.get_for_content(german).publish(user)
    return "/contributor/"


@pytest.mark.django_db
def test_sections_roles_and_approval_on_the_page(team, team_url, client):
    _page, sections, roles = team
    lead = Person.objects.create(display_name="Ada Lead", status=Person.ACTIVE)
    Membership.objects.create(
        person=lead,
        section=sections["engineering"],
        role=roles["lead"],
    )
    Membership.objects.create(person=lead, section=sections["core"])
    member = Person.objects.create(
        display_name="Bo Member",
        status=Person.ACTIVE,
        bio_en="Writes shaders <b>fast</b>.",
    )
    member.responsibilities.add(
        Responsibility.objects.create(
            key="gfx",
            label_de="Grafik",
            label_en="Graphics",
        ),
    )
    PersonLink.objects.create(
        person=member,
        platform="instagram",
        url="https://instagram.com/bo",
    )
    Membership.objects.create(
        person=member,
        section=sections["engineering"],
        role=roles["member"],
    )
    pending = Person.objects.create(display_name="Cy Pending", discord_id="123")

    html = client.get(team_url).content.decode()
    assert "<title>" in html
    assert "Team | Space Game" in html
    assert 'content="The people behind Space Game."' in html
    assert "Meet the team" in html
    assert html.index("Core Team") < html.index("Engineering") < html.index("Team Lead")
    assert html.index("Team Lead") < html.index("Ada Lead", html.index("Engineering"))
    assert html.index("Ada Lead", html.index("Engineering")) < html.index("Bo Member")
    assert "Writes shaders &lt;b&gt;fast&lt;/b&gt;." in html
    assert "Graphics" in html
    assert 'href="https://instagram.com/bo"' in html
    assert "sg-team-featured" in html
    assert "sg-contributor-icon" in html  # no image: person icon
    assert "Cy Pending" not in html
    # Empty sections are not shown (the footer still links the page).
    assert 'id="team-contributors-title"' not in html

    pending.review(Person.ACTIVE, by="discord:42")
    assert pending.memberships.get().section == sections["contributors"]
    html = client.get(team_url).content.decode()
    assert "Cy Pending" in html
    assert 'id="team-contributors-title">Contributors</h2>' in html

    client.post(reverse("set_language"), {"language": "de", "next": team_url})
    german = client.get(team_url).content.decode()
    assert "Das Team" in german
    assert "Kernteam" in german
    assert "Teamleitung" in german
    assert "Grafik" in german
    assert "Writes shaders" in german  # bio falls back to English


@pytest.mark.django_db
def test_deleting_a_section_moves_its_only_members_to_default(team):
    _page, sections, roles = team
    solo = Person.objects.create(display_name="Solo", status=Person.ACTIVE)
    both = Person.objects.create(display_name="Both", status=Person.ACTIVE)
    Membership.objects.create(person=solo, section=sections["engineering"])
    Membership.objects.create(person=both, section=sections["engineering"])
    Membership.objects.create(person=both, section=sections["core"])
    sections["engineering"].delete()
    assert solo.memberships.get().section == sections["contributors"]
    assert solo.memberships.get().role == roles["contributor"]
    assert [m.section for m in both.memberships.all()] == [sections["core"]]


@pytest.mark.django_db
def test_membership_role_must_belong_to_its_section(team):
    _page, sections, roles = team
    person = Person.objects.create(display_name="Wrong")
    membership = Membership(person=person, section=sections["core"], role=roles["lead"])
    with pytest.raises(ValidationError):
        membership.full_clean()
    link = PersonLink(person=person, platform="github", url="@mira")
    link.full_clean(exclude=["url"])
    link.clean()
    assert link.url == "https://github.com/mira"


@pytest.mark.django_db
def test_install_team_imports_contributor_cards_and_attaches_apphook(client):
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    page = create_page(
        "Contributor",
        "cms/default.html",
        "de",
        slug="contributor",
        created_by=user,
        in_navigation=True,
    )
    Version.objects.get_for_content(
        PageContent.admin_manager.get(page=page, language="de"),
    ).publish(user)
    call_command("install_contributors", username=user.username)
    published = PageContent.objects.get(page=page, language="de")
    draft = Version.objects.get_for_content(published).copy(user)
    slot = draft.content.placeholders.get(slot="contributors")
    group = slot.get_plugins().get(plugin_type="SpaceGameContributorsPlugin")
    card = add_plugin(
        slot,
        "SpaceGameContributorPlugin",
        "de",
        target=group,
        config={
            "name": "Mira Keller",
            "bio_de": "Entwickelt Systeme.",
            "bio_en": "Develops game systems.",
            "github_url": "https://github.com/example",
        },
    )
    add_plugin(
        slot,
        "SpaceGameContributorRolePlugin",
        "de",
        target=card,
        config={"preset": "game"},
    )
    draft.publish(user)
    unpublished = Version.objects.get_for_content(
        PageContent.objects.get(page=page, language="de"),
    ).copy(user)
    slot = unpublished.content.placeholders.get(slot="contributors")
    add_plugin(
        slot,
        "SpaceGameContributorPlugin",
        "de",
        target=slot.get_plugins().get(plugin_type="SpaceGameContributorsPlugin"),
        config={"name": "Draft Only"},
    )

    call_command("install_team")
    call_command("install_team")  # idempotent
    person = Person.objects.get(display_name="Mira Keller")
    assert person.status == Person.ACTIVE
    assert Person.objects.get(display_name="Draft Only").status == Person.PENDING
    assert [r.key for r in person.responsibilities.all()] == ["game"]
    assert list(person.links.values_list("platform", "url")) == [
        ("github", "https://github.com/example"),
    ]
    team_page = TeamPage.current()
    assert team_page.default_section.key == "contributors"
    assert team_page.hero_title_de == "Die Menschen hinter Space Game"
    page.refresh_from_db()
    assert page.application_urls == "TeamApphook"

    response = client.get("/contributor/")
    assert response.status_code == HTTPStatus.OK
    assert b"Mira Keller" in response.content
    assert b"Develops game systems." in response.content
    assert b"Draft Only" not in response.content


@pytest.mark.django_db
def test_admin_pages_and_audit(team, client):
    _page, sections, _roles = team
    admin_user = UserFactory(is_superuser=True, is_staff=True)
    client.force_login(admin_user)
    for name in [
        "admin:team_person_changelist",
        "admin:team_person_add",
        "admin:team_section_changelist",
        "admin:team_teampage_changelist",
    ]:
        assert client.get(reverse(name)).status_code == HTTPStatus.OK, name
    response = client.get(
        reverse("admin:team_section_delete", args=[sections["contributors"].pk]),
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    person = Person.objects.create(display_name="Review me")
    client.post(
        reverse("admin:team_person_changelist"),
        {"action": "approve", "_selected_action": [person.pk]},
    )
    person.refresh_from_db()
    assert person.status == Person.ACTIVE
    assert admin_user.username in person.reviewed_by
    assert AuditEvent.objects.filter(
        model="team.person",
        action="update",
        actor=admin_user,
    ).exists()


@pytest.mark.django_db
def test_toolbar_menu_and_open_review_filter(team, team_url, client):
    admin_user = UserFactory(is_superuser=True, is_staff=True)
    client.force_login(admin_user)
    html = client.get(team_url + "?toolbar_on").content.decode()
    assert "Team-Seite" in html
    assert "Titel, Bild und SEO" in html
    assert reverse("admin:team_teampage_change", args=[team[0].pk]) in html

    Person.objects.create(display_name="Waiting")
    live = Person.objects.create(display_name="Live", status=Person.ACTIVE)
    Person.objects.create(
        display_name="Changed",
        status=Person.ACTIVE,
        pending_changes={"bio_de": "Neu"},
    )
    response = client.get(reverse("admin:team_person_changelist") + "?review=open")
    names = [person.display_name for person in response.context["cl"].result_list]
    assert sorted(names) == ["Changed", "Waiting"]
    assert live.display_name not in names
