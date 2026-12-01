"""Operations on the team page used by the bot API and the admin.

Each function validates its input, changes the models and emits a TeamEvent.
Errors are coded ValidationErrors from ``errors.team_error`` or ``links``.
"""

# ruff: noqa: EM101 - team_error() takes a message code, not a message

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db import models
from django.db import transaction
from django.utils.text import slugify

from space_game.team import images
from space_game.team import links
from space_game.team.errors import merged
from space_game.team.errors import team_error
from space_game.team.events import emit
from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import PersonLink
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamPage
from space_game.team.serialize import PAGE_TEXT_FIELDS
from space_game.team.serialize import page_data
from space_game.team.serialize import person_data
from space_game.team.serialize import person_ref
from space_game.team.serialize import section_data

SELF_FIELDS = {"display_name", "bio_de", "bio_en", "links"}
ADMIN_PERSON_FIELDS = SELF_FIELDS | {"discord_id", "discord_name", "tags"}
SECTION_INPUT = {
    "key",
    "title_de",
    "title_en",
    "intro_de",
    "intro_en",
    "order",
    "layout",
    "visible",
    "discord_role_id",
}
ROLE_INPUT = {"key", "label_de", "label_en", "order", "discord_role_id"}
PAGE_INPUT = {*PAGE_TEXT_FIELDS, "default_section", "auto_approve"}


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------


def _check_keys(data, allowed):
    if not isinstance(data, dict):
        raise team_error("invalid_type", field_name="body", expected="{…}")
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise team_error("unknown_fields", fields=", ".join(unknown))


def assign(obj, data, fields):
    """Set plain model fields from data with type and length checks."""
    errors = []
    for name in fields:
        if name not in data:
            continue
        value = data[name]
        field = obj._meta.get_field(name)  # noqa: SLF001
        try:
            setattr(obj, name, _coerce(field, name, value))
        except ValidationError as error:
            errors.append(error)
    if errors:
        raise merged(errors)


def _coerce(field, name, value):
    if isinstance(field, models.BooleanField):
        if not isinstance(value, bool):
            raise team_error("invalid_type", field=name, expected="true/false")
        return value
    if isinstance(field, models.PositiveIntegerField):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise team_error("invalid_type", field=name, expected="≥ 0")
        return value
    if isinstance(field, (models.CharField, models.TextField)):
        if value is None and field.null:
            return None
        if not isinstance(value, str):
            raise team_error("invalid_type", field=name, expected="text")
        value = value.strip()
        limit = field.max_length or _max_length(field)
        if limit and len(value) > limit:
            raise team_error("too_long", field=name, max=limit)
        if field.choices and value not in dict(field.choices):
            raise team_error("invalid_value", field=name)
        return value
    return value


def _max_length(field):
    for validator in field.validators:
        if getattr(validator, "code", "") == "max_length":
            return validator.limit_value
    return None


def full_clean(obj, exclude=()):
    try:
        obj.full_clean(exclude=list(exclude), validate_unique=False)
    except ValidationError as error:
        raise _with_fields(error) from None


def _with_fields(error):
    if not hasattr(error, "error_dict"):
        return error
    for name, items in error.error_dict.items():
        for item in items:
            if not getattr(item, "field", None):
                item.field = None if name == "__all__" else name
    return error


def _discord_id(value, field="discord_id"):
    value = "" if value is None else str(value).strip()
    if value and not (value.isdigit() and 15 <= len(value) <= 22):  # noqa: PLR2004
        raise team_error("invalid_value", field=field)
    return value or None


def _tags(value):
    if not isinstance(value, list) or not all(
        isinstance(tag, dict)
        and set(tag) <= {"de", "en"}
        and all(isinstance(text, str) and len(text) <= 40 for text in tag.values())  # noqa: PLR2004
        for tag in value
    ):
        raise team_error("invalid_value", field="tags")
    return [{key: text.strip() for key, text in tag.items()} for tag in value][:8]


def _links(value):
    if not isinstance(value, list):
        raise team_error("invalid_type", field="links", expected="[…]")
    return links.clean_links(value)


def _replace_links(person, cleaned):
    person.links.all().delete()
    for order, (platform, url) in enumerate(cleaned):
        PersonLink.objects.create(
            person=person,
            platform=platform,
            url=url,
            order=order,
        )


# ---------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------


def get_person(ref):
    """By Discord ID (digits) or slug."""
    ref = str(ref)
    lookup = {"discord_id": ref} if ref.isdigit() else {"slug": ref}
    person = Person.objects.filter(**lookup).first()
    if person is None:
        raise team_error("not_found", what=f"Person {ref}")
    return person


