"""Published, editable Stories in the supplied marketing layouts."""

from html import unescape
from math import ceil

from cms.toolbar.utils import get_toolbar_from_request
from django import template
from django.db.models import Q
from django.utils.html import strip_tags
from taggit.models import Tag

from space_game.theme.design import published_posts
from space_game.theme.palette import safe_color

register = template.Library()


@register.filter
def entry(mapping, key):
    """``strings|entry:slug`` looks up catalog copy by a variable key."""
    return mapping.get(key, {}) if isinstance(mapping, dict) else {}


@register.filter
def has_optional_groups(groups):
    """True once the cookie banner asks for consent to something optional."""
    return any(not group.is_required for group in groups)


@register.filter
def cms_navigation_pages(nodes):
    """Keep CMS pages when apphooks extend the menu with their own entries."""
    return [node for node in nodes if node.attr.get("is_page")]


@register.simple_tag(takes_context=True)
def render_contributor_child(context, plugin, *, shared=False):
    toolbar = get_toolbar_from_request(context["request"])
    return toolbar.get_content_renderer().render_plugin(
        instance=plugin,
        context=context,
        editable=toolbar.edit_mode_active and not shared,
    )


@register.simple_tag
def design_posts(limit=None, kind="all", tag=None):
    posts = published_posts()
    if kind in {"news", "devlog"}:
        posts = posts.filter(post__tags__slug=kind)
    if tag:
        # Editors file press articles under the tag or the category "Presse".
        posts = posts.filter(
            Q(post__tags__slug=tag) | Q(post__categories__translations__slug=tag),
        ).distinct()
    return posts[:limit] if limit else posts


@register.simple_tag
def story_tag(slug):
    """The tag behind /stories/tag/<slug>/, or None for an unknown slug."""
    return Tag.objects.filter(slug=slug).first()


@register.filter
def post_kind(content):
    return "devlog" if "devlog" in {t.slug for t in content.post.tags.all()} else "news"


@register.filter
def post_filter_slugs(content):
    """Space-separated filter keys of a card: its kind plus all tag slugs."""
    slugs = [post_kind(content)]
    slugs += [t.slug for t in content.post.tags.all() if t.slug not in slugs]
    return " ".join(slugs)


@register.simple_tag
def post_filter_tags(posts):
    """Every story tag, apart from the built-in news/devlog filters.

    A tag gets its button even while no published post carries it, so links
    such as ``?type=presse`` from older links always land on their filter.
    Stories are the only tagged model, so the taggit table holds just their tags.
    """
    tags = {tag.slug: tag.name for tag in Tag.objects.all()}
    for content in posts:
        for tag in content.post.tags.all():
            tags.setdefault(tag.slug, tag.name)
    for builtin in ("news", "devlog"):
        tags.pop(builtin, None)
    return sorted(tags.items(), key=lambda item: item[1].casefold())


@register.filter
def post_search_text(content):
    text = " ".join(
        [
            content.title,
            content.subtitle,
            content.abstract,
            content.post_text,
            " ".join(tag.name for tag in content.post.tags.all()),
        ],
    )
    return " ".join(unescape(strip_tags(text.replace(">", "> "))).split())


@register.filter
def reading_minutes(content):
    return max(1, ceil(len(strip_tags(content.post_text).split()) / 200))


@register.simple_tag
def next_post(content):
    posts = list(published_posts(content.language))
    for index, item in enumerate(posts):
        if item.pk == content.pk and len(posts) > 1:
            return posts[(index + 1) % len(posts)]
    return None


@register.filter(name="safe_color")
def safe_color_filter(value):
    """A palette colour for inline CSS; anything else falls back to the default."""
    return safe_color(value)


ROADMAP_PARTS = {
    "SpaceGameRoadmapCrewPlugin": "crew",
    "SpaceGameRoadmapTilePlugin": "tiles",
    "SpaceGameRoadmapStepPlugin": "steps",
    "SpaceGameRoadmapInfoPlugin": "info",
}


@register.simple_tag
def roadmap_children(instance):
    """Children of a roadmap grouped by type, each group in structure order."""
    parts = {name: [] for name in ROADMAP_PARTS.values()}
    for plugin in instance.child_plugin_instances or []:
        part = ROADMAP_PARTS.get(plugin.plugin_type)
        if part:
            parts[part].append(plugin)
    return parts
