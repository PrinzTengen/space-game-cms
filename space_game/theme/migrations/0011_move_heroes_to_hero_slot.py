"""Move heroes out of content slots into the page's hero slot.

Every template now renders the slot "hero" full width above the content
container. Heroes that were added to "content" (e.g. through the MCP) would be
squeezed into the container, so they move to the top of the hero slot.
"""

from django.db import migrations

HERO = "SpaceGameHeroPlugin"
HERO_SLOTS = {"hero", "contributor_hero"}


def move_heroes(apps, schema_editor):
    # The live models: Placeholder.move_plugin keeps children and positions intact.
    from cms.models import CMSPlugin  # noqa: PLC0415
    from cms.models import PageContent  # noqa: PLC0415
    from cms.models import Placeholder  # noqa: PLC0415
    from django.contrib.contenttypes.models import ContentType  # noqa: PLC0415

    page_content = ContentType.objects.get_for_model(PageContent)
    heroes = (
        CMSPlugin.objects.filter(
            plugin_type=HERO,
            parent__isnull=True,
            placeholder__content_type=page_content,
        )
        .exclude(placeholder__slot__in=HERO_SLOTS)
        .select_related("placeholder")
        .order_by("placeholder_id", "language", "position")
    )
    for plugin in heroes:
        source = plugin.placeholder
        target, _ = Placeholder.objects.get_or_create(
            slot="hero",
            content_type_id=source.content_type_id,
            object_id=source.object_id,
        )
        if target.get_plugins(plugin.language).filter(plugin_type=HERO).exists():
            continue  # one hero per page; leave the second one where it is
        source.move_plugin(plugin, 1, target_placeholder=target)


class Migration(migrations.Migration):
    dependencies = [
        ("theme", "0010_spacegamefooter"),
        ("cms", "__latest__"),
    ]

    operations = [migrations.RunPython(move_heroes, migrations.RunPython.noop)]
