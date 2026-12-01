from django.contrib import admin
from django.contrib import messages
from django.db.models import Count

from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import PersonLink
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamPage


class PersonLinkInline(admin.TabularInline):
    model = PersonLink
    extra = 0
    fields = ["platform", "url", "order"]


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    fields = ["section", "role", "order"]


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = [
        "display_name",
        "status",
        "discord_name",
        "sections",
        "image_source",
        "updated",
    ]
    list_filter = ["status", "image_source", "memberships__section"]
    search_fields = ["display_name", "discord_name", "discord_id", "bio_de", "bio_en"]
    readonly_fields = ["slug", "reviewed_by", "reviewed_at", "created", "updated"]
    inlines = [PersonLinkInline, MembershipInline]
    actions = ["approve", "hide"]
    fieldsets = [
        (None, {"fields": ["display_name", "status", "bio_de", "bio_en", "tags"]}),
        ("Image", {"fields": ["image_source", "image"]}),
        ("Discord", {"fields": ["discord_id", "discord_name"]}),
        (
            "Review",
            {"fields": ["reviewed_by", "reviewed_at", "review_note", "slug"]},
        ),
        ("Dates", {"fields": ["created", "updated"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("memberships__section")

    @admin.display(description="Sections")
    def sections(self, obj):
        return ", ".join(str(m.section) for m in obj.memberships.all())

    @admin.action(description="Approve: show on the team page")
    def approve(self, request, queryset):
        for person in queryset:
            person.review(Person.ACTIVE, by=request.user.get_username())
        messages.success(request, f"{queryset.count()} profile(s) approved.")

    @admin.action(description="Hide from the team page")
    def hide(self, request, queryset):
        for person in queryset:
            person.review(Person.HIDDEN, by=request.user.get_username())
        messages.success(request, f"{queryset.count()} profile(s) hidden.")


class SectionRoleInline(admin.TabularInline):
    model = SectionRole
    extra = 0
    fields = ["key", "label_de", "label_en", "order", "discord_role_id"]


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ["__str__", "key", "order", "layout", "visible", "members"]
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
