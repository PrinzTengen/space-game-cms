"""Bot API keys, scopes, the acting Discord user and rate limits."""

# ruff: noqa: EM101 - team_error() takes a message code, not a message

import contextlib
import re
import unicodedata
from urllib.parse import unquote

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.exceptions import NotAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.throttling import SimpleRateThrottle

from space_game.team.errors import team_error
from space_game.team.events import Actor
from space_game.team.models import BotApiKey

DISCORD_ID = re.compile(r"^\d{15,22}$")
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class BotKeyAuthentication(BaseAuthentication):
    """Authorization: Bearer sgk_…"""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        if (
            settings.TEAM_API_REQUIRE_HTTPS
            and not request.is_secure()
            and not is_internal(request)
        ):
            raise team_error("https_required")
        key = BotApiKey.authenticate(header[len("Bearer ") :].strip())
        if key is None:
            raise AuthenticationFailed
        now = timezone.now()
        if key.last_used_at is None or (now - key.last_used_at).total_seconds() > 60:  # noqa: PLR2004
            BotApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
        return AnonymousUser(), key

    def authenticate_header(self, request):
        return 'Bearer realm="team"'


def is_internal(request):
    """A direct call from inside the Docker network (the bot on the same server).

    Two conditions: the Host is one of TEAM_API_INTERNAL_HOSTS (e.g. "django",
    which only resolves inside the network), and the request did not pass a
    proxy. nginx and Traefik always add X-Forwarded-For, so a request from the
    internet with a forged "Host: django" header is still not internal.
    """
    if "HTTP_X_FORWARDED_FOR" in request.META:
        return False
    host = request.get_host().rsplit(":", 1)[0].lower()
    return host in settings.TEAM_API_INTERNAL_HOSTS


class BotKeyScheme(OpenApiAuthenticationExtension):
    target_class = BotKeyAuthentication
    name = "BotApiKey"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "sgk_…"}


class KeyScope(BasePermission):
    """The key needs view.required_scope (None: any valid key)."""

    def has_permission(self, request, view):
        key = request.auth
        if not isinstance(key, BotApiKey):
            raise NotAuthenticated
        scope = getattr(view, "required_scope", None)
        if scope and not key.allows(scope):
            raise PermissionDenied(detail=scope)
        return True


def discord_actor(request, *, required):
    """The Discord member the bot acts for, from the X-Discord-User-* headers."""
    user_id = request.headers.get("X-Discord-User-Id", "").strip()
    name = clean_name(request.headers.get("X-Discord-User-Name", ""))
    if not user_id or not name:
        if required:
            raise team_error("discord_user_missing")
        key = request.auth
        return Actor(name=f"Bot key {key.name}" if key else "Bot")
    if not DISCORD_ID.match(user_id):
        raise team_error("discord_user_invalid")
    return Actor(name=name, discord_id=user_id)


def clean_name(raw):
    """Display name from the header: percent-encoded UTF-8 (raw text still works).

    Control and format characters (bidi overrides, zero-width) are removed so
    a name cannot rearrange audit entries.
    """
    text = unquote(raw)
    with contextlib.suppress(UnicodeEncodeError, UnicodeDecodeError):
        text = text.encode("latin-1").decode("utf-8")  # raw UTF-8 bytes
    text = "".join(
        char for char in text if unicodedata.category(char) not in {"Cc", "Cf"}
    )
    return " ".join(text.split())[:100]


DEFAULT_RATES = {"key": "600/min", "discord_user": "20/min", "self_delete": "10/hour"}


def _rate(name):
    return settings.TEAM_API_RATES.get(name, DEFAULT_RATES[name])


class KeyThrottle(SimpleRateThrottle):
    scope = "team_key"

    def get_rate(self):
        return _rate("key")

    def get_cache_key(self, request, view):
        key = request.auth
        if not isinstance(key, BotApiKey):
            return None
        return f"throttle_team_key_{key.pk}"


class SelfDeleteThrottle(SimpleRateThrottle):
    """Deleting an own profile: a few per key and hour."""

    scope = "team_self_delete"

    def get_rate(self):
        return _rate("self_delete")

    def get_cache_key(self, request, view):
        key = request.auth
        if request.method != "DELETE" or not isinstance(key, BotApiKey):
            return None
        return f"throttle_team_self_delete_{key.pk}"


class DiscordUserThrottle(SimpleRateThrottle):
    """Per Discord member, for changes only, so one user cannot flood."""

    scope = "team_discord_user"

    def get_rate(self):
        return _rate("discord_user")

    def get_cache_key(self, request, view):
        user_id = request.headers.get("X-Discord-User-Id", "")
        if request.method in {"GET", "HEAD", "OPTIONS"} or not DISCORD_ID.match(
            user_id,
        ):
            return None
        return f"throttle_team_discord_{user_id}"
