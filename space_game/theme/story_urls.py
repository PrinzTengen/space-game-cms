"""Find the address of a story page in the visitor's language.

The logbook page has its own slug per language (/logbuch/ and /stories/), and
the language comes from a cookie or the browser, not from the URL. A shared link
therefore only resolves for visitors who use the same language as the sender.
"""

from typing import NamedTuple

from django.conf import settings
from django.urls import NoReverseMatch
from django.urls import Resolver404
from django.urls import resolve
from django.urls import reverse
from django.utils import translation
from djangocms_stories.models import PostCategory

from space_game.theme.design import published_posts


class StoryDestination(NamedTuple):
    path: str
    language: str


def _story_match(path, language):
    with translation.override(language):
        try:
            match = resolve(path)
        except Resolver404:
            return None
    return match if match.app_name == "djangocms_stories" else None


def _post_destination(match, active, languages):
    post_id = None
    for source in languages:
        post_id = (
            published_posts(source)
            .filter(
                post__app_config__namespace=match.namespace,
                slug=match.kwargs["slug"],
            )
            .values_list("post_id", flat=True)
            .first()
        )
        if post_id is not None:
            break
    if post_id is None:
        return None
    # Without a translation the story is shown in the language it was written in.
    for target in [active, *(code for code in languages if code != active)]:
        content = published_posts(target).filter(post_id=post_id).first()
        path = content.get_absolute_url(language=target) if content else ""
        if path:
            return StoryDestination(path, target)
    return None


def _category_slug(match, active, source):
    category = (
        PostCategory.objects.filter(app_config__namespace=match.namespace)
        .translated(source, slug=match.kwargs["category"])
        .first()
    )
    if category is None or not category.has_translation(active):
        return None
    return category.safe_translation_getter("slug", language_code=active)


def story_destination(path, active):
    """Where ``path`` lives for a visitor who reads ``active``, or None."""
    codes = [code for code, _name in settings.LANGUAGES]
    for source in [active, *(code for code in codes if code != active)]:
        match = _story_match(path, source)
        if match is not None:
            break
    else:
        return None

    if match.url_name == "post-detail":
        languages = [source, *(code for code in codes if code != source)]
        return _post_destination(match, active, languages)

    kwargs = dict(match.kwargs)
    if match.url_name == "posts-category":
        kwargs["category"] = _category_slug(match, active, source)
        if not kwargs["category"]:
            return None
    try:
        with translation.override(active):
            target = reverse(f"{match.namespace}:{match.url_name}", kwargs=kwargs)
    except NoReverseMatch:
        return None
    return StoryDestination(target, active)
