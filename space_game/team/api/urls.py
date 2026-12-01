"""Mounted at /api/v1/team/. A trailing slash is optional everywhere."""

from django.urls import re_path

from space_game.team.api import views

REF = r"(?P<ref>[A-Za-z0-9_-]{1,160})"
KEY = r"(?P<key>[A-Za-z0-9_-]{1,50})"


def route(pattern, view, name, **initkwargs):
    return re_path(rf"^{pattern}/?$", view.as_view(**initkwargs), name=name)


app_name = "team-api"
urlpatterns = [
    route("me", views.MeView, "me"),
    route("me/image", views.MeImageView, "me-image"),
    route("people", views.PeopleView, "people"),
    route(f"people/{REF}", views.PersonView, "person"),
    *[
        route(f"people/{REF}/{action}", views.ReviewView, action, action=action)
        for action in ("approve", "reject", "hide", "restore")
    ],
    route(f"people/{REF}/claim", views.ClaimView, "claim"),
    route(f"people/{REF}/memberships", views.MembershipsView, "memberships"),
    route(
        rf"people/{REF}/memberships/(?P<section>[A-Za-z0-9_-]{{1,50}})",
        views.MembershipView,
        "membership",
    ),
    route(f"people/{REF}/image", views.PersonImageView, "person-image"),
    route("sections", views.SectionsView, "sections"),
    route("sections/reorder", views.SectionReorderView, "sections-reorder"),
    route(f"sections/{KEY}", views.SectionView, "section"),
    route(f"sections/{KEY}/roles", views.RolesView, "roles"),
    route(
        rf"sections/{KEY}/roles/(?P<role>[A-Za-z0-9_-]{{1,50}})",
        views.RoleView,
        "role",
    ),
    route("page", views.PageView, "page"),
    route("page/hero-image", views.HeroImageView, "hero-image"),
    route("page/preview", views.PreviewView, "preview"),
    route("responsibilities", views.ResponsibilitiesView, "responsibilities"),
    route(
        f"responsibilities/{KEY}",
        views.ResponsibilityView,
        "responsibility",
    ),
    route("platforms", views.PlatformsView, "platforms"),
    route("limits", views.LimitsView, "limits"),
    route("links/check", views.LinkCheckView, "links-check"),
    route("events", views.EventsView, "events"),
]
