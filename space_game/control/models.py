import uuid

from django.conf import settings
from django.db import models


class Upload(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    kind = models.CharField(
        max_length=10,
        choices=[("file", "File"), ("image", "Image")],
    )
    expected_size = models.PositiveBigIntegerField()
    received_size = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    folder = models.ForeignKey(
        "filer.Folder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.filename


class AuditEvent(models.Model):
    SOURCES = [
        ("admin", "Admin / CMS editor"),
        ("mcp", "MCP"),
        ("bot", "Discord bot"),
        ("api", "REST API"),
        ("web", "Website"),
        ("cli", "Shell / command"),
        ("system", "System"),
    ]
    ACTIONS = [
        ("tool", "MCP tool"),
        ("create", "Created"),
        ("update", "Changed"),
        ("delete", "Deleted"),
        ("login", "Login"),
        ("logout", "Logout"),
        ("login_failed", "Failed login"),
        ("denied", "Permission denied"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
    )
    actor_name = models.CharField(max_length=255, blank=True)
    source = models.CharField(max_length=10, choices=SOURCES, default="system")
    client = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=32, blank=True, db_index=True)
    action = models.CharField(max_length=20, choices=ACTIONS, default="tool")
    tool = models.CharField(max_length=80, blank=True)
    target = models.CharField(max_length=255, blank=True)
    model = models.CharField(max_length=100, blank=True, db_index=True)
    object_id = models.CharField(max_length=64, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        what = self.tool or f"{self.action} {self.model}".strip()
        return (
            f"{self.actor_name or 'system'}: {what} {self.object_repr or self.target}"
        )
