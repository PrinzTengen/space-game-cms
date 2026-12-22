"""Measured size and SHA-256 of launcher files that are replaced in place."""

import hashlib
import io
from email.message import Message
from urllib.error import HTTPError
from urllib.error import URLError

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from djangocms_versioning.models import Version

from space_game.theme import launcher_sync
from space_game.theme.downloads import is_measured_url
from space_game.theme.launcher_sync import SyncError
from space_game.theme.launcher_sync import sync_all
from space_game.theme.launcher_sync import sync_artifact
from space_game.theme.models import LauncherArtifact
from space_game.theme.tasks import sync_launcher_checksums
from space_game.users.tests.factories import UserFactory
from tests.test_downloads import download_page
from tests.test_downloads import windows

pytestmark = pytest.mark.django_db

WIN = django_settings.SG_LAUNCHER_URLS["win"]
OLD_HASH = "a" * 64


def sha(body):
    return hashlib.sha256(body).hexdigest()


class Response(io.BytesIO):
    def __init__(self, body, headers):
        super().__init__(body)
        self.headers = Message()
        for name, value in headers.items():
            self.headers[name] = value


class Server:
    """Stands in for the download server; every file is `body` unless set."""

    def __init__(self):
        self.body = b"launcher one"
        self.calls = []
        self.down = False
        self.validators = True
        self.after_get = None

    def open(self, url, method):
        self.calls.append((method, url))
        if self.down:
            msg = "down"
            raise URLError(msg)
        headers = {"Content-Length": str(len(self.body))}
        if self.validators:
            headers["ETag"] = f'"{sha(self.body)[:12]}"'
        response = Response(self.body if method == "GET" else b"", headers)
        if method == "GET" and self.after_get:
            self.after_get()
        return response

    @property
    def downloads(self):
        return [url for method, url in self.calls if method == "GET"]


@pytest.fixture
def server(monkeypatch):
    cache.clear()
    fake = Server()
    monkeypatch.setattr(launcher_sync, "open_url", fake.open)
    yield fake
    cache.clear()


@pytest.fixture
def download_site():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("apply_design_system", username=user.username)
    return user


def test_new_file_is_measured_and_unchanged_file_is_not_downloaded_again(server):
    assert sync_artifact(WIN) is True
    artifact = LauncherArtifact.objects.get(url=WIN)
    assert artifact.sha256 == sha(server.body)
    assert artifact.size == len(server.body)
    first_check = artifact.checked_at

    assert sync_artifact(WIN) is False
    assert server.downloads == [WIN]
    artifact.refresh_from_db()
    assert artifact.checked_at > first_check


def test_replaced_file_gets_its_new_checksum(server):
    sync_artifact(WIN)
    server.body = b"launcher two"  # same length: only the ETag differs
    assert sync_artifact(WIN) is True
    assert LauncherArtifact.objects.get(url=WIN).sha256 == sha(b"launcher two")


def test_file_replaced_during_download_stores_no_checksum(server):
    sync_artifact(WIN)
    server.body = b"launcher two"
    server.after_get = lambda: setattr(server, "body", b"launcher three")
    with pytest.raises(SyncError):
        sync_artifact(WIN)
    assert LauncherArtifact.objects.get(url=WIN).sha256 == ""

    server.after_get = None
    sync_artifact(WIN)
    assert LauncherArtifact.objects.get(url=WIN).sha256 == sha(b"launcher three")


def test_unreachable_server_keeps_last_values_and_reports_failure(server):
    sync_all()
    server.down = True
    assert set(sync_all().values()) == {"failed"}
    assert LauncherArtifact.objects.get(url=WIN).sha256 == sha(server.body)
    with pytest.raises(CommandError):
        call_command("sync_launcher_checksums")


def test_file_without_validators_never_shows_a_checksum(server):
    server.validators = False
    with pytest.raises(SyncError):
        sync_artifact(WIN)
    assert LauncherArtifact.objects.get(url=WIN).sha256 == ""
    assert server.downloads == []


