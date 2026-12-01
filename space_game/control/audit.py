"""Site-wide audit trail: who changed what, from where.

Every change to a model (admin, CMS editor, MCP, REST API, shell), every
many-to-many change and every login/logout/failed login is stored as an
AuditEvent with the actor's name. Events of one request or MCP call share a
request_id so they can be read as one action.

The actor comes from a context set by AuditContextMiddleware (web requests),
the MCP executor or manage.py (shell and management commands). Changes made
outside any context (e.g. Celery tasks, test factories) are not recorded.
"""

import contextvars
import json
import re
import uuid
from contextlib import contextmanager
from contextlib import nullcontext

from django.apps import apps as global_apps
from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.signals import user_logged_out
from django.contrib.auth.signals import user_login_failed
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models.signals import m2m_changed
from django.db.models.signals import post_delete
from django.db.models.signals import post_save
from django.db.models.signals import pre_save

_context = contextvars.ContextVar("space_game_audit", default=None)

# Models whose rows are bookkeeping, caches or secrets, not editorial changes.
EXCLUDED_APPS = {
    "admin",
    "contenttypes",
    "django_celery_beat",
    "django_celery_results",
    "easy_thumbnails",
    "menus",
    "sessions",
}
EXCLUDED_MODELS = {
    "auth.permission",
    "cms.placeholder",
    "cms.usersettings",
    "control.auditevent",
    "control.upload",
    "oauth2_provider.accesstoken",
    "oauth2_provider.grant",
    "oauth2_provider.idtoken",
    "oauth2_provider.refreshtoken",
    "team.teamevent",
}
# Fields that change as a side effect and alone are not worth an entry.
IGNORED_FIELDS = {"last_login", "last_used_at"}
SENSITIVE = re.compile(r"password|secret|token|otp|recovery|code_hash|key_hash", re.I)
SENSITIVE_MODELS = {"mfa.authenticator": {"data"}}
SKIPPED_COMMANDS = {"migrate", "makemigrations", "runserver", "test", "collectstatic"}
MAX_VALUE = 300
MAX_EVENTS_PER_CONTEXT = 500


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


@contextmanager
def scope(*, source, user=None, request=None, client="", ip=None, actor_name=""):  # noqa: PLR0913
    """Attribute everything inside to user (or request.user) from source.

    actor_name names an actor without a Django user, e.g. a Discord member
    acting through the bot.
    """
    token = _context.set(
        {
            "source": source,
            "user": user,
            "request": request,
            "client": client,
            "ip": ip,
            "actor_name": actor_name,
            "request_id": uuid.uuid4().hex,
            "count": 0,
        },
    )
    try:
        yield
    finally:
        _context.reset(token)


def current():
    return _context.get()


