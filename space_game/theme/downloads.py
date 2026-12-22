"""Editable download content and published launcher destinations."""

from urllib.parse import urlsplit

from cms.models import PageContent
from cms.models import Placeholder
from cms.utils.placeholder import rescan_placeholders_for_obj
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.template.defaultfilters import filesizeformat
from filer.models import File

from space_game.theme.buttons import add_plugin
from space_game.theme.design import catalog
from space_game.theme.design import language
from space_game.theme.models import LauncherArtifact

DOWNLOAD_PLUGIN_TYPES = (
    "SpaceGameDownloadHeaderPlugin",
    "SpaceGameDownloadStepsPlugin",
    "SpaceGameDownloadStepPlugin",
    "SpaceGameLauncherPlugin",
    "SpaceGameLauncherPlatformPlugin",
    "SpaceGameDownloadInfoPlugin",
)

# Keys are part of the public route /launcher/<key>/ and of saved plugin data:
# add new platforms here, never rename existing keys.
LAUNCHER_PLATFORMS = (
    ("win", "Windows"),
    ("linux", "Linux"),
    ("mac-arm", "Mac · Apple Silicon"),
    ("mac-intel", "Mac · Intel"),
)
LAUNCHER_PLATFORM_KEYS = frozenset(key for key, _ in LAUNCHER_PLATFORMS)


def localized(value, lang):
    """Return the language variant of a {"de": ..., "en": ...} catalog value."""
    if isinstance(value, dict):
        return value.get(lang) or value.get("en", "")
    return value


def launcher_url(config):
    destination = config.get("download_url") or settings.SG_LAUNCHER_URLS.get(
        config.get("platform"),
        "",
    )
    try:
        URLValidator(schemes=["https"])(destination)
    except ValidationError:
        return ""
    return destination


def is_measured_url(url):
    """Whether the sync task measures this file (https, our launcher directory)."""
    base = urlsplit(settings.SG_LAUNCHER_BASE_URL)
    try:
        target = urlsplit(url)
        port = target.port
    except ValueError:
        return False
    return (
        target.scheme == "https"
        and target.hostname == base.hostname
        and port in {None, 443}
        and "@" not in target.netloc
        and target.path.startswith(base.path)
        and ".." not in target.path
    )


def launcher_facts(config, attached=None):
    """Return the size and checksum to show for a platform.

    Files on our download server are replaced in place, so only measured values
    are shown for them. Uploads and other hosts use the fields of the plugin.
    """
    url = launcher_url(config)
    if config.get("launcher_file") or not is_measured_url(url):
        return {
            "size": filesizeformat(attached.size)
            if attached
            else config.get("size", ""),
            "checksum": config.get("checksum", ""),
        }
    artifact = LauncherArtifact.objects.filter(url=url).first()
    return {
        "size": filesizeformat(artifact.size) if artifact and artifact.size else "",
        "checksum": artifact.sha256 if artifact else "",
    }


def launcher_file(config):
    reference = config.get("launcher_file")
    if not isinstance(reference, dict) or reference.get("model") not in {
        "filer.file",
        "filer.image",
    }:
        return None
    try:
        file_id = int(reference.get("pk"))
    except ValueError, TypeError:
        return None
    attached = File.objects.filter(pk=file_id, is_public=True).first()
    return attached if attached and attached.file else None


def published_launcher_config(platform, lang=None):
    if platform not in LAUNCHER_PLATFORM_KEYS:
        return None
    pages = PageContent.objects.filter(
        page__reverse_id="download",
        page__site_id=settings.SITE_ID,
    )
    content = pages.filter(language=lang or language()).first()
    content = content or pages.filter(language="en").first()
    if content is None:
        return {"platform": platform}
    for placeholder in content.placeholders.all():
        for plugin in (
            placeholder.get_plugins()
            .filter(
                plugin_type="SpaceGameLauncherPlatformPlugin",
                parent__plugin_type="SpaceGameLauncherPlugin",
                language=content.language,
            )
            .order_by("position")
        ):
            instance = plugin.get_plugin_instance()[0]
            if instance.config.get("platform") == platform:
                return instance.config
    return None


