"""Event outbox for the bot: a pollable feed and optional signed webhooks.

Every change made through the team services adds a TeamEvent. The bot reads
them with ``GET /api/v1/team/events?after=<id>``. When TEAM_WEBHOOK_URL is
set, each event is also POSTed there, signed with HMAC-SHA256:

    X-Team-Event: person.approved
    X-Team-Signature: t=<unix time>,v1=<hex hmac of "<t>.<body>">
"""

import hashlib
import hmac
import json
import time
import urllib.request
from dataclasses import dataclass

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

from space_game.team.models import TeamEvent

WEBHOOK_TIMEOUT = 10


@dataclass(frozen=True)
class Actor:
    """Who acted: a Discord member through the bot or a CMS user."""

    name: str
    discord_id: str = ""

    @property
    def label(self):
        return (
            f"{self.name} (Discord {self.discord_id})"
            if self.discord_id
            else (self.name)
        )

    @property
    def review_label(self):
        return (
            f"discord:{self.discord_id} {self.name}"[:150]
            if self.discord_id
            else (self.name[:150])
        )


def emit(event_type, actor, **payload):
    event = TeamEvent.objects.create(
        type=event_type,
        actor=actor.name[:255] if actor else "",
        actor_discord_id=actor.discord_id if actor else "",
        payload=json.loads(json.dumps(payload, cls=DjangoJSONEncoder)),
    )
    if webhooks_enabled():
        from space_game.team.tasks import deliver_event  # noqa: PLC0415

        transaction.on_commit(lambda: deliver_event.delay(event.pk))
    return event


def webhooks_enabled():
    url = settings.TEAM_WEBHOOK_URL
    if not url or not settings.TEAM_WEBHOOK_SECRET:
        return False
    return url.startswith("https://") or (settings.DEBUG and url.startswith("http://"))


def signature(body, timestamp, secret):
    message = f"{timestamp}.".encode() + body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def deliver(event):
    """POST one event to the webhook; raises OSError on failure."""
    body = json.dumps(event.as_dict(), cls=DjangoJSONEncoder).encode()
    timestamp = int(time.time())
    request = urllib.request.Request(  # noqa: S310 - https enforced in webhooks_enabled
        settings.TEAM_WEBHOOK_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "space-game-cms/team-webhook",
            "X-Team-Event": event.type,
            "X-Team-Event-Id": str(event.pk),
            "X-Team-Signature": signature(
                body,
                timestamp,
                settings.TEAM_WEBHOOK_SECRET,
            ),
        },
    )
    with urllib.request.urlopen(request, timeout=WEBHOOK_TIMEOUT) as response:  # noqa: S310
        status = response.status
    if not 200 <= status < 300:  # noqa: PLR2004
        msg = f"Webhook answered {status}"
        raise OSError(msg)
    event.delivered_at = timezone.now()
    event.save(update_fields=["delivered_at"])
