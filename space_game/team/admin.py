from django import forms
from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.db.models import Q
from django.utils.html import format_html_join

from space_game.control.audit import display_name
from space_game.team import services
from space_game.team.events import Actor
from space_game.team.events import emit
from space_game.team.models import BotApiKey
from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import PersonLink
from space_game.team.models import Responsibility
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamEvent
from space_game.team.models import TeamPage
from space_game.team.serialize import pending_data
from space_game.team.serialize import person_data


def actor_of(request):
    return Actor(name=display_name(request.user))


def _apply_review(request, queryset, action):
    """Run a review action on each person; skip those it does not apply to."""
    done = 0
    for person in list(queryset):
        try:
            services.review(person, action, actor_of(request))
        except ValidationError as error:
            messages.warning(request, f"{person}: {error.messages[0]}")
        else:
            done += 1
    return done


def _short(value):
    text = str(value) if not isinstance(value, str) else value
    return text if len(text) <= 160 else text[:160] + "…"  # noqa: PLR2004


class PersonLinkInline(admin.TabularInline):
    model = PersonLink
    extra = 0
    fields = ["platform", "url", "order"]


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    fields = ["section", "role", "order"]


class OpenReviewFilter(admin.SimpleListFilter):
    """New profiles and changes waiting for an admin."""

    title = "review"
    parameter_name = "review"

    def lookups(self, request, model_admin):
        return [("open", "Waiting for review")]

    def queryset(self, request, queryset):
        if self.value() != "open":
            return queryset
        return queryset.filter(
            Q(status=Person.PENDING)
            | (
                Q(status__in=[Person.ACTIVE, Person.HIDDEN])
                & (~Q(pending_changes={}) | ~Q(pending_image_source=""))
            ),
        )


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = [
        "display_name",
        "status",
        "discord_name",
        "sections",
        "open_review",
        "updated",
    ]
    list_filter = [
        OpenReviewFilter,
        "status",
        "image_source",
        "memberships__section",
        "responsibilities",
    ]
    search_fields = ["display_name", "discord_name", "discord_id", "bio_de", "bio_en"]
    readonly_fields = [
        "slug",
        "status",
        "reviewed_by",
        "reviewed_at",
        "reviewing_by",
        "reviewing_at",
        "pending_summary",
        "created",
        "updated",
    ]
    filter_horizontal = ["responsibilities"]
    inlines = [PersonLinkInline, MembershipInline]
    actions = ["approve", "reject", "hide"]
    fieldsets = [
        (
            None,
            {
                "fields": [
                    "display_name",
                    "status",
                    "bio_de",
                    "bio_en",
                    "responsibilities",
                ],
            },
        ),
        ("Image", {"fields": ["image_source", "image"]}),
        ("Discord", {"fields": ["discord_id", "discord_name"]}),
        (
            "Review",
            {
                "fields": [
                    "pending_summary",
                    "reviewing_by",
                    "reviewing_at",
                    "reviewed_by",
                    "reviewed_at",
                    "review_note",
                    "slug",
                ],
            },
        ),
        ("Dates", {"fields": ["created", "updated"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("memberships__section")

    @admin.display(description="Open review")
    def open_review(self, obj):
        return {"profile": "New profile", "changes": "Changes"}.get(
            obj.review_kind,
            "",
        )

    @admin.display(description="Changes waiting for review")
    def pending_summary(self, obj):
        changes = pending_data(obj)
        if not changes:
            return "-"
        return format_html_join(
            "",
            "<p><b>{}</b>: {} &rarr; {}</p>",
            (
                (name, _short(change["old"]), _short(change["new"]))
                for name, change in changes.items()
            ),
        )

    @admin.display(description="Sections")
    def sections(self, obj):
        return ", ".join(str(m.section) for m in obj.memberships.all())

    @admin.action(description="Approve: show on the team page")
    def approve(self, request, queryset):
        done = _apply_review(request, queryset, "approve")
        messages.success(request, f"{done} profile(s) approved.")

    @admin.action(description="Reject (new profile or changes)")
    def reject(self, request, queryset):
        done = _apply_review(request, queryset, "reject")
        messages.success(request, f"{done} review(s) rejected.")

    @admin.action(description="Hide from the team page")
    def hide(self, request, queryset):
        done = _apply_review(request, queryset, "hide")
        messages.success(request, f"{done} profile(s) hidden.")

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Tell the bot (role sync, review queue) about edits made here.
        emit(
            "person.updated" if change else "person.created",
            actor_of(request),
            person=person_data(form.instance),
            resubmitted=False,
            review=form.instance.review_kind,
            changed=["admin"],
        )

    def delete_model(self, request, obj):
        services.delete_person(obj, actor_of(request))

    def delete_queryset(self, request, queryset):
        for person in queryset:
            services.delete_person(person, actor_of(request))


class SectionRoleInline(admin.TabularInline):
    model = SectionRole
    extra = 0
    fields = ["key", "label_de", "label_en", "order", "discord_role_id"]


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ["__str__", "key", "order", "layout", "color", "visible", "members"]
    list_editable = ["order", "visible"]
    list_filter = ["visible", "layout"]
    search_fields = ["key", "title_de", "title_en"]
    prepopulated_fields = {"key": ["title_en"]}
    inlines = [SectionRoleInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(member_count=Count("memberships"))

    @admin.display(description="Members", ordering="member_count")
    def members(self, obj):
        return obj.member_count

    def has_delete_permission(self, request, obj=None):
        # The default section receives new profiles; it cannot be deleted.
        if obj is not None and obj.is_default:
            return False
        return super().has_delete_permission(request, obj)

    def delete_queryset(self, request, queryset):
        page = TeamPage.current()
        for section in queryset.exclude(pk=page.default_section_id):
            section.delete()  # signals move members to the default section


@admin.register(SectionRole)
class SectionRoleAdmin(admin.ModelAdmin):
    list_display = ["__str__", "key", "order"]
    search_fields = ["key", "label_de", "label_en", "section__title_en"]

    def get_model_perms(self, request):
        return {}  # edited inline in sections; registered for MCP records


@admin.register(TeamPage)
class TeamPageAdmin(admin.ModelAdmin):
    fieldsets = [
        (
            "Hero",
            {
                "fields": [
                    ("hero_eyebrow_de", "hero_eyebrow_en"),
                    ("hero_title_de", "hero_title_en"),
                    ("hero_text_de", "hero_text_en"),
                    "hero_image",
                    ("hero_image_alt_de", "hero_image_alt_en"),
                ],
            },
        ),
        (
            "SEO",
            {
                "fields": [
                    ("seo_title_de", "seo_title_en"),
                    ("meta_description_de", "meta_description_en"),
                ],
            },
        ),
        (
            "Behaviour",
            {
                "fields": [
                    "default_section",
                    "auto_approve",
                    ("empty_text_de", "empty_text_en"),
                ],
            },
        ),
    ]

    def has_add_permission(self, request):
        return not TeamPage.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class BotApiKeyForm(forms.ModelForm):
    scopes = forms.MultipleChoiceField(
        choices=BotApiKey.SCOPES,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = BotApiKey
        fields = ["name", "scopes", "active"]


@admin.register(BotApiKey)
class BotApiKeyAdmin(admin.ModelAdmin):
    form = BotApiKeyForm
    list_display = ["name", "scope_list", "active", "last_used_at", "created"]
    readonly_fields = ["lookup", "last_used_at", "created"]
    actions = ["rotate"]

    @admin.display(description="Scopes")
    def scope_list(self, obj):
        return ", ".join(obj.scopes)

    def save_model(self, request, obj, form, change):
        # New keys and re-activated keys get a fresh secret: a revoked key
        # must not work again with its old one.
        reactivated = change and obj.active and "active" in form.changed_data
        raw = obj.issue() if not change or reactivated else None
        super().save_model(request, obj, form, change)
        if raw:
            self._show(request, obj, raw)

    @admin.action(description="Rotate: issue a new secret")
    def rotate(self, request, queryset):
        for key in queryset:
            raw = key.issue()
            key.save()
            self._show(request, key, raw)

    @staticmethod
    def _show(request, key, raw):
        messages.warning(
            request,
            f"API key for {key.name} (shown only once, store it as CMS_API_KEY): {raw}",
        )


@admin.register(TeamEvent)
class TeamEventAdmin(admin.ModelAdmin):
    list_display = ["id", "type", "actor", "created", "delivered_at"]
    list_filter = ["type"]
    search_fields = ["actor", "type"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Responsibility)
class ResponsibilityAdmin(admin.ModelAdmin):
    list_display = ["__str__", "key", "label_en", "order", "active", "people_count"]
    list_editable = ["order", "active"]
    search_fields = ["key", "label_de", "label_en"]
    prepopulated_fields = {"key": ["label_en"]}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n=Count("people"))

    @admin.display(description="People", ordering="n")
    def people_count(self, obj):
        return obj.n
