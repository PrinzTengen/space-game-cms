"""Install the site copy of 01.12.2026 (see space_game/theme/content_2026_12.py).

For every page and language the command takes the current draft (or a copy of
the published version), replaces the placeholders listed in the content
module, sets title, menu title and browser title and publishes the result. The
previous versions stay in the version history, so every page can be reverted
in the CMS. Missing pages and languages (the roadmap page, German "Über uns",
English "Press") are created.

    python manage.py install_content_2026_12 --username ADMIN --images DIR
    python manage.py install_content_2026_12 --username ADMIN --page about

DIR holds the image files named in the content module (the ``bilder`` folder
of the content package). Images already imported are reused, so DIR is only
needed while one is missing. ``--page`` installs just that page (repeatable)
and leaves the others and the menu order alone.
"""

from pathlib import Path

from cms import api
from cms.models import Page
from cms.models import PageContent
from cms.models import PageUrl
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File as DjangoFile
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction
from djangocms_versioning.constants import DRAFT
from djangocms_versioning.constants import PUBLISHED
from djangocms_versioning.models import Version
from filer.models import Folder
from filer.models import Image

from space_game.theme import content_2026_12 as content
from space_game.theme.content_2026_12 import Img
from space_game.theme.content_2026_12 import L

LANGUAGES = ("de", "en")


