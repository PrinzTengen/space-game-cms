from django.db import migrations
from django.db import models


def backfill(apps, schema_editor):
    AuditEvent = apps.get_model("control", "AuditEvent")
    for event in AuditEvent.objects.select_related("actor").iterator():
        event.request_id = f"legacy{event.pk}"
        event.source = "mcp"
        event.action = "tool"
        if event.actor:
            name = getattr(event.actor, "name", "")
            username = event.actor.username
            event.actor_name = f"{name} ({username})" if name else username
        event.save(update_fields=["request_id", "source", "action", "actor_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("control", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="auditevent",
            options={"ordering": ["-created", "-id"]},
        ),
        migrations.AddField(
            model_name="auditevent",
            name="actor_name",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="source",
            field=models.CharField(
                choices=[
                    ("admin", "Admin / CMS editor"),
                    ("mcp", "MCP"),
                    ("api", "REST API"),
                    ("web", "Website"),
                    ("cli", "Shell / command"),
                    ("system", "System"),
                ],
                default="system",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="client",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="ip",
            field=models.GenericIPAddressField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="request_id",
            field=models.CharField(blank=True, db_index=True, max_length=32),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("tool", "MCP tool"),
                    ("create", "Created"),
                    ("update", "Changed"),
                    ("delete", "Deleted"),
                    ("login", "Login"),
                    ("logout", "Logout"),
                    ("login_failed", "Failed login"),
                    ("denied", "Permission denied"),
                ],
                default="tool",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="tool",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="target",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="model",
            field=models.CharField(blank=True, db_index=True, max_length=100),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="object_id",
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="object_repr",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="changes",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="created",
            field=models.DateTimeField(auto_now_add=True, db_index=True),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