def _apply_person(person, data, fields):  # noqa: C901
    _check_keys(data, fields)
    cleaned_links = None
    errors = []
    plain = ["display_name", "bio_de", "bio_en", "discord_name"]
    try:
        assign(person, data, [name for name in plain if name in fields])
    except ValidationError as error:
        errors.append(error)
    if "tags" in data:
        try:
            person.tags = _tags(data["tags"])
        except ValidationError as error:
            errors.append(error)
    if "discord_id" in data:
        try:
            person.discord_id = _discord_id(data["discord_id"])
        except ValidationError as error:
            errors.append(error)
    if "links" in data:
        try:
            cleaned_links = _links(data["links"])
        except ValidationError as error:
            errors.append(error)
    if not person.display_name:
        errors.append(team_error("required", field="display_name"))
    if errors:
        raise merged(errors)
    if person.discord_id and (
        Person.objects.filter(discord_id=person.discord_id)
        .exclude(pk=person.pk)
        .exists()
    ):
        raise team_error("discord_id_taken", field="discord_id")
    full_clean(person, exclude=["image", "slug"])
    return cleaned_links


def _new_person_status(person):
    page = TeamPage.current()
    if page.auto_approve:
        person.status = Person.ACTIVE
        person.reviewed_by = "auto-approve"
    else:
        person.status = Person.PENDING


def _join_default_section(person):
    page = TeamPage.current()
    if page.default_section_id and not person.memberships.exists():
        Membership.objects.create(
            person=person,
            section=page.default_section,
            role=page.default_section.first_role(),
        )


@transaction.atomic
def save_own_profile(discord_id, discord_name, data, actor):
    """PUT /me: create or update the profile of the acting Discord user."""
    person = Person.objects.filter(discord_id=discord_id).first()
    created = person is None
    if created:
        person = Person(discord_id=discord_id)
        _new_person_status(person)
    person.discord_name = discord_name[:100]
    cleaned_links = _apply_person(person, data, SELF_FIELDS)
    resubmitted = person.status == Person.REJECTED
    if resubmitted:
        person.status = Person.PENDING
    person.save()
    if cleaned_links is not None:
        _replace_links(person, cleaned_links)
    if created:
        _join_default_section(person)
    emit(
        "person.created" if created else "person.updated",
        actor,
        person=person_data(person),
        resubmitted=resubmitted,
        changed=sorted(data),
    )
    return person, created


@transaction.atomic
def create_person(data, actor):
    """Admin: add someone, e.g. without a Discord account."""
    status = data.pop("status", None) if isinstance(data, dict) else None
    person = Person()
    cleaned_links = _apply_person(person, data, ADMIN_PERSON_FIELDS)
    if status is not None:
        if status not in dict(Person.STATUSES):
            raise team_error("invalid_value", field="status")
        person.status = status
        person.reviewed_by = actor.review_label
    person.save()
    if cleaned_links is not None:
        _replace_links(person, cleaned_links)
    _join_default_section(person)
    emit("person.created", actor, person=person_data(person), resubmitted=False)
    return person


@transaction.atomic
def update_person(person, data, actor):
    cleaned_links = _apply_person(person, data, ADMIN_PERSON_FIELDS)
    person.save()
    if cleaned_links is not None:
        _replace_links(person, cleaned_links)
    emit(
        "person.updated",
        actor,
        person=person_data(person),
        resubmitted=False,
        changed=sorted(data),
    )
    return person


@transaction.atomic
def delete_person(person, actor):
    ref = person_ref(person)
    image = person.image if person.image_source != "none" else None
    person.delete()
    images.discard(image)
    emit("person.deleted", actor, person=ref)


REVIEW = {
    "approve": (Person.ACTIVE, "person.approved"),
    "reject": (Person.REJECTED, "person.rejected"),
    "hide": (Person.HIDDEN, "person.hidden"),
    "restore": (Person.ACTIVE, "person.restored"),
}


@transaction.atomic
def review(person, action, actor, note="", memberships=None):
    status, event_type = REVIEW[action]
    if action == "restore" and person.status not in {Person.HIDDEN, Person.REJECTED}:
        raise team_error("invalid_status", status=person.status)
    if not isinstance(note, str) or len(note) > 300:  # noqa: PLR2004
        raise team_error("too_long", field="reason", max=300)
    if memberships is not None:
        _set_memberships(person, memberships)
    person.review(status, by=actor.review_label, note=note.strip())
    emit(event_type, actor, person=person_data(person), note=note.strip())
    return person


