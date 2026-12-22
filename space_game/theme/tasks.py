from celery import shared_task

from space_game.theme.launcher_sync import sync_all


# The project-wide limits (1 and 5 minutes) are too short to download every file
# after a release. Locks per file keep the next runs from doing the work twice.
@shared_task(ignore_result=True, soft_time_limit=30 * 60, time_limit=31 * 60)
def sync_launcher_checksums():
    """Measure launcher files that were replaced on the download server."""
    sync_all()