def resolve(value, language, images):
    """Pick the language of every ``L`` and turn every ``Img`` into a filer ref."""
    if isinstance(value, L):
        return getattr(value, language)
    if isinstance(value, Img):
        return {"pk": images[value.name].pk, "model": "filer.image"}
    if isinstance(value, dict):
        return {key: resolve(item, language, images) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [resolve(item, language, images) for item in value]
    return value


def image_names(value):
    if isinstance(value, Img):
        yield value.name
    elif isinstance(value, dict):
        for item in value.values():
            yield from image_names(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from image_names(item)


class Command(BaseCommand):
    help = "Install the site copy of 01.12.2026 and publish it."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument(
            "--images",
            help="Folder with the image files of the content package.",
        )
        parser.add_argument(
            "--page",
            action="append",
            choices=[spec.key for spec in content.PAGES],
            help="Install only this page (repeatable). Default: all pages.",
        )

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["username"]).first()
        if user is None:
            msg = f"User {options['username']!r} not found."
            raise CommandError(msg)
        only = options["page"]
        specs = [spec for spec in content.PAGES if not only or spec.key in only]
        directory = Path(options["images"]) if options["images"] else None
        with transaction.atomic():
            images = self.import_images(directory, user, specs)
            pages = {}
            for spec in specs:
                pages[spec.key] = self.install_page(spec, user, images)
            if not only:
                self.order_menu(pages, user)
                self.rename_team_section()
        self.stdout.write(self.style.SUCCESS("Content installed and published."))

    # -- images ---------------------------------------------------------------

    def import_images(self, directory, user, specs):
        names = sorted(set(image_names([spec.placeholders for spec in specs])))
        folder, _ = Folder.objects.get_or_create(name=content.IMAGE_FOLDER, parent=None)
        images = {}
        for name in names:
            image = Image.objects.filter(folder=folder, original_filename=name).first()
            if image is None:
                if directory is None:
                    msg = f"Image {name} is not imported yet, pass --images."
                    raise CommandError(msg)
                path = directory / name
                if not path.is_file():
                    msg = f"Image {path} is missing."
                    raise CommandError(msg)
                with path.open("rb") as handle:
                    image = Image.objects.create(
                        owner=user,
                        folder=folder,
                        original_filename=name,
                        name=name,
                        file=DjangoFile(handle, name=name),
                    )
                self.stdout.write(f"  image {name} imported")
            images[name] = image
        return images

    # -- pages ----------------------------------------------------------------

    def find_page(self, spec):
        pages = Page.objects.filter(site_id=settings.SITE_ID)
        lookup = dict(spec.lookup)
        if "slug" in lookup:
            ids = PageUrl.objects.filter(slug=lookup.pop("slug")).values("page_id")
            page = pages.filter(pk__in=ids).first()
        else:
            page = pages.filter(**lookup).first()
        # A page this command created earlier carries the key as reverse id.
        return page or pages.filter(reverse_id=spec.key).first()

    def install_page(self, spec, user, images):
        page = self.find_page(spec)
        if page is None:
            page = api.create_page(
                title=spec.title.de,
                template=spec.template,
                language="de",
                slug=spec.slug,
                created_by=user,
                in_navigation=True,
                reverse_id=spec.key,
                menu_title=spec.menu_title.de,
                page_title=spec.page_title.de if spec.page_title else None,
                redirect=spec.redirect,
            )
            self.stdout.write(f"  page {spec.key} created")
        for language in LANGUAGES:
            self.install_language(page, spec, language, user, images)
        return page

    @staticmethod
    def page_fields(spec, language):
        fields = {
            "title": getattr(spec.title, language),
            "menu_title": getattr(spec.menu_title, language),
            "in_navigation": True,
        }
        if spec.page_title:
            fields["page_title"] = getattr(spec.page_title, language)
        if spec.redirect is not None:
            fields["redirect"] = spec.redirect
            fields["template"] = spec.template
        return fields

    def skip_menu_only(self, spec, language, fields, published, draft):
        """Pages without placeholders only get titles. Skip them when nothing
        changes, and never publish someone else's open draft along with a menu
        title (it may carry other changes, e.g. a new slug)."""
        if spec.placeholders or published is None:
            return False

        def current(key):
            # An empty menu title shows the page title, so it counts as equal.
            value = getattr(published, key)
            return (value or published.title) if key == "menu_title" else value

        if all(current(key) == value for key, value in fields.items()):
            return True
        if draft is not None:
            self.stdout.write(
                self.style.WARNING(
                    f"  {spec.key} [{language}] has an open draft, skipped",
                ),
            )
            return True
        return False

    def editable_draft(self, page, spec, language, fields, user):
        """The open draft, a draft copy of the published version, or new content."""
        versions = PageContent.admin_manager.filter(page=page, language=language)
        published = versions.filter(versions__state=PUBLISHED).first()
        draft = versions.filter(versions__state=DRAFT).first()
        if self.skip_menu_only(spec, language, fields, published, draft):
            return None
        if draft is not None:
            return draft
        if published is not None:
            return Version.objects.get_for_content(published).copy(user).content
        self.stdout.write(f"  {spec.key} [{language}] created")
        return api.create_page_content(
            language,
            fields["title"],
            page,
            menu_title=fields["menu_title"],
            slug=spec.slug or None,
            page_title=fields.get("page_title"),
            redirect=fields.get("redirect"),
            created_by=user,
            in_navigation=True,
            template=spec.template,
        )

    def install_language(self, page, spec, language, user, images):
        fields = self.page_fields(spec, language)
        draft = self.editable_draft(page, spec, language, fields, user)
        if draft is None:
            return
        for key, value in fields.items():
            setattr(draft, key, value)
        draft.save()
        draft.rescan_placeholders()

        for slot, nodes in spec.placeholders.items():
            placeholder = draft.placeholders.get(slot=slot)
            placeholder.clear(language)
            for item in nodes:
                self.add_node(placeholder, language, resolve(item, language, images))

        Version.objects.get_for_content(draft).publish(user)
        self.stdout.write(f"  {spec.key} [{language}] published")

    def add_node(self, placeholder, language, item, target=None):
        plugin_type, config, children = item
        plugin = api.add_plugin(
            placeholder,
            plugin_type,
            language,
            target=target,
            config={key: value for key, value in config.items() if value is not None},
        )
        for child in children:
            self.add_node(placeholder, language, child, target=plugin)

    # -- menu -----------------------------------------------------------------

    def order_menu(self, pages, user):
        """Put the top-level pages into the order of the main menu."""
        previous = None
        for key in content.MENU_ORDER:
            page = Page.objects.get(pk=pages[key].pk)
            if previous is not None:
                target = Page.objects.get(pk=previous.pk)
                page.move_page(target, position="right", user=user)
            previous = page

    def rename_team_section(self):
        section_model = apps.get_model("team", "Section")
        title = content.CONTRIBUTOR_SECTION_TITLE
        section_model.objects.filter(key="contributors").update(
            title_de=title.de,
            title_en=title.en,
        )