def _section(key, field="section"):
    section = Section.objects.filter(team_page=TeamPage.current(), key=key).first()
    if section is None:
        raise team_error("section_not_found", field=field, key=key)
    return section


def _role(section, key, field="role"):
    if key in (None, ""):
        return section.first_role()
    role = section.roles.filter(key=key).first()
    if role is None:
        raise team_error("role_not_found", field=field, key=key, section=section.key)
    return role


def _membership_items(items):
    if not isinstance(items, list):
        raise team_error("invalid_type", field="memberships", expected="[…]")
    result, seen = [], set()
    for index, item in enumerate(items):
        field = f"memberships[{index}]"
        if isinstance(item, str):
            item = {"section": item}  # noqa: PLW2901
        if not isinstance(item, dict) or not item.get("section"):
            raise team_error("required", field=field, field_name="section")
        section = _section(item["section"], field)
        if section.pk in seen:
            raise team_error("duplicate_section", field=field, key=section.key)
        seen.add(section.pk)
        order = item.get("order", 0)
        if not isinstance(order, int) or order < 0:
            raise team_error("invalid_type", field=field, expected="order ≥ 0")
        result.append((section, _role(section, item.get("role"), field), order))
    return result


def _set_memberships(person, items):
    wanted = _membership_items(items)
    person.memberships.exclude(section__in=[s for s, _, _ in wanted]).delete()
    for section, role, order in wanted:
        Membership.objects.update_or_create(
            person=person,
            section=section,
            defaults={"role": role, "order": order},
        )


@transaction.atomic
def set_memberships(person, items, actor):
    _set_memberships(person, items)
    emit("membership.changed", actor, person=person_data(person))
    return person


@transaction.atomic
def add_membership(person, item, actor):
    """Add one section (or change the role in it); other sections stay."""
    if not isinstance(item, dict):
        raise team_error("invalid_type", field="body", expected="{section, role}")
    ((section, role, order),) = _membership_items([item])
    Membership.objects.update_or_create(
        person=person,
        section=section,
        defaults={"role": role, "order": order},
    )
    emit("membership.changed", actor, person=person_data(person))
    return person


@transaction.atomic
def remove_membership(person, section_key, actor):
    section = _section(section_key, field=None)
    deleted, _ = person.memberships.filter(section=section).delete()
    if not deleted:
        raise team_error("not_found", what=f"Membership {section_key}")
    emit("membership.changed", actor, person=person_data(person))
    return person


@transaction.atomic
def set_person_image(person, source, upload, actor):
    if source not in {"upload", "discord"}:
        raise team_error("image_source", field="source")
    picture = images.portrait(upload)
    old = person.image if person.image_source != "none" else None
    person.image = images.store(picture, person.display_name, person.display_name)
    person.image_source = source
    person.save()
    if old is not None and old.pk != person.image_id:
        images.discard(old)
    emit(
        "person.updated",
        actor,
        person=person_data(person),
        resubmitted=False,
        changed=["image"],
    )
    return person


@transaction.atomic
def clear_person_image(person, actor):
    old = person.image if person.image_source != "none" else None
    person.image = None
    person.image_source = "none"
    person.save()
    images.discard(old)
    emit(
        "person.updated",
        actor,
        person=person_data(person),
        resubmitted=False,
        changed=["image"],
    )
    return person


# ---------------------------------------------------------------------------
# Sections and roles
# ---------------------------------------------------------------------------


def get_section(key):
    """Section from the URL path (a miss is a 404)."""
    return _section(key, field=None)


def _slug_key(data, obj, source_field):
    if "key" in data:
        key = data["key"]
        if not isinstance(key, str) or slugify(key) != key or not key:
            raise team_error("invalid_value", field="key")
        return key
    if obj.key:
        return obj.key
    title = data.get(source_field + "_en") or data.get(source_field + "_de") or ""
    key = slugify(str(title))[:50]
    if not key:
        raise team_error("required", field="key", field_name="key")
    return key


def _save_unique(obj, key):
    try:
        with transaction.atomic():
            obj.save()
    except IntegrityError:
        raise team_error("key_taken", field="key", key=key) from None


