"""Team page content: hero, sections with roles, people with links.

Every visible text exists in German and English (``*_de`` / ``*_en``); the
other language is the fallback. Changes are recorded by the audit trail.
"""

import hashlib
import hmac
import secrets

from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import get_language
from filer.fields.image import FilerImageField

from space_game.team import links

BIO_MAX = 500
LANGUAGES = ("de", "en")


def localized(obj, field, language=None):
    """obj.<field>_<language> with the other language as fallback."""
    language = (language or get_language() or "en")[:2]
    order = [language, *[code for code in LANGUAGES if code != language]]
    for code in order:
        if value := getattr(obj, f"{field}_{code}", ""):
            return value
    return ""


class TeamPage(models.Model):
    """Settings of the team page (one row for the Contributor page)."""

    hero_eyebrow_de = models.CharField("Hero-Eyebrow (DE)", max_length=80, blank=True)
    hero_eyebrow_en = models.CharField("Hero eyebrow (EN)", max_length=80, blank=True)
    hero_title_de = models.CharField("Hero-Titel (DE)", max_length=120, blank=True)
    hero_title_en = models.CharField("Hero title (EN)", max_length=120, blank=True)
    hero_text_de = models.TextField(
        "Hero-Text (DE)",
        blank=True,
        validators=[MaxLengthValidator(400)],
    )
    hero_text_en = models.TextField(
        "Hero text (EN)",
        blank=True,
        validators=[MaxLengthValidator(400)],
    )
    hero_image = FilerImageField(
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    hero_image_alt_de = models.CharField(
        "Bild-Alt-Text (DE)",
        max_length=150,
        blank=True,
    )
    hero_image_alt_en = models.CharField(
        "Image alt text (EN)",
        max_length=150,
        blank=True,
    )
    seo_title_de = models.CharField("SEO-Titel (DE)", max_length=70, blank=True)
    seo_title_en = models.CharField("SEO title (EN)", max_length=70, blank=True)
    meta_description_de = models.CharField(
        "Meta-Description (DE)",
        max_length=160,
        blank=True,
    )
    meta_description_en = models.CharField(
        "Meta description (EN)",
        max_length=160,
        blank=True,
    )
    empty_text_de = models.CharField("Leertext (DE)", max_length=150, blank=True)
    empty_text_en = models.CharField("Empty text (EN)", max_length=150, blank=True)
    default_section = models.ForeignKey(
        "Section",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="New profiles from the bot land here.",
    )
    auto_approve = models.BooleanField(
        default=False,
        help_text="Show new profiles without admin approval.",
    )
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "team page"

    def __str__(self):
        return self.hero_title_en or self.hero_title_de or "Team page"

    @classmethod
    def current(cls):
        page = cls.objects.order_by("pk").first()
        return page or cls.objects.create()

    def text(self, field, language=None):
        return localized(self, field, language)


class Section(models.Model):
    LAYOUTS = [("grid", "Grid"), ("featured", "Featured (large cards)")]

    team_page = models.ForeignKey(
        TeamPage,
        on_delete=models.CASCADE,
        related_name="sections",
    )
    key = models.SlugField(max_length=50)
    title_de = models.CharField("Titel (DE)", max_length=80, blank=True)
    title_en = models.CharField("Title (EN)", max_length=80, blank=True)
    intro_de = models.CharField("Intro (DE)", max_length=300, blank=True)
    intro_en = models.CharField("Intro (EN)", max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)
    layout = models.CharField(max_length=10, choices=LAYOUTS, default="grid")
    visible = models.BooleanField(default=True)
    discord_role_id = models.CharField(
        max_length=20,
        blank=True,
        help_text="Discord role the bot gives members of this section.",
    )

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["team_page", "key"],
                name="team_section_unique_key",
            ),
        ]

    def __str__(self):
        return self.title_en or self.title_de or self.key

    def text(self, field, language=None):
        return localized(self, field, language)

    @property
    def is_default(self):
        return self.team_page.default_section_id == self.pk

    def first_role(self):
        return self.roles.order_by("order", "pk").first()


class SectionRole(models.Model):
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="roles")
    key = models.SlugField(max_length=50)
    label_de = models.CharField("Bezeichnung (DE)", max_length=60, blank=True)
    label_en = models.CharField("Label (EN)", max_length=60, blank=True)
    order = models.PositiveIntegerField(default=0)
    discord_role_id = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["section", "key"],
                name="team_role_unique_key",
            ),
        ]

    def __str__(self):
        return f"{self.section}: {self.label_en or self.label_de or self.key}"

    def text(self, field, language=None):
        return localized(self, field, language)


