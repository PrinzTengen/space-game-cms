"""Point the press page at /stories/tag/presse/ and create the "Presse" tag.

The press page used to redirect to the logbook with ?type=presse, which shows
every story under the Logbook heading. The tag list now has its own heading
and only lists press stories. All page versions are updated, so a revert in
the version history does not bring the old target back.
"""

from django.db import migrations

OLD = "/stories/?type=presse"
NEW = "/stories/tag/presse/"


def _set_redirect(apps, old, new):
    page_content = apps.get_model("cms", "PageContent")
    page_content.objects.filter(redirect=old).update(redirect=new)


def forwards(apps, schema_editor):
    _set_redirect(apps, OLD, NEW)
    tag = apps.get_model("taggit", "Tag")
    if not tag.objects.filter(slug="presse").exists():
        tag.objects.create(slug="presse", name="Presse")


def backwards(apps, schema_editor):
    # The tag may already carry stories, so it stays.
    _set_redirect(apps, NEW, OLD)


class Migration(migrations.Migration):
    dependencies = [
        ("cms", "__latest__"),
        ("taggit", "0007_alter_taggeditem_options"),
        ("theme", "0014_countdown"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
