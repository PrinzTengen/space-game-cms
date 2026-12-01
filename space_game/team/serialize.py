"""JSON shapes of team objects, shared by the API and the event feed."""

import hashlib

from django.conf import settings
from django.urls import NoReverseMatch
from django.urls import reverse

from space_game.team import links
from space_game.team.models import Person

PAGE_TEXT_FIELDS = [
    f"{name}_{language}"
    for name in (
        "hero_eyebrow",
        "hero_title",
        "hero_text",
        "hero_image_alt",
        "seo_title",
        "meta_description",
        "empty_text",
    )
    for language in ("de", "en")
]
SECTION_FIELDS = [
    "key",
    "title_de",
    "title_en",
    "intro_de",
    "intro_en",
    "order",
    "layout",
    "visible",
    "discord_role_id",
]
ROLE_FIELDS = ["key", "label_de", "label_en", "order", "discord_role_id"]


def absolute(url):
    if not url or url.startswith(("http://", "https://")):
        return url or None
    return settings.TEAM_PUBLIC_URL + url


def etag(obj):
    stamp = f"{obj.pk}:{obj.updated.isoformat()}"
    return '"' + hashlib.sha256(stamp.encode()).hexdigest()[:20] + '"'


def page_url():
    try:
        return absolute(reverse("team:index"))
    except NoReverseMatch:
        return None


def image_data(image, source=None):
    data = {"url": absolute(image.url) if image else None}
    if source is not None:
        data["source"] = source
    return data


def person_ref(person):
    return {
        "discord_id": person.discord_id,
        "slug": person.slug,
        "display_name": person.display_name,
    }


def person_data(person):
    return {
        **person_ref(person),
        "discord_name": person.discord_name,
        "status": person.status,
        "visible": person.status == Person.ACTIVE,
        "bio_de": person.bio_de,
        "bio_en": person.bio_en,
        "image": image_data(
            person.image if person.shows_image else None,
            person.image_source,
        ),
        "tags": person.tags,
        "links": [
            {
                "platform": link.platform,
                "label": links.PLATFORMS[link.platform].label,
                "url": link.url,
            }
            for link in person.links.all()
        ],
        "memberships": [
            {
                "section": membership.section.key,
                "section_title": str(membership.section),
                "role": membership.role.key if membership.role else None,
                "role_label": (
                    membership.role.label_en or membership.role.label_de
                    if membership.role
                    else None
                ),
                "order": membership.order,
            }
            for membership in person.memberships.select_related("section", "role")
        ],
        "reviewed_by": person.reviewed_by,
        "reviewed_at": person.reviewed_at.isoformat() if person.reviewed_at else None,
        "review_note": person.review_note,
        "created": person.created.isoformat(),
        "updated": person.updated.isoformat(),
        "etag": etag(person),
    }


def role_data(role):
    return {field: getattr(role, field) for field in ROLE_FIELDS}


def section_data(section):
    return {
        **{field: getattr(section, field) for field in SECTION_FIELDS},
        "is_default": section.is_default,
        "roles": [role_data(role) for role in section.roles.all()],
        "member_count": section.memberships.count(),
    }


def page_data(page):
    return {
        **{field: getattr(page, field) for field in PAGE_TEXT_FIELDS},
        "hero_image": image_data(page.hero_image),
        "default_section": (
            page.default_section.key if page.default_section_id else None
        ),
        "auto_approve": page.auto_approve,
        "url": page_url(),
        "updated": page.updated.isoformat(),
        "etag": etag(page),
    }
