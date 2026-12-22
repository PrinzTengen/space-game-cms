"""Keep size and SHA-256 of the external launcher files in step with the files.

The launcher builds are replaced under the same name on another server, so a
checksum typed into the CMS is wrong after the next release. The task measures
the files instead. The result proves an intact transfer, not who built the file.
"""

import hashlib
import http.client
import logging
import time
import urllib.request
from dataclasses import dataclass
from urllib.error import HTTPError

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from space_game.theme.downloads import LAUNCHER_PLATFORMS
from space_game.theme.downloads import is_measured_url
from space_game.theme.downloads import launcher_url
from space_game.theme.downloads import published_launcher_config
from space_game.theme.models import LauncherArtifact

logger = logging.getLogger(__name__)

SOCKET_TIMEOUT = 30
DOWNLOAD_DEADLINE = 5 * 60
# Longer than one file can take, so a crashed worker blocks only a few runs.
LOCK_TIMEOUT = 10 * 60
MAX_SIZE = 500 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


class SyncError(Exception):
    """The file could not be measured; the next run tries again."""


class SameHostRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: PLR0913, PLR0917
        if not is_measured_url(newurl):
            raise HTTPError(newurl, code, "Redirect to another host", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class Fingerprint:
    """What the server says about a file without sending it."""

    etag: str
    last_modified: str
    size: int | None

    @classmethod
    def of(cls, response):
        length = response.headers.get("Content-Length", "")
        return cls(
            etag=response.headers.get("ETag", ""),
            last_modified=response.headers.get("Last-Modified", ""),
            size=int(length) if length.isdecimal() else None,
        )


def open_url(url, method):
    if not is_measured_url(url):
        msg = f"Not a launcher file on our download server: {url}"
        raise SyncError(msg)
    request = urllib.request.Request(url, method=method)  # noqa: S310 - https checked
    opener = urllib.request.build_opener(SameHostRedirects)
    return opener.open(request, timeout=SOCKET_TIMEOUT)


def fingerprint(url):
    with open_url(url, "HEAD") as response:
        return Fingerprint.of(response)


def measure(url, expected):
    """Hash the file, provided it is `expected` from the first to the last byte."""
    digest = hashlib.sha256()
    received = 0
    deadline = time.monotonic() + DOWNLOAD_DEADLINE
    with open_url(url, "GET") as response:
        served = Fingerprint.of(response)
        # read1 returns what has arrived, so a trickling server cannot hold a
        # read open past the deadline.
        while chunk := response.read1(CHUNK_SIZE):
            received += len(chunk)
            if received > MAX_SIZE:
                msg = "File is larger than the limit"
                raise SyncError(msg)
            if time.monotonic() > deadline:
                msg = "Download took too long"
                raise SyncError(msg)
            digest.update(chunk)
    if not (served == expected == fingerprint(url)) or received != expected.size:
        msg = "File changed during the download"
        raise SyncError(msg)
    return digest.hexdigest()


def sync_artifact(url):
    """Update one file; return True if it had to be hashed again."""
    current = fingerprint(url)
    artifact, _ = LauncherArtifact.objects.get_or_create(url=url)
    stored = Fingerprint(artifact.etag, artifact.last_modified, artifact.size)
    if artifact.sha256 and stored == current:
        artifact.checked_at = timezone.now()
        artifact.save(update_fields=["checked_at"])
        return False
    # Hide the old checksum right away: it no longer matches the download.
    artifact.sha256 = ""
    artifact.size = current.size
    artifact.save(update_fields=["sha256", "size"])
    if current.size is None or not (current.etag or current.last_modified):
        msg = "Server sends no size or no ETag/Last-Modified, changes are undetectable"
        raise SyncError(msg)
    artifact.sha256 = measure(url, current)
    artifact.etag = current.etag
    artifact.last_modified = current.last_modified
    artifact.checked_at = timezone.now()
    artifact.save()
    return True


def launcher_urls():
    """Every measured file the published download pages link to."""
    configs = [{"platform": key} for key, _ in LAUNCHER_PLATFORMS]
    for key, _ in LAUNCHER_PLATFORMS:
        for lang, _ in settings.LANGUAGES:
            config = published_launcher_config(key, lang)
            if config and not config.get("launcher_file"):
                configs.append(config)
    return sorted({url for c in configs if is_measured_url(url := launcher_url(c))})


def sync_all():
    """Check all files; return {url: "updated" | "unchanged" | "busy" | "failed"}."""
    results = {}
    for url in launcher_urls():
        lock = f"launcher-sync:{hashlib.sha256(url.encode()).hexdigest()}"
        if not cache.add(lock, 1, LOCK_TIMEOUT):
            # The production cache hides Redis errors: without a lock in there,
            # nobody else is working on the file and the cache is down.
            if cache.get(lock) is None:
                logger.warning("Launcher checksum sync: no lock for %s", url)
                results[url] = "failed"
            else:
                results[url] = "busy"
            continue
        try:
            results[url] = "updated" if sync_artifact(url) else "unchanged"
        except (SyncError, OSError, http.client.HTTPException) as error:
            logger.warning("Launcher checksum sync failed for %s: %s", url, error)
            results[url] = "failed"
        finally:
            cache.delete(lock)
    return results
