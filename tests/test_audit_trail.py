"""The audit trail records every change by anyone, with names and diffs."""

import pytest
from django.contrib.auth import authenticate
from django.contrib.auth.models import Group
from django.test import RequestFactory

from space_game.control import audit
from space_game.control import insight_services as insight
from space_game.control import services
from space_game.control.models import AuditEvent
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def editor():
    return UserFactory(is_staff=True, is_superuser=True, name="Ada Editor")


def run_as(user, path, action):
    request = RequestFactory().post(path)
    request.user = user
    return audit.AuditContextMiddleware(lambda _request: action())(request)


def test_admin_changes_are_recorded_with_name_and_diff(editor):
    group = run_as(
        editor,
        "/admin/auth/group/add/",
        lambda: Group.objects.create(name="Writers"),
    )
    created = AuditEvent.objects.get(action="create", model="auth.group")
    assert created.actor == editor
    assert created.actor_name == f"Ada Editor ({editor.username})"
    assert created.source == "admin"
    assert created.changes["name"] == [None, "Writers"]

    def rename():
        group.name = "Authors"
        group.save()
        group.user_set.add(editor)

    run_as(editor, f"/admin/auth/group/{group.pk}/change/", rename)
    updated, membership = AuditEvent.objects.filter(
        action="update",
        model="auth.group",
    ).order_by("id")
    assert updated.changes == {"name": ["Writers", "Authors"]}
    assert membership.changes == {"users.user.groups": {"added": [str(editor)]}}
    assert membership.request_id == updated.request_id

    run_as(editor, "/admin/auth/group/1/delete/", group.delete)
    deleted = AuditEvent.objects.get(action="delete", model="auth.group")
    assert deleted.object_repr == "Authors"


def test_secrets_are_masked_and_unchanged_saves_skipped(editor):
    def change_password():
        editor.set_password("a-new-secret-1")
        editor.save()
        editor.save()  # nothing changed: no second entry

    run_as(editor, "/admin/users/user/1/password/", change_password)
    event = AuditEvent.objects.get(action="update", model="users.user")
    assert event.changes["password"] == ["***", "***"]
    assert "a-new-secret-1" not in str(event.changes)


def test_unattributed_changes_are_not_recorded():
    Group.objects.create(name="Fixture data")
    assert not AuditEvent.objects.exists()


def test_shell_and_commands_are_attributed_to_system():
    with audit.command_scope(["manage.py", "shell"]):
        Group.objects.create(name="From the shell")
    event = AuditEvent.objects.get(model="auth.group")
    assert event.source == "cli"
    assert event.actor_name == "system (manage.py shell)"
    with audit.command_scope(["manage.py", "migrate"]):
        Group.objects.create(name="During migrate")
    assert AuditEvent.objects.count() == 1


def test_logins_and_failed_logins(editor, client):
    client.force_login(editor)
    login = AuditEvent.objects.get(action="login")
    assert login.actor == editor
    assert authenticate(username=editor.username, password="wrong") is None  # noqa: S106
    failed = AuditEvent.objects.get(action="login_failed")
    assert failed.actor is None
    assert failed.target == editor.username
    assert editor.username in failed.actor_name


def test_mcp_calls_group_tool_and_model_changes(editor):
    group = Group.objects.create(name="Before")
    with audit.scope(source="mcp", user=editor, client="MCP client: Claude"):
        services.records(
            editor,
            "update",
            "auth.group",
            object_id=group.pk,
            values={"name": "After"},
        )
    entries = insight.audit_log(editor)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["who"] == f"Ada Editor ({editor.username})"
    assert entry["source"] == "mcp"
    assert entry["client"] == "MCP client: Claude"
    assert entry["actions"][0]["tool"] == "records.update"
    assert entry["changes"][0]["changes"] == {"name": ["Before", "After"]}
    assert "records.update" in entry["summary"]
    assert "changed 1x auth.group" in entry["summary"]
    assert insight.audit_log(editor, who="ada", model="auth.")
    assert not insight.audit_log(editor, who="nobody")
    flat = insight.audit_log(editor, grouped=False, action="update")
    assert flat[0]["object"] == "After"
