"""CMS toolbar menu "Team-Seite" on the page that runs the team apphook.

Editors find hero, SEO, sections, people and open reviews right from the
page instead of searching the admin. Every entry checks the matching admin
permission.
"""

from cms.toolbar_base import CMSToolbar
from cms.toolbar_pool import toolbar_pool
from django.urls import reverse

from space_game.team.models import TeamPage

MENU_ID = "team-page"


@toolbar_pool.register
class TeamPageToolbar(CMSToolbar):
    def populate(self):
        page = self.request.current_page
        # current_page is a lazy object: test its value, not identity with None.
        if not page or getattr(page, "application_urls", None) != "TeamApphook":
            return
        user = self.request.user
        entries = []
        if user.has_perm("team.change_teampage"):
            team = TeamPage.current()
            entries.append(
                (
                    "Titel, Bild und SEO …",
                    reverse("admin:team_teampage_change", args=[team.pk]),
                    True,
                ),
            )
        if user.has_perm("team.view_section"):
            entries.append(
                (
                    "Sektionen und Rollen …",
                    reverse("admin:team_section_changelist"),
                    False,
                ),
            )
        if user.has_perm("team.view_person"):
            people = reverse("admin:team_person_changelist")
            entries.append(("Personen …", people, False))
            entries.append(("Offene Freigaben …", f"{people}?review=open", False))
        if user.has_perm("team.view_responsibility"):
            entries.append(
                (
                    "Zuständigkeiten …",
                    reverse("admin:team_responsibility_changelist"),
                    False,
                ),
            )
        if not entries:
            return
        menu = self.toolbar.get_or_create_menu(MENU_ID, "Team-Seite")
        for name, url, modal in entries:
            if modal:
                # The page reloads after saving, so the new hero shows at once.
                menu.add_modal_item(name, url=url, on_close=self.toolbar.REFRESH_PAGE)
            else:
                menu.add_sideframe_item(name, url=url)
