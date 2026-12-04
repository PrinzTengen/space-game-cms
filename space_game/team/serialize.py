"""JSON shapes of team objects, shared by the API and the event feed."""

import hashlib

from django.conf import settings
from django.urls import NoReverseMatch
from django.urls import reverse

from space_game.team import links
from space_game.team.models import Person
from space_game.team.models import Responsibility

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
    "color",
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
        "responsibilities": [
            responsibility_data(item) for item in person.responsibilities.all()
        ],
        "review": {
            "kind": person.review_kind,
            "reviewing_by": person.reviewing_by or None,
            "reviewing_at": (
                person.reviewing_at.isoformat() if person.reviewing_at else None
            ),
            "submitted_at": (
                person.changes_submitted_at.isoformat()
                if person.changes_submitted_at
                else None
            ),
        },
        "pending_changes": pending_data(person),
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


def responsibility_data(item):
    return {
        "key": item.key,
        "label_de": item.label_de,
        "label_en": item.label_en,
        "order": item.order,
        "active": item.active,
    }


def person_values(person):
    """The reviewable values of the live profile."""
    return {
        "display_name": person.display_name,
        "bio_de": person.bio_de,
        "bio_en": person.bio_en,
        "links": [[link.platform, link.url] for link in person.links.all()],
        "responsibilities": [item.key for item in person.responsibilities.all()],
    }


def _readable(name, value):
    if name == "links":
        return [{"platform": platform, "url": url} for platform, url in value]
    if name == "responsibilities":
        labels = dict(
            Responsibility.objects.filter(key__in=value).values_list(
                "key",
                "label_de",
            ),
        )
        return [{"key": key, "label_de": labels.get(key, key)} for key in value]
    return value


def pending_data(person):
    """Changes waiting for review as {field: {"old", "new"}}, or None."""
    if not person.has_pending_changes:
        return None
    current = person_values(person)
    fields = {
        name: {
            "old": _readable(name, current[name]),
            "new": _readable(name, value),
        }
        for name, value in person.pending_changes.items()
    }
    if person.pending_image_source:
        fields["image"] = {
            "old": image_data(
                person.image if person.shows_image else None,
                person.image_source,
            ),
            "new": image_data(
                person.pending_image if person.pending_image_source != "none" else None,
                person.pending_image_source,
            ),
        }
    return fields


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
