"""Social links of team members: platform registry, parsing and validation.

Used by the admin forms and the bot API. Every error carries a stable code and
a German and English message so the Discord bot can show it to the user.
"""

# ruff: noqa: EM101 - link_error() takes a message code, not a message
import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.parse import urlunsplit

from django.core.exceptions import ValidationError

MAX_LINKS = 8
MAX_URL_LENGTH = 200
HANDLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


@dataclass(frozen=True)
class Platform:
    key: str
    label: str
    hosts: tuple[str, ...]  # empty: any public host (website)
    handle_url: str = ""  # "{}" is replaced by the handle
    aliases: tuple[str, ...] = ()
    subdomain_profiles: bool = False  # itch.io: name.itch.io


PLATFORMS = {
    platform.key: platform
    for platform in [
        Platform(
            "instagram",
            "Instagram",
            ("instagram.com",),
            "https://www.instagram.com/{}",
            ("insta", "ig"),
        ),
        Platform("github", "GitHub", ("github.com",), "https://github.com/{}", ("gh",)),
        Platform(
            "x",
            "X",
            ("x.com", "twitter.com"),
            "https://x.com/{}",
            ("twitter",),
        ),
        Platform(
            "youtube",
            "YouTube",
            ("youtube.com", "youtu.be"),
            "https://www.youtube.com/@{}",
            ("yt",),
        ),
        Platform("twitch", "Twitch", ("twitch.tv",), "https://www.twitch.tv/{}"),
        Platform(
            "linkedin",
            "LinkedIn",
            ("linkedin.com",),
            "https://www.linkedin.com/in/{}",
        ),
        Platform(
            "bluesky",
            "Bluesky",
            ("bsky.app",),
            "https://bsky.app/profile/{}",
            ("bsky",),
        ),
        Platform(
            "artstation",
            "ArtStation",
            ("artstation.com",),
            "https://www.artstation.com/{}",
        ),
        Platform(
            "itch",
            "itch.io",
            ("itch.io",),
            "https://{}.itch.io",
            ("itchio",),
            subdomain_profiles=True,
        ),
        Platform(
            "tiktok",
            "TikTok",
            ("tiktok.com",),
            "https://www.tiktok.com/@{}",
        ),
        Platform("steam", "Steam", ("steamcommunity.com",)),
        Platform(
            "website",
            "Website",
            (),
            aliases=("web", "homepage", "site", "webseite", "portfolio", "blog"),
        ),
    ]
}
CHOICES = [(platform.key, platform.label) for platform in PLATFORMS.values()]

MESSAGES = {
    "unknown_platform": (
        "Unbekannte Plattform „{value}“. Erlaubt: {allowed}.",
        "Unknown platform “{value}”. Allowed: {allowed}.",
    ),
    "empty": (
        "Bitte gib einen Link oder Benutzernamen an.",
        "Please enter a link or user name.",
    ),
    "too_long": (
        "Der Link ist länger als {max} Zeichen.",
        "The link is longer than {max} characters.",
    ),
    "invalid_handle": (
        "„{value}“ ist kein gültiger Benutzername.",
        "“{value}” is not a valid user name.",
    ),
    "handle_not_supported": (
        "Für {platform} bitte die vollständige URL angeben.",
        "Please enter the full URL for {platform}.",
    ),
    "invalid_url": (
        "„{value}“ ist keine gültige URL.",
        "“{value}” is not a valid URL.",
    ),
    "insecure": (
        "Nur https-Links sind erlaubt.",
        "Only https links are allowed.",
    ),
    "credentials": (
        "Links dürfen keine Zugangsdaten enthalten.",
        "Links must not contain credentials.",
    ),
    "private_host": (
        "Der Link muss auf eine öffentliche Domain zeigen.",
        "The link must point to a public domain.",
    ),
    "wrong_host": (
        "Ein {platform}-Link muss auf {hosts} zeigen.",
        "A {platform} link must point to {hosts}.",
    ),
    "missing_profile": (
        "Der {platform}-Link zeigt auf kein Profil.",
        "The {platform} link does not point to a profile.",
    ),
    "duplicate_platform": (
        "{platform} ist doppelt angegeben.",
        "{platform} is listed twice.",
    ),
    "too_many_links": (
        "Höchstens {max} Links sind erlaubt.",
        "At most {max} links are allowed.",
    ),
    "invalid_item": (
        "Jeder Link muss eine Textzeile oder ein Objekt sein.",
        "Every link must be a text line or an object.",
    ),
    "unparsable_line": (
        (
            "Zeile „{value}“ bitte als „Plattform Link“ schreiben, "
            "z. B. „Instagram https://instagram.com/name“."
        ),
        (
            "Write line “{value}” as “platform link”, "
            "e.g. “Instagram https://instagram.com/name”."
        ),
    ),
}


def link_error(code, **params):
    de, en = MESSAGES[code]
    error = ValidationError(en.format(**params), code=code, params=params)
    error.message_de = de.format(**params)
    error.message_en = en.format(**params)
    return error


def messages_of(error):
    """German and English message of a ValidationError raised here."""
    return (
        getattr(error, "message_de", None) or error.messages[0],
        getattr(error, "message_en", None) or error.messages[0],
    )


