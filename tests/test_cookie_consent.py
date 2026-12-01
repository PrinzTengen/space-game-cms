"""Cookie Love banner: real cookie list, DE/EN copy and the theme markup."""

from http import HTTPStatus

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from djangocms_cookie_love.models import CookieConsentConfig
from djangocms_cookie_love.models import CookieGroup

from space_game.theme.design import catalog
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def site():
    user = UserFactory(is_superuser=True, is_staff=True)
    # Installs the DE/EN pages and, as its last step, the cookie banner.
    call_command("apply_design_system", username=user.username)
    return user


def home(client, lang="en"):
    client.post(reverse("set_language"), {"language": lang, "next": "/"})
    response = client.get("/", HTTP_ACCEPT_LANGUAGE=lang)
    assert response.status_code == HTTPStatus.OK
    return response.content.decode()


def test_install_lists_the_cookies_the_site_sets(site):
    config = CookieConsentConfig.get_active()
    assert config.position == "bottom"
    assert list(config.cookie_groups.values_list("slug", flat=True)) == ["essential"]
    group = config.cookie_groups.get()
    assert group.is_required
    names = list(group.cookie_items.values_list("name", flat=True))
    assert names == [
        "sessionid",
        "csrftoken",
        "cookie_love_consent",
        "django_language",
        "messages",
    ]
    assert all(group.cookie_items.values_list("is_required", flat=True))
    snapshot = config.get_current_version().snapshot
    assert snapshot["cookie_groups"][0]["cookies"][0]["name"] == "sessionid"


def test_install_keeps_an_existing_configuration(site):
    config = CookieConsentConfig.get_active()
    config.title = "Edited"
    config.save()
    call_command("install_cookie_consent")
    assert CookieConsentConfig.objects.get().title == "Edited"


@pytest.mark.parametrize("lang", ["en", "de"])
def test_banner_uses_theme_copy_per_language(site, client, lang):
    strings = catalog()["strings"][lang]
    html = home(client, lang)
    assert 'id="cookie-love-banner"' in html
    assert 'id="cookie-love-settings"' in html
    for key in ("title", "text", "legal", "ok", "details", "always"):
        assert strings["cookie"][key] in html
    # Only essential cookies: an information banner, no consent choice.
    assert strings["cookie"]["accept"] not in html
    assert 'data-cl-action="accept-all"' not in html
    assert strings["cookie"]["groups"]["essential"]["name"] in html
    assert strings["cookie"]["cookies"]["sessionid"]["purpose"] in html
    assert strings["foot"]["cookies"] in html


def test_banner_keeps_the_hooks_cookie_love_js_needs(site, client):
    html = home(client)
    for hook in (
        'data-cl-action="reject"',
        'data-cl-action="settings"',
        'data-cl-action="close-settings"',
        'class="cl-toggle__input"',
        "cl-cookie-item__checkbox",
        'class="cl-modal__dialog"',
        f'data-consent-url="{reverse("cookie_love:api_consent")}"',
    ):
        assert hook in html
    assert "djangocms_cookie_love/js/cookie-love.js" in html
    # The theme SCSS replaces the package's light stylesheet.
    assert "djangocms_cookie_love/css/cookie-love.css" not in html


def test_legal_links_appear_once_configured(site, client, settings):
    # Installed with the monkey.cab imprint and privacy policy by default.
    html = home(client)
    assert 'href="https://monkey.cab/datenschutz.html"' in html
    assert 'href="https://monkey.cab/impressum.html"' in html
    config = CookieConsentConfig.get_active()
    config.privacy_policy_url = ""
    config.imprint_url = ""
    config.save()
    assert "cl-banner__links" not in home(client)
    config.privacy_policy_url = "https://example.com/privacy"
    config.save()
    assert 'href="https://example.com/privacy"' in home(client)


def test_optional_group_switches_to_consent_buttons(site, client):
    CookieGroup.objects.create(
        config=CookieConsentConfig.get_active(),
        name="Analytics",
        slug="analytics",
        description="Counts visits.",
        order=1,
    )
    strings = catalog()["strings"]["de"]["cookie"]
    html = home(client, "de")
    # Groups without catalog copy show their admin texts.
    assert "Analytics" in html
    assert "Counts visits." in html
    assert 'id="cl-toggle-analytics"' in html
    for key in ("consent_title", "consent_text", "accept", "reject", "save"):
        assert strings[key] in html
    assert strings["legal"] not in html
    assert 'data-cl-action="accept-all"' in html
    assert 'data-cl-action="save-settings"' in html


def test_reject_records_only_essential_consent(site):
    client = Client(enforce_csrf_checks=True)
    response = client.get("/")
    response = client.post(
        reverse("cookie_love:api_consent"),
        data={"accepted_groups": [], "consent_method": "banner_reject"},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=str(response.context["csrf_token"]),
    )
    assert response.status_code == HTTPStatus.CREATED, response.content
    assert response.json()["accepted_groups"] == ["essential"]
