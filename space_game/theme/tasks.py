from celery import shared_task

from space_game.theme.launcher_sync import sync_all


@shared_task(ignore_result=True)
def sync_launcher_checksums():
    """Measure launcher files that were replaced on the download server."""
    sync_all()