def add_default_download_plugins(content):
    data = catalog()
    strings = data["strings"][content.language]["dl"]
    scanned = rescan_placeholders_for_obj(content)
    # CMS marks newly scanned placeholders as empty in its prefetch cache.
    # Reload them so successive root plugins receive distinct positions.
    fresh = Placeholder.objects.in_bulk(p.pk for p in scanned.values())
    placeholders = {slot: fresh[p.pk] for slot, p in scanned.items()}
    lang = content.language
    add_plugin(
        placeholders["download_header"],
        "SpaceGameDownloadHeaderPlugin",
        lang,
        config={
            "eyebrow": strings["label"],
            "title": strings["title"],
            "subtitle": strings["lead"],
        },
    )
    steps = add_plugin(
        placeholders["download_steps"],
        "SpaceGameDownloadStepsPlugin",
        lang,
        config={"title": strings["stepsLabel"]},
    )
    for step in strings["steps"]:
        add_plugin(
            steps.placeholder,
            "SpaceGameDownloadStepPlugin",
            lang,
            target=steps,
            config={"title": step["title"], "description": step["description"]},
        )
    launcher = add_plugin(
        placeholders["launcher"],
        "SpaceGameLauncherPlugin",
        lang,
        config={
            "title": strings["osTitle"],
            "platform_label": strings["osLabel"],
            "file_label": strings["file"],
            "size_label": strings["size"],
            "version_label": strings["version"],
            "checksum_label": strings["sha"],
            "download_label": strings["dlBtn"],
            "install_label": strings["installLabel"],
            "unavailable_text": strings["unavailable"],
        },
    )
    for platform in data["platforms"]:
        add_launcher_platform(launcher, platform, strings)
    for config in [
        {
            "title": strings["communityTitle"],
            "description": strings["communityText"],
            "items": "\n".join(strings["communityItems"]),
            "button_label": strings["communityButton"],
            "button_link": {"external_link": settings.SG_DISCORD_URL},
        },
        {
            "title": strings["reqTitle"],
            "description": strings["reqText"],
            "items": "",
            "button_label": strings["reqBtn"],
            "button_link": {"external_link": "/faq/"},
        },
    ]:
        add_plugin(
            placeholders["download_sidebar"],
            "SpaceGameDownloadInfoPlugin",
            lang,
            config=config,
        )


def add_launcher_platform(launcher, platform, strings):
    """Add one catalog platform (with its download button) to a launcher plugin."""
    lang = launcher.language
    return add_plugin(
        launcher.placeholder,
        "SpaceGameLauncherPlatformPlugin",
        lang,
        target=launcher,
        config={
            "platform": platform["key"],
            "title": localized(platform["label"], lang),
            "description": localized(platform["sub"], lang),
            # Empty: the route falls back to settings.SG_LAUNCHER_URLS.
            "download_url": "",
            "launcher_file": None,
            "filename": platform["file"],
            "size": "",
            "version": "",
            "checksum": "",
            "instructions": strings["install"][platform["key"]],
        },
    )


def missing_launcher_platforms(content):
    """Yield (launcher plugin, catalog platform) for platforms a page lacks."""
    platforms = catalog()["platforms"]
    for placeholder in content.placeholders.all():
        for plugin in placeholder.get_plugins().filter(
            plugin_type="SpaceGameLauncherPlugin",
            language=content.language,
        ):
            present = {
                child.get_plugin_instance()[0].config.get("platform")
                for child in plugin.get_children().filter(
                    plugin_type="SpaceGameLauncherPlatformPlugin",
                )
            }
            for platform in platforms:
                if platform["key"] not in present:
                    yield plugin, platform


def add_missing_launcher_platforms(content):
    """Append catalog platforms missing from the page's launcher plugins."""
    strings = catalog()["strings"][content.language]["dl"]
    added = []
    for plugin, platform in list(missing_launcher_platforms(content)):
        plugin.refresh_from_db()
        add_launcher_platform(plugin, platform, strings)
        added.append(platform["key"])
    return added
