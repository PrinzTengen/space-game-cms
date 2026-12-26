"""Title, description and preview image for the <head> of every page."""

import logging
from urllib.parse import urljoin

from django import template
from django.templatetags.static import static
from django.utils.html import strip_tags
from django.utils.text import Truncator
from djangocms_stories.models import PostContent
from easy_thumbnails.exceptions import EasyThumbnailsError
from easy_thumbnails.files import get_thumbnailer
from filer.models import Image

from space_game.theme.design import catalog
from space_game.theme.design import language
from space_game.theme.seo import site_origin

logger = logging.getLogger(__name__)
register = template.Library()

SITE_NAME = "Space Game"
# The size every network crops to; also the size of the default image.
SHARE_SIZE = (1200, 630)
SHARE_IMAGE = "images/theme/share-default.jpg"
LOCALES = {"de": "de_DE", "en": "en_US"}


def _with_site_name(title):
    title = (title or "").strip()
    if not title:
        return SITE_NAME
    return title if SITE_NAME in title else f"{title} | {SITE_NAME}"


def _plain(value):
    text = " ".join(strip_tags(value or "").split())
    return Truncator(text).chars(200, truncate="…")


def _page_key(page):
    """Key of the page in design_content.json -> strings -> seo."""
    if page.is_home:
        return "home"
    if page.application_urls == "TeamApphook":
        return "team"
    return page.reverse_id or ""


def _hero_image(page, lang):
    """The background image an editor picked in the page's hero, if any."""
    content = page.get_content_obj(lang)
    placeholder = (
        content.get_placeholders().filter(slot="hero").first() if content else None
    )
    if placeholder is None:
        return None
    plugin = (
        placeholder.get_plugins(lang).filter(plugin_type="SpaceGameHeroPlugin").first()
    )
    instance = plugin.get_plugin_instance()[0] if plugin else None
    reference = (instance.config.get("image") if instance else None) or {}
    return Image.objects.filter(pk=reference.get("pk")).first()


def _share_image(image):
    if image is not None:
        try:
            thumbnail = get_thumbnailer(image).get_thumbnail(
                {"size": SHARE_SIZE, "crop": "smart"},
            )
        except EasyThumbnailsError, OSError:
            logger.warning("No preview image for file %s", image.pk)
        else:
            return thumbnail.url, thumbnail.width, thumbnail.height
    return static(SHARE_IMAGE), *SHARE_SIZE


def _tag_title(context, strings):
    slug = context.get("tagged_entries")
    if not slug:
        return strings["title"]
    if slug == "presse":
        return strings["pressTitle"]
    from space_game.theme.templatetags.design_tags import story_tag  # noqa: PLC0415

    tag = story_tag(slug)
    return tag.name if tag else slug


@register.simple_tag(takes_context=True)
def seo_meta(context):
    """Everything the <head> says about this page.

    Texts from the CMS win. Pages without a meta description use the ones in
    design_content.json, so a shared link never shows "None" or nothing.
    """
    request = context.get("request")
    lang = language()
    strings = catalog()["strings"][lang]
    result = {
        "title": SITE_NAME,
        "description": strings["seo"]["default"],
        "type": "website",
        "locale": LOCALES[lang],
    }
    if request is None:  # The 500 page: no request and possibly no database.
        return result

    image = None
    post = context.get("post_content")
    page = getattr(request, "current_page", None)
    if isinstance(post, PostContent):
        image = post.post.main_image
        result.update(
            title=_with_site_name(post.get_title()),
            description=_plain(post.get_description()) or result["description"],
            type="article",
            published=post.date_published,
            modified=post.post.date_modified,
        )
    elif page:
        result["description"] = (
            _plain(context.get("meta_description"))
            or _plain(page.get_meta_description(language=lang))
            or strings["seo"].get(_page_key(page))
            or result["description"]
        )
        if page.application_urls == "StoriesApp":
            result["title"] = _with_site_name(_tag_title(context, strings["blog"]))
            if context.get("tagged_entries") == "presse":
                result["description"] = strings["blog"]["pressLead"]
        else:
            result["title"] = _with_site_name(
                context.get("seo_title") or page.get_page_title(language=lang),
            )
        team_page = context.get("team_page")
        image = getattr(team_page, "hero_image", None) or _hero_image(page, lang)

    origin = site_origin()
    url, width, height = _share_image(image)
    result.update(
        url=f"{origin}{request.path}",
        image=urljoin(origin, url),
        image_width=width,
        image_height=height,
    )
    return result
