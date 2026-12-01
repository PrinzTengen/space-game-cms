"""Turn the Contributor page into the team apphook page.

Idempotent. Copies the current hero texts and contributor cards (plugins) into
the team models, creates the default "Contributors" section and attaches the
TeamApphook to the page. The old plugins stay untouched.
"""

from cms.models import PageContent
from cms.models import PageUrl
from cms.utils.apphook_reload import mark_urlconf_as_changed
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from space_game.team import links
from space_game.team.models import MAX_RESPONSIBILITIES
from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import PersonLink
from space_game.team.models import Responsibility
from space_game.team.models import Section
from space_game.team.models import SectionRole
from space_game.team.models import TeamPage
from space_game.theme.cms_components import CONTRIBUTOR_ROLES
from space_game.theme.management.commands.install_contributors import HERO_COPY
from space_game.theme.management.commands.install_contributors import PAGE_TITLE
from space_game.theme.management.commands.install_contributors import SLUG

LINK_FIELDS = {
    "instagram_url": "instagram",
    "linkedin_url": "linkedin",
    "github_url": "github",
    "website_url": "website",
}


def plugins_of(page, plugin_type):
    """(language, plugin, published) from published contents, then drafts.

    Published plugins come first, so the public version wins for duplicates.
    """
    found = []
    for state in ("published", "draft"):
        for content in PageContent.admin_manager.filter(
            page=page,
            versions__state=state,
        ):
            for placeholder in content.placeholders.all():
                for plugin in placeholder.get_plugins().filter(plugin_type=plugin_type):
                    instance, _ = plugin.get_plugin_instance()
                    if instance is not None:
                        found.append((content.language, instance, state == "published"))
    return found


class Command(BaseCommand):
    help = "Attach the team apphook to the Contributor page and import its cards."

    def add_arguments(self, parser):
        parser.add_argument("--slug", default=SLUG)

    @transaction.atomic
    def handle(self, *args, **options):
        url = PageUrl.objects.filter(slug=options["slug"]).select_related("page")
        page = next((item.page for item in url), None)
        if page is None:
            msg = (
                f"No page with slug '{options['slug']}'. "
                "Run install_contributors first or pass --slug."
            )
            raise CommandError(msg)

        team = TeamPage.current()
        self.copy_hero(team, page)
        section = self.default_section(team, page)
        imported = self.import_cards(page, section)

        if page.application_urls != "TeamApphook":
            page.application_urls = "TeamApphook"
            page.application_namespace = "team"
            page.save()
            mark_urlconf_as_changed()
        self.stdout.write(
            self.style.SUCCESS(
                f"Team page ready on /{options['slug']}/ "
                f"({imported} card(s) imported).",
            ),
        )

    def copy_hero(self, team, page):
        heroes = {
            lang: hero
            for lang, hero, _ in reversed(plugins_of(page, "SpaceGameHeroPlugin"))
        }
        for language, (title, description, empty) in HERO_COPY.items():
            hero = heroes.get(language)
            config = hero.config if hero else {}
            for field, value in [
                ("hero_title", config.get("title") or title),
                ("hero_text", config.get("description") or description),
                ("hero_eyebrow", config.get("eyebrow", "")),
                ("empty_text", empty),
            ]:
                name = f"{field}_{language}"
                if not getattr(team, name):
                    setattr(team, name, value)
        team.save()

    def default_section(self, team, page):
        if team.default_section:
            return team.default_section
        groups = {
            lang: group
            for lang, group, _ in reversed(
                plugins_of(page, "SpaceGameContributorsPlugin"),
            )
        }
        title = {
            language: (
                groups[language].config.get("title") if language in groups else ""
            )
            or PAGE_TITLE[language]
            for language in ("de", "en")
        }
        section, _ = Section.objects.get_or_create(
            team_page=team,
            key="contributors",
            defaults={
                "title_de": title["de"],
                "title_en": title["en"],
                "order": 100,
            },
        )
        SectionRole.objects.get_or_create(
            section=section,
            key="member",
            defaults={"label_de": "Mitglied", "label_en": "Member"},
        )
        team.default_section = section
        team.save(update_fields=["default_section"])
        return section

    def import_cards(self, page, section):
        role = section.first_role()
        seen, imported = set(), 0
        for _language, card, published in plugins_of(
            page,
            "SpaceGameContributorPlugin",
        ):
            config = card.config
            name = (config.get("name") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            if Person.objects.filter(
                display_name=name,
                discord_id__isnull=True,
            ).exists():
                continue
            image = getattr(card, "image", None)
            person = Person.objects.create(
                display_name=name,
                bio_de=config.get("bio_de", ""),
                bio_en=config.get("bio_en", ""),
                image=image if getattr(image, "pk", None) else None,
                image_source="upload" if getattr(image, "pk", None) else "none",
                # Cards that were only in a draft were never public: review them.
                status=Person.ACTIVE if published else Person.PENDING,
                reviewed_by="install_team" if published else "",
                reviewed_at=timezone.now() if published else None,
            )
            for order, (field, platform) in enumerate(LINK_FIELDS.items()):
                value = config.get(field)
                if not value:
                    continue
                try:
                    url = links.normalize(platform, value)
                except ValidationError as error:
                    self.stderr.write(
                        f"{name}: skipped {platform} link ({error.messages[0]})",
                    )
                    continue
                PersonLink.objects.create(
                    person=person,
                    platform=platform,
                    url=url,
                    order=order,
                )
            person.responsibilities.set(
                self.responsibilities_of(card)[:MAX_RESPONSIBILITIES],
            )
            Membership.objects.create(person=person, section=section, role=role)
            imported += 1
        return imported

    @staticmethod
    def responsibilities_of(card):
        """Role children of a card as Responsibility rows (created if new)."""
        result = []
        for child in card.get_children():
            instance, _ = child.get_plugin_instance()
            if (
                instance is None
                or instance.plugin_type != "SpaceGameContributorRolePlugin"
            ):
                continue
            config = instance.config
            preset = config.get("preset") or ""
            labels = CONTRIBUTOR_ROLES.get(preset, {})
            label_de = config.get("label_de") or labels.get("de", "")
            label_en = config.get("label_en") or labels.get("en", "")
            key = (
                preset
                if preset in CONTRIBUTOR_ROLES
                and not (config.get("label_de") or config.get("label_en"))
                else slugify(label_en or label_de)[:40]
            )
            if not key:
                continue
            item, _ = Responsibility.objects.get_or_create(
                key=key,
                defaults={"label_de": label_de or label_en, "label_en": label_en},
            )
            if item not in result:
                result.append(item)
        return result
