from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from space_game.team.events import deliver
from space_game.team.events import webhooks_enabled
from space_game.team.models import TeamEvent

MAX_RETRIES = 8


@shared_task(bind=True, max_retries=MAX_RETRIES, ignore_result=True)
def deliver_event(self, event_id):
    """Push one event to TEAM_WEBHOOK_URL, retrying with backoff."""
    event = TeamEvent.objects.filter(pk=event_id, delivered_at__isnull=True).first()
    if event is None or not webhooks_enabled():
        return
    try:
        deliver(event)
    except OSError as error:
        TeamEvent.objects.filter(pk=event.pk).update(attempts=event.attempts + 1)
        raise self.retry(
            exc=error,
            countdown=min(30 * 2**self.request.retries, 3600),
        ) from error


@shared_task(ignore_result=True)
def prune_events():
    """Delete events older than TEAM_EVENT_RETENTION_DAYS (they hold profile data)."""
    cutoff = timezone.now() - timedelta(days=settings.TEAM_EVENT_RETENTION_DAYS)
    deleted, _ = TeamEvent.objects.filter(created__lt=cutoff).delete()
    return deleted