def actor_of(ctx):
    if ctx is None:
        return None
    user = ctx["user"]
    if user is None and ctx["request"] is not None:
        user = getattr(ctx["request"], "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return user


def display_name(user):
    if user is None:
        return ""
    name = getattr(user, "name", "") or ""
    if not name and getattr(user, "first_name", None) is not None:
        name = user.get_full_name().strip()
    username = user.get_username()
    return f"{name} ({username})" if name and name != username else username


def _attributed(ctx):
    """Only record when someone (or an explicit shell/command run) acted."""
    return ctx is not None and (
        actor_of(ctx) is not None or ctx["source"] == "cli" or bool(ctx["actor_name"])
    )


def record(  # noqa: PLR0913
    *,
    action,
    tool="",
    target="",
    model="",
    object_id="",
    object_repr="",
    changes=None,
    user=None,
    source=None,
    actor_name="",
):
    from space_game.control.models import AuditEvent  # noqa: PLC0415

    ctx = current()
    actor = user or actor_of(ctx)
    if not getattr(actor, "is_authenticated", False):
        actor = None
    request_id = ctx["request_id"] if ctx else uuid.uuid4().hex
    return AuditEvent.objects.create(
        actor=actor if actor and actor.pk else None,
        actor_name=(
            actor_name
            or display_name(actor)
            or (ctx["actor_name"] if ctx else "")
            or _system_name(ctx)
        )[:255],
        source=source or (ctx["source"] if ctx else "system"),
        client=(ctx["client"] if ctx else "")[:120],
        ip=ctx["ip"] if ctx else None,
        request_id=request_id,
        action=action,
        tool=tool[:80],
        target=str(target)[:255],
        model=model[:100],
        object_id=str(object_id)[:64],
        object_repr=str(object_repr)[:255],
        changes=changes or {},
    )


def _system_name(ctx):
    if ctx and ctx["source"] == "cli":
        return "system (" + (ctx["client"] or "manage.py") + ")"
    return "system"


def source_for(request):
    path = request.path_info
    if f"/{settings.ADMIN_URL}" in path:
        return "admin"
    if path.startswith("/api/"):
        return "api"
    return "web"


def client_ip(request):
    return request.META.get("REMOTE_ADDR") or None


class AuditContextMiddleware:
    """Attribute model changes during a request to request.user."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with scope(
            source=source_for(request),
            request=request,
            ip=client_ip(request),
        ):
            return self.get_response(request)


def command_scope(argv):
    """manage.py: attribute shell and management command changes."""
    command = argv[1] if len(argv) > 1 else ""
    if command in SKIPPED_COMMANDS or not command:
        return nullcontext()
    return scope(source="cli", client=" ".join(["manage.py", *argv[1:3]])[:120])


# ---------------------------------------------------------------------------
# Model signals
# ---------------------------------------------------------------------------


def label_of(model):
    return f"{model._meta.app_label}.{model._meta.model_name}"  # noqa: SLF001


def tracked(model):
    meta = model._meta  # noqa: SLF001
    if meta.apps is not global_apps or meta.auto_created:
        return False  # historical models in migrations; m2m through rows
    return (
        meta.app_label not in EXCLUDED_APPS and label_of(model) not in EXCLUDED_MODELS
    )


def _fields(model):
    return [
        field
        for field in model._meta.concrete_fields  # noqa: SLF001
        if not field.primary_key
        and not getattr(field, "auto_now", False)
        and not getattr(field, "auto_now_add", False)
        and field.name not in IGNORED_FIELDS
    ]


def _plain(value):
    try:
        value = json.loads(json.dumps(value, cls=DjangoJSONEncoder))
    except TypeError, ValueError:
        value = str(value)
    if isinstance(value, str) and len(value) > MAX_VALUE:
        return value[:MAX_VALUE] + "…"
    if isinstance(value, (dict, list)):
        text = json.dumps(value)
        if len(text) > MAX_VALUE:
            return text[:MAX_VALUE] + "…"
    return value


def _masked(model, field_name):
    return bool(SENSITIVE.search(field_name)) or field_name in SENSITIVE_MODELS.get(
        label_of(model),
        set(),
    )


def _snapshot(model, values):
    return {
        name: "***" if _masked(model, name) else _plain(value)
        for name, value in values.items()
    }


def _repr(instance):
    try:
        return str(instance)
    except Exception:  # noqa: BLE001 - __str__ of third-party models may fail
        return f"{instance.__class__.__name__} #{instance.pk}"


def _budget(ctx):
    ctx["count"] += 1
    return ctx["count"] <= MAX_EVENTS_PER_CONTEXT


def before_save(sender, instance, *, raw=False, **kwargs):
    ctx = current()
    if raw or not _attributed(ctx) or not tracked(sender) or instance.pk is None:
        return
    attnames = [field.attname for field in _fields(sender)]
    instance._audit_before = (  # noqa: SLF001
        sender._base_manager.filter(pk=instance.pk).values(*attnames).first()  # noqa: SLF001
    )


def after_save(sender, instance, *, created, raw=False, **kwargs):
    ctx = current()
    if raw or not _attributed(ctx) or not tracked(sender):
        return
    now = {
        field.attname: field.value_from_object(instance) for field in _fields(sender)
    }
    before = getattr(instance, "_audit_before", None)
    instance._audit_before = None  # noqa: SLF001
    if created or before is None:
        changes = {
            name: [None, value]
            for name, value in _snapshot(sender, now).items()
            if value not in (None, "", [], {})
        }
        action = "create"
    else:
        old, new = _snapshot(sender, before), _snapshot(sender, now)
        changes = {
            name: [old.get(name), new[name]]
            for name in new
            if _plain(before.get(name)) != _plain(now[name])
        }
        if not changes:
            return
        action = "update"
    if not _budget(ctx):
        return
    record(
        action=action,
        model=label_of(sender),
        object_id=instance.pk,
        object_repr=_repr(instance),
        changes=changes,
    )


def after_delete(sender, instance, **kwargs):
    ctx = current()
    if not _attributed(ctx) or not tracked(sender) or not _budget(ctx):
        return
    record(
        action="delete",
        model=label_of(sender),
        object_id=instance.pk,
        object_repr=_repr(instance),
    )


def m2m(sender, instance, *, action, reverse, model, pk_set, **kwargs):  # noqa: PLR0913
    ctx = current()
    if action not in {"post_add", "post_remove", "post_clear"}:
        return
    owner = instance.__class__
    if not _attributed(ctx) or not tracked(owner) or not _budget(ctx):
        return
    # Forward (user.groups.add) names the field; reverse (group.user_set.add)
    # names the other model and its field, e.g. "users.user.groups".
    side = model if reverse else owner
    name = next(
        (
            f.name
            for f in side._meta.many_to_many  # noqa: SLF001
            if f.remote_field.through is sender
        ),
        "",
    )
    field = f"{label_of(model)}.{name}".rstrip(".") if reverse else name
    labels = (
        [_repr(item) for item in model._base_manager.filter(pk__in=pk_set)][:50]  # noqa: SLF001
        if pk_set
        else []
    )
    verb = {"post_add": "added", "post_remove": "removed", "post_clear": "cleared"}
    record(
        action="update",
        model=label_of(owner),
        object_id=instance.pk,
        object_repr=_repr(instance),
        changes={field: {verb[action]: labels}},
    )


# ---------------------------------------------------------------------------
# Authentication signals
# ---------------------------------------------------------------------------


def _auth_scope(request):
    if request is None or current() is not None:
        return nullcontext()
    return scope(source=source_for(request), request=request, ip=client_ip(request))


def logged_in(sender, request, user, **kwargs):
    with _auth_scope(request):
        record(action="login", user=user, target=display_name(user))


def logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    with _auth_scope(request):
        record(action="logout", user=user, target=display_name(user))


def login_failed(sender, credentials, request=None, **kwargs):
    attempted = str(
        credentials.get("username")
        or credentials.get("email")
        or credentials.get("login")
        or "",
    )[:150]
    with _auth_scope(request):
        record(
            action="login_failed",
            target=attempted,
            actor_name=f"unknown ({attempted})" if attempted else "unknown",
        )


def connect():
    pre_save.connect(before_save, dispatch_uid="audit_before_save")
    post_save.connect(after_save, dispatch_uid="audit_after_save")
    post_delete.connect(after_delete, dispatch_uid="audit_after_delete")
    m2m_changed.connect(m2m, dispatch_uid="audit_m2m")
    user_logged_in.connect(logged_in, dispatch_uid="audit_login")
    user_logged_out.connect(logged_out, dispatch_uid="audit_logout")
    user_login_failed.connect(login_failed, dispatch_uid="audit_login_failed")