def test_oversized_file_is_rejected(server, monkeypatch):
    monkeypatch.setattr(launcher_sync, "MAX_SIZE", 3)
    with pytest.raises(SyncError):
        sync_artifact(WIN)
    assert LauncherArtifact.objects.get(url=WIN).sha256 == ""


def test_running_sync_is_not_started_twice(server, monkeypatch):
    monkeypatch.setattr(launcher_sync.cache, "add", lambda *args: False)
    monkeypatch.setattr(launcher_sync.cache, "get", lambda *args: 1)
    assert set(sync_all().values()) == {"busy"}
    assert server.calls == []
    with pytest.raises(CommandError):
        call_command("sync_launcher_checksums")


def test_cache_outage_is_reported_as_failure(server, monkeypatch):
    monkeypatch.setattr(launcher_sync.cache, "add", lambda *args: False)
    assert set(sync_all().values()) == {"failed"}
    assert server.calls == []


def test_download_stops_at_the_deadline(server, monkeypatch):
    monkeypatch.setattr(launcher_sync, "DOWNLOAD_DEADLINE", -1)
    with pytest.raises(SyncError, match="too long"):
        sync_artifact(WIN)
    assert LauncherArtifact.objects.get(url=WIN).sha256 == ""


def test_task_may_run_longer_than_the_project_wide_limit():
    files = len(django_settings.SG_LAUNCHER_URLS)
    needed = files * launcher_sync.DOWNLOAD_DEADLINE
    assert sync_launcher_checksums.soft_time_limit > needed
    assert sync_launcher_checksums.time_limit > sync_launcher_checksums.soft_time_limit


@pytest.mark.parametrize(
    "url",
    [
        WIN,
        WIN.replace("spacegame.monkey.cab", "SpaceGame.Monkey.Cab"),
        WIN.replace(".cab/", ".cab:443/"),
    ],
)
def test_other_spellings_of_our_server_are_measured(url):
    assert is_measured_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/launcher.exe",
        WIN.replace("https://", "http://"),
        WIN.replace("https://", "https://user@"),
        WIN.replace(".cab/", ".cab:8443/"),
        "https://spacegame.monkey.cab.example.com/x.exe",
        "https://spacegame.monkey.cab/account/imprint",
        "https://spacegame.monkey.cab/download/launcher/../../account/imprint",
        WIN.replace(".cab/", ".cab:port/"),
    ],
)
def test_only_our_download_server_is_contacted(url):
    with pytest.raises(SyncError):
        launcher_sync.open_url(url, "HEAD")
    with pytest.raises(HTTPError):
        launcher_sync.SameHostRedirects().redirect_request(
            None,
            None,
            302,
            "Found",
            Message(),
            url,
        )


def test_task_covers_all_platforms_once(download_site, server):
    sync_launcher_checksums()
    assert sorted(server.downloads) == sorted(django_settings.SG_LAUNCHER_URLS.values())


def publish_windows(user, lang, **config):
    draft = Version.objects.get_for_content(download_page(lang)).copy(user)
    platform = windows(draft.content)
    platform.config.update(config)
    platform.save()
    draft.publish(user)


@pytest.mark.parametrize("lang", ["en", "de"])
def test_page_shows_measured_values_instead_of_typed_ones(
    download_site,
    server,
    client,
    lang,
):
    publish_windows(
        download_site,
        lang,
        download_url=WIN,
        checksum=OLD_HASH,
        size="999 MB",
    )
    client.cookies["django_language"] = lang

    before = client.get("/download/").content.decode()
    assert f'lang="{lang}"' in before
    assert OLD_HASH not in before
    assert "999 MB" not in before

    sync_all()
    after = client.get("/download/").content.decode()
    assert sha(server.body) in after
    assert OLD_HASH not in after


def test_typed_checksum_still_applies_to_other_servers(download_site, server, client):
    url = "https://example.com/other.exe"
    publish_windows(
        download_site,
        "en",
        download_url=url,
        checksum=OLD_HASH,
        size="999 MB",
    )
    sync_all()
    assert url not in server.downloads
    page = client.get("/download/").content.decode()
    assert OLD_HASH in page
    assert "999 MB" in page