def resolve_platform(value):
    """Platform for a key, label or alias, case-insensitive."""
    wanted = re.sub(r"[\s_.-]", "", str(value).lower())
    for platform in PLATFORMS.values():
        names = {platform.key, platform.label.lower(), *platform.aliases}
        if wanted in {re.sub(r"[\s_.-]", "", name) for name in names}:
            return platform
    raise link_error(
        "unknown_platform",
        value=value,
        allowed=", ".join(p.label for p in PLATFORMS.values()),
    )


def _bare_host(host):
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            return host[len(prefix) :]
    return host


def _public_host(host):
    if not host or "." not in host or host.endswith((".local", ".internal", ".lan")):
        return False
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return host != "localhost"
    return False  # IP literals are never allowed


def normalize(platform_key, value):
    """Return the canonical https URL or raise a coded ValidationError."""
    platform = resolve_platform(platform_key)
    value = str(value or "").strip()
    if not value:
        raise link_error("empty")
    if len(value) > MAX_URL_LENGTH:
        raise link_error("too_long", max=MAX_URL_LENGTH)
    looks_like_url = (
        "/" in value or ":" in value or ("." in value and not value.startswith("@"))
    )
    if not looks_like_url or (platform.subdomain_profiles and "/" not in value):
        handle = value.removeprefix("@")
        if platform.subdomain_profiles and "." in handle:
            handle = handle.split(".")[0]
        if not platform.handle_url:
            raise link_error("handle_not_supported", platform=platform.label)
        if not HANDLE.match(handle):
            raise link_error("invalid_handle", value=value)
        return platform.handle_url.format(handle)
    return _normalize_url(platform, value)


def _normalize_url(platform, value):  # noqa: C901
    scheme = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(?!\d)", value)
    if scheme and scheme.group(1).lower() not in {"http", "https"}:
        raise link_error("insecure")
    if "://" not in value:
        value = "https://" + value
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise link_error("invalid_url", value=value) from None
    if parts.scheme not in {"http", "https"}:
        raise link_error("insecure")
    if parts.username or parts.password:
        raise link_error("credentials")
    host = (parts.hostname or "").lower().rstrip(".")
    if not _public_host(host) or port not in {None, 443, 80}:
        raise link_error("private_host")
    bare = _bare_host(host)
    if platform.hosts:
        allowed = any(
            bare == allowed or bare.endswith("." + allowed)
            for allowed in platform.hosts
        )
        if not allowed:
            raise link_error(
                "wrong_host",
                platform=platform.label,
                hosts=", ".join(platform.hosts),
            )
        has_profile = parts.path.strip("/") or (
            platform.subdomain_profiles and bare not in platform.hosts
        )
        if not has_profile:
            raise link_error("missing_profile", platform=platform.label)
    url = urlunsplit(("https", host, parts.path or "/", parts.query, parts.fragment))
    if platform.hosts and url.endswith("/") and parts.path not in {"", "/"}:
        url = url.rstrip("/")
    if len(url) > MAX_URL_LENGTH:
        raise link_error("too_long", max=MAX_URL_LENGTH)
    return url


def parse_line(line):
    """'Instagram https://…', 'github: name' or a bare URL -> (key, url)."""
    text = str(line or "").strip()
    parts = text.rsplit(None, 1)
    if len(parts) == 1:
        if "." in text or "/" in text:
            key = guess_platform(text)
            return key, normalize(key, text)
        raise link_error("unparsable_line", value=text)
    name = parts[0].strip().rstrip(":=-").strip()
    return resolve_platform(name).key, normalize(name, parts[1])


def guess_platform(url):
    host = _bare_host(
        urlsplit(url if "://" in url else "https://" + url).hostname or "",
    )
    for platform in PLATFORMS.values():
        if any(host == h or host.endswith("." + h) for h in platform.hosts):
            return platform.key
    return "website"


def clean_links(items):
    """Validate a list of {"platform", "value"} or {"text"} dicts.

    Returns [(platform_key, url)] in input order. Raises a ValidationError
    whose error_dict maps "links[i]" to the coded error.
    """
    if not isinstance(items, list):
        raise link_error("invalid_item")
    if len(items) > MAX_LINKS:
        raise link_error("too_many_links", max=MAX_LINKS)
    result, errors, seen = [], {}, set()
    for index, item in enumerate(items):
        field = f"links[{index}]"
        try:
            if isinstance(item, str):
                key, url = parse_line(item)
            elif not isinstance(item, dict):
                raise link_error("invalid_item")
            elif item.get("text"):
                key, url = parse_line(item["text"])
            else:
                key = resolve_platform(item.get("platform", "")).key
                url = normalize(key, item.get("value") or item.get("url"))
            if key in seen:
                raise link_error("duplicate_platform", platform=PLATFORMS[key].label)
        except ValidationError as error:
            errors[field] = error
            continue
        seen.add(key)
        result.append((key, url))
    if errors:
        raise ValidationError(errors)
    return result


def platform_catalog():
    """For the bot: what can be entered and how it is normalized."""
    return [
        {
            "key": platform.key,
            "label": platform.label,
            "aliases": list(platform.aliases),
            "hosts": list(platform.hosts) or ["any public domain"],
            "accepts_handle": bool(platform.handle_url),
            "example": (
                platform.handle_url.format("name")
                if platform.handle_url
                else "https://example.com/name"
            ),
        }
        for platform in PLATFORMS.values()
    ]
