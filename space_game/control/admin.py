import json

from django.contrib import admin
from django.utils.html import format_html

from space_game.control.models import AuditEvent
from space_game.control.models import Upload


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ["created", "actor_name", "source", "action", "what", "object_repr"]
    list_filter = ["source", "action", "created", "model"]
    search_fields = [
        "actor_name",
        "actor__username",
        "tool",
        "target",
        "model",
        "object_id",
        "object_repr",
        "request_id",
    ]
    date_hierarchy = "created"
    exclude = ["changes"]
    readonly_fields = [
        "created",
        "actor",
        "actor_name",
        "source",
        "client",
        "ip",
        "request_id",
        "action",
        "tool",
        "target",
        "model",
        "object_id",
        "object_repr",
        "pretty_changes",
    ]

    @admin.display(description="What")
    def what(self, obj):
        return obj.tool or obj.model

    @admin.display(description="Changes")
    def pretty_changes(self, obj):
        return format_html(
            "<pre style='white-space:pre-wrap'>{}</pre>",
            json.dumps(obj.changes, indent=2, ensure_ascii=False),
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Upload)
class UploadAdmin(admin.ModelAdmin):
    list_display = ["filename", "owner", "received_size", "expected_size", "created"]
    readonly_fields = [
        "owner",
        "filename",
        "kind",
        "received_size",
        "expected_size",
        "sha256",
        "folder",
        "created",
    ]

    def has_add_permission(self, request):
        return False
