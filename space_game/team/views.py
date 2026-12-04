from collections import defaultdict

from django.utils.translation import get_language
from django.views.generic import TemplateView

from space_game.team.models import Membership
from space_game.team.models import Person
from space_game.team.models import TeamPage


def card(person, language):
    return {
        "person": person,
        "name": person.display_name,
        "bio": person.text("bio", language),
        "tags": person.localized_responsibilities(language),
        "image": person.image if person.shows_image else None,
        "links": [(link.label, link.url) for link in person.links.all()],
    }


def team_sections(page, language):
    """Visible sections with role groups of active people, in display order."""
    sections = list(page.sections.filter(visible=True).prefetch_related("roles"))
    memberships = (
        Membership.objects.filter(section__in=sections, person__status=Person.ACTIVE)
        .select_related("person__image", "role")
        .prefetch_related("person__links", "person__responsibilities")
    )
    by_section = defaultdict(list)
    for membership in memberships:
        by_section[membership.section_id].append(membership)
    orphans = list(
        Person.objects.filter(status=Person.ACTIVE, memberships__isnull=True)
        .select_related("image")
        .prefetch_related("links", "responsibilities"),
    )

    result = []
    for section in sections:
        roles = list(section.roles.all())
        groups = {role.pk: (role, []) for role in roles}
        groups[None] = (None, [])
        for membership in sorted(
            by_section[section.pk],
            key=lambda m: (m.order, m.person.display_name.lower()),
        ):
            groups.get(membership.role_id, groups[None])[1].append(membership.person)
        if section.pk == page.default_section_id:
            groups[None][1].extend(orphans)
        filled = [(role, people) for role, people in groups.values() if people]
        if not filled:
            continue
        result.append(
            {
                "section": section,
                "key": section.key,
                "title": section.text("title", language),
                "intro": section.text("intro", language),
                "layout": section.layout,
                "color": section.color,
                # One group (e.g. only "Member") needs no heading.
                "show_role_headings": len(filled) > 1,
                "groups": [
                    {
                        "role": role,
                        "label": role.text("label", language) if role else "",
                        "cards": [card(person, language) for person in people],
                    }
                    for role, people in filled
                ],
            },
        )
    return result


class TeamView(TemplateView):
    template_name = "team/page.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        language = (get_language() or "en")[:2]
        page = TeamPage.current()
        context.update(
            team_page=page,
            team_language=language,
            hero_eyebrow=page.text("hero_eyebrow", language),
            hero_title=page.text("hero_title", language),
            hero_text=page.text("hero_text", language),
            hero_image_alt=page.text("hero_image_alt", language),
            seo_title=page.text("seo_title", language),
            meta_description=page.text("meta_description", language),
            empty_text=page.text("empty_text", language),
            team_sections=team_sections(page, language),
        )
        return context
