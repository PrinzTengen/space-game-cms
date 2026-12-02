"""Move heroes out of content slots into the page's hero slot.

Every template now renders its hero slot full width above the content
container. Heroes that were added to another slot (e.g. through the MCP) would
be squeezed into the container, so they move to the top of the hero slot.
Going back moves them to the top of "content", where the old templates show them.
"""

from django.db import migrations

HERO = "SpaceGameHeroPlugin"
# The slot each template renders full width (space_game.theme.layout.hero_slot).
CONTRIBUTORS_TEMPLATE = "cms/contributors.html"
# Templates whose hero slot is new; the old versions only rendered "content".
NEW_HERO_SLOT = {"cms/default.html", "cms/fullwidth.html", "cms/download.html",
                 "cms/faq.html", "cms/logbook.html"}


def _hero_slot(template):
    return "contributor_hero" if template == CONTRIBUTORS_TEMPLATE else "hero"


def _page_heroes():
    # The live models: Placeholder.move_plugin keeps children and positions intact.
    from cms.models import CMSPlugin  # noqa: PLC0415
    from cms.models import PageContent  # noqa: PLC0415
    from django.contrib.contenttypes.models import ContentType  # noqa: PLC0415

    content_type = ContentType.objects.get_for_model(PageContent)
    plugins = (
        CMSPlugin.objects.filter(
            plugin_type=HERO,
            parent__isnull=True,
            placeholder__content_type=content_type,
        )
        .select_related("placeholder")
        .order_by("placeholder_id", "language", "position")
    )
    contents = PageContent.admin_manager.in_bulk(
        {plugin.placeholder.object_id for plugin in plugins},
    )
    for plugin in plugins:
        content = contents.get(plugin.placeholder.object_id)
        if content is not None:
            yield plugin, content, content.get_template()


def _slot(source, name):
    from cms.models import Placeholder  # noqa: PLC0415

    return Placeholder.objects.get_or_create(
        slot=name,
        content_type_id=source.content_type_id,
        object_id=source.object_id,
    )[0]


def move_heroes(apps, schema_editor):
    for plugin, content, template in list(_page_heroes()):
        source = plugin.placeholder
        wanted = _hero_slot(template)
        if source.slot == wanted:
            continue
        target = _slot(source, wanted)
        if target.get_plugins(plugin.language).filter(plugin_type=HERO).exists():
            # One hero per page: keep the extra one visible and say where it is.
            print(  # noqa: T201
                f"\n  Second hero left in '{source.slot}' of page content "
                f"{content.pk} ({plugin.language}); delete it in the CMS.",
            )
            continue
        source.move_plugin(plugin, 1, target_placeholder=target)


def restore_heroes(apps, schema_editor):
    for plugin, _content, template in list(_page_heroes()):
        source = plugin.placeholder
        if template in NEW_HERO_SLOT and source.slot == "hero":
            source.move_plugin(plugin, 1, target_placeholder=_slot(source, "content"))


class Migration(migrations.Migration):
    dependencies = [
        ("theme", "0010_spacegamefooter"),
        ("cms", "__latest__"),
    ]

    operations = [migrations.RunPython(move_heroes, restore_heroes)]