class Person(models.Model):
    PENDING, ACTIVE, HIDDEN, REJECTED = "pending", "active", "hidden", "rejected"
    STATUSES = [
        (PENDING, "Waiting for approval"),
        (ACTIVE, "Visible"),
        (HIDDEN, "Hidden"),
        (REJECTED, "Rejected"),
    ]
    IMAGE_SOURCES = [
        ("upload", "Uploaded image"),
        ("discord", "Discord avatar"),
        ("none", "No image (icon)"),
    ]

    discord_id = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        help_text="Discord user ID (snowflake). Empty for people added by hand.",
    )
    discord_name = models.CharField(max_length=100, blank=True)
    display_name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    bio_de = models.TextField(
        "Kurzprofil (DE)",
        blank=True,
        validators=[MaxLengthValidator(BIO_MAX)],
    )
    bio_en = models.TextField(
        "Bio (EN)",
        blank=True,
        validators=[MaxLengthValidator(BIO_MAX)],
    )
    image = FilerImageField(
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    image_source = models.CharField(
        max_length=10,
        choices=IMAGE_SOURCES,
        default="none",
    )
    tags = models.JSONField(
        default=list,
        blank=True,
        help_text='Chips on the card: [{"de": "Moderation", "en": "Moderation"}].',
    )
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    reviewed_by = models.CharField(max_length=150, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name"]
        verbose_name_plural = "people"

    def __str__(self):
        return self.display_name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.display_name)[:150] or "person"
            slug, number = base, 2
            while Person.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, number = f"{base}-{number}", number + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def text(self, field, language=None):
        return localized(self, field, language)

    def clean(self):
        tags = self.tags or []
        if not isinstance(tags, list) or not all(
            isinstance(tag, dict) and set(tag) <= {"de", "en"} for tag in tags
        ):
            raise ValidationError(
                {"tags": 'Use a list like [{"de": "Moderation", "en": "Moderation"}].'},
            )

    @property
    def shows_image(self):
        return self.image_source != "none" and self.image_id is not None

    def localized_tags(self, language=None):
        return [
            localized_tag for tag in self.tags if (localized_tag := _tag(tag, language))
        ]

    def review(self, status, by="", note=""):
        self.status = status
        self.reviewed_by = by[:150]
        self.reviewed_at = timezone.now()
        self.review_note = note[:300]
        self.save()
        if status == self.ACTIVE and not self.memberships.exists():
            page = TeamPage.current()
            if page.default_section:
                Membership.objects.create(
                    person=self,
                    section=page.default_section,
                    role=page.default_section.first_role(),
                )


def _tag(tag, language):
    language = (language or get_language() or "en")[:2]
    return tag.get(language) or tag.get("en") or tag.get("de") or ""


class PersonLink(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="links")
    platform = models.CharField(max_length=20, choices=links.CHOICES)
    url = models.URLField(
        max_length=links.MAX_URL_LENGTH,
        help_text="Full URL or a user name such as @name; it is normalized.",
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["person", "platform"],
                name="team_link_one_per_platform",
            ),
        ]

    def __str__(self):
        return f"{self.get_platform_display()}: {self.url}"

    def clean(self):
        if self.platform and self.url:
            try:
                self.url = links.normalize(self.platform, self.url)
            except ValidationError as error:
                raise ValidationError({"url": error}) from None

    @property
    def label(self):
        return links.PLATFORMS[self.platform].label


class Membership(models.Model):
    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.ForeignKey(
        SectionRole,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="memberships",
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["person", "section"],
                name="team_membership_once_per_section",
            ),
        ]

    def __str__(self):
        return f"{self.person} in {self.section}"

    def clean(self):
        if self.role_id and self.section_id and self.role.section_id != self.section_id:
            raise ValidationError({"role": "This role belongs to another section."})


class BotApiKey(models.Model):
    """API key of a bot client. Only a SHA-256 hash of the key is stored."""

    PREFIX = "sgk_"
    SCOPES = [
        ("team:self", "Profiles of the acting Discord user"),
        ("team:admin", "Manage people, sections and the page"),
        ("team:events", "Read the event feed"),
    ]

    name = models.CharField(max_length=80, unique=True)
    lookup = models.CharField(max_length=12, unique=True, editable=False)
    key_hash = models.CharField(max_length=64, editable=False)
    scopes = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "bot API key"

    def __str__(self):
        return self.name

    @staticmethod
    def digest(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    def issue(self):
        """Set a new secret and return it; it is shown only once."""
        lookup = secrets.token_hex(6)
        raw = f"{self.PREFIX}{lookup}_{secrets.token_urlsafe(32)}"
        self.lookup, self.key_hash = lookup, self.digest(raw)
        return raw

    @classmethod
    def authenticate(cls, raw):
        if not raw.startswith(cls.PREFIX):
            return None
        lookup = raw[len(cls.PREFIX) :].split("_", 1)[0]
        key = cls.objects.filter(lookup=lookup, active=True).first()
        if key is None or not hmac.compare_digest(key.key_hash, cls.digest(raw)):
            return None
        return key

    def allows(self, scope):
        return scope in (self.scopes or [])


class TeamEvent(models.Model):
    """Outbox of changes for the bot: read as a feed, optionally pushed."""

    type = models.CharField(max_length=40, db_index=True)
    actor = models.CharField(max_length=255, blank=True)
    actor_discord_id = models.CharField(max_length=20, blank=True)
    payload = models.JSONField(default=dict)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"#{self.pk} {self.type}"

    def as_dict(self):
        return {
            "id": self.pk,
            "type": self.type,
            "created": self.created.isoformat(),
            "actor": {"name": self.actor, "discord_id": self.actor_discord_id or None},
            **self.payload,
        }