@transaction.atomic
def create_section(data, actor):
    _check_keys(data, SECTION_INPUT | {"roles"})
    page = TeamPage.current()
    section = Section(team_page=page)
    section.key = _slug_key(data, section, "title")
    if "order" not in data:
        last = page.sections.order_by("-order").first()
        section.order = last.order + 1 if last else 0
    assign(section, data, SECTION_INPUT - {"key"})
    full_clean(section, exclude=["team_page"])
    _save_unique(section, section.key)
    roles = data.get("roles")
    if roles is None:
        roles = [{"key": "member", "label_de": "Mitglied", "label_en": "Member"}]
    if not isinstance(roles, list):
        raise team_error("invalid_type", field="roles", expected="[…]")
    for order, role in enumerate(roles):
        if not isinstance(role, dict):
            raise team_error("invalid_type", field=f"roles[{order}]", expected="{…}")
        _create_role(section, {"order": order, **role})
    emit("section.created", actor, section=section_data(section))
    return section


@transaction.atomic
def update_section(section, data, actor):
    _check_keys(data, SECTION_INPUT)
    old_key = section.key
    section.key = _slug_key(data, section, "title")
    assign(section, data, SECTION_INPUT - {"key"})
    full_clean(section, exclude=["team_page"])
    _save_unique(section, section.key)
    emit(
        "section.updated",
        actor,
        section=section_data(section),
        previous_key=old_key,
    )
    return section


@transaction.atomic
def delete_section(section, actor):
    if section.is_default:
        raise team_error("default_section")
    key = section.key
    section.delete()  # signals move the only members to the default section
    emit("section.deleted", actor, section={"key": key})


@transaction.atomic
def reorder_sections(keys, actor):
    page = TeamPage.current()
    sections = {section.key: section for section in page.sections.all()}
    if not isinstance(keys, list) or sorted(keys) != sorted(sections):
        raise team_error("invalid_order", field="order")
    for order, key in enumerate(keys):
        if sections[key].order != order:
            sections[key].order = order
            sections[key].save(update_fields=["order"])
    emit("section.reordered", actor, order=keys)
    return keys


def _create_role(section, data):
    _check_keys(data, ROLE_INPUT)
    role = SectionRole(section=section)
    role.key = _slug_key(data, role, "label")
    if "order" not in data:
        last = section.roles.order_by("-order").first()
        role.order = last.order + 1 if last else 0
    assign(role, data, ROLE_INPUT - {"key"})
    full_clean(role, exclude=["section"])
    _save_unique(role, role.key)
    return role


def get_role(section, key):
    """Role from the URL path (a miss is a 404)."""
    return _role(section, key or "-", field=None)


@transaction.atomic
def create_role(section, data, actor):
    role = _create_role(section, data)
    emit("section.updated", actor, section=section_data(section))
    return role


@transaction.atomic
def update_role(role, data, actor):
    _check_keys(data, ROLE_INPUT)
    role.key = _slug_key(data, role, "label")
    assign(role, data, ROLE_INPUT - {"key"})
    full_clean(role, exclude=["section"])
    _save_unique(role, role.key)
    emit("section.updated", actor, section=section_data(role.section))
    return role


@transaction.atomic
def delete_role(role, actor):
    section = role.section
    role.delete()  # memberships keep their section without a role
    emit("section.updated", actor, section=section_data(section))


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


@transaction.atomic
def update_page(data, actor):
    _check_keys(data, PAGE_INPUT)
    page = TeamPage.current()
    assign(page, data, [*PAGE_TEXT_FIELDS, "auto_approve"])
    if "default_section" in data:
        page.default_section = _section(data["default_section"], "default_section")
    full_clean(page, exclude=["hero_image", "default_section"])
    page.save()
    emit("page.updated", actor, page=page_data(page), changed=sorted(data))
    return page


@transaction.atomic
def set_hero_image(upload, actor, alt=None):
    page = TeamPage.current()
    alt = alt or {}
    assign(page, alt, ["hero_image_alt_de", "hero_image_alt_en"])
    picture = images.hero(upload)
    old = page.hero_image
    page.hero_image = images.store(
        picture,
        "Team hero",
        page.hero_image_alt_en or page.hero_image_alt_de,
    )
    page.save()
    if old is not None and old.pk != page.hero_image_id:
        images.discard(old)
    emit("page.updated", actor, page=page_data(page), changed=["hero_image"])
    return page


@transaction.atomic
def clear_hero_image(actor):
    page = TeamPage.current()
    old = page.hero_image
    page.hero_image = None
    page.save()
    images.discard(old)
    emit("page.updated", actor, page=page_data(page), changed=["hero_image"])
    return page
