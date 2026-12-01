"""Cookie Love consent setup that lists the cookies this website really sets."""

from cms.models import Page
from django.conf import settings
from django.db import transaction
from djangocms_cookie_love.constants import COOKIE_NAME
from djangocms_cookie_love.models import Cookie
from djangocms_cookie_love.models import CookieConsentConfig
from djangocms_cookie_love.models import CookieGroup

from space_game.theme.design import catalog

# Banner texts are rendered from design_content.json (DE/EN, see the
# djangocms_cookie_love template overrides); the English copy is stored here so
# the admin and the consent snapshots show what visitors read.
ESSENTIAL = "essential"


def essential_cookies():
    """Slug and technical name of every cookie the site sets without consent."""
    return [
        ("sessionid", settings.SESSION_COOKIE_NAME),
        ("csrftoken", settings.CSRF_COOKIE_NAME),
        ("consent", COOKIE_NAME),
        ("language", settings.LANGUAGE_COOKIE_NAME),
        ("messages", "messages"),
    ]


def _legal_page(reverse_id):
    return Page.objects.filter(site_id=settings.SITE_ID, reverse_id=reverse_id).first()


@transaction.atomic
def install_cookie_consent():
    """Create the active banner configuration; editors own an existing one."""
    if CookieConsentConfig.get_active():
        return False
    strings = catalog()["strings"]["en"]["cookie"]
    config = CookieConsentConfig.objects.create(
        title=strings["title"],
        description=strings["text"],
        position="bottom",
        accept_all_label=strings["accept"],
        reject_all_label=strings["reject"],
        settings_label=strings["settings"],
        save_label=strings["save"],
        privacy_policy_page=_legal_page("privacy"),
        privacy_policy_url=settings.SG_PRIVACY_URL,
        imprint_page=_legal_page("imprint"),
        imprint_url=settings.SG_IMPRINT_URL,
    )
    # Group slugs are unique across configurations, so reuse an older group.
    group, _ = CookieGroup.objects.update_or_create(
        slug=ESSENTIAL,
        defaults={
            "config": config,
            "name": strings["groups"][ESSENTIAL]["name"],
            "description": strings["groups"][ESSENTIAL]["description"],
            "is_required": True,
            "is_default_enabled": True,
            "order": 0,
            "cookies": [],
        },
    )
    for order, (slug, name) in enumerate(essential_cookies()):
        item = strings["cookies"][slug]
        Cookie.objects.update_or_create(
            group=group,
            slug=slug,
            defaults={
                "name": name,
                "provider": item["provider"],
                "duration": item["duration"],
                "purpose": item["purpose"],
                "is_required": True,
                "order": order,
            },
        )
    # The initial version was snapshotted before the groups existed.
    version = config.get_current_version()
    version.snapshot = config.create_snapshot()
    version.save(update_fields=["snapshot"])
    return True
