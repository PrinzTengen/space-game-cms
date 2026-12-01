"""Team API for the Discord bot: /api/v1/team/…

Contract and examples: docs/team-api.md. All errors have the shape
{"error": {code, field, message_de, message_en}, "errors": [...]}.
"""

# ruff: noqa: EM101 - team_error() takes a message code, not a message

import math
import re
from contextlib import ExitStack

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.db.models import Q
from django.http import Http404
from django.http import QueryDict
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions
from rest_framework import status
from rest_framework.parsers import FormParser
from rest_framework.parsers import JSONParser
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from space_game.control import audit
from space_game.team import images
from space_game.team import links
from space_game.team import serialize
from space_game.team import services
from space_game.team.api.auth import BotKeyAuthentication
from space_game.team.api.auth import DiscordUserThrottle
from space_game.team.api.auth import KeyScope
from space_game.team.api.auth import KeyThrottle
from space_game.team.api.auth import SelfDeleteThrottle
from space_game.team.api.auth import discord_actor
from space_game.team.errors import entries
from space_game.team.errors import team_error
from space_game.team.models import BIO_MAX
from space_game.team.models import MAX_RESPONSIBILITIES
from space_game.team.models import Person
from space_game.team.models import Responsibility
from space_game.team.models import Section
from space_game.team.models import TeamEvent
from space_game.team.models import TeamPage
from space_game.team.views import team_sections

SELF, ADMIN, EVENTS = "team:self", "team:admin", "team:events"
NOT_FOUND_CODES = {
    "not_found",
    "profile_not_found",
    "section_not_found",
    "role_not_found",
}
FORBIDDEN_CODES = {"https_required"}
CONFLICT_CODES = {
    "key_taken",
    "discord_id_taken",
    "default_section",
    "invalid_status",
    "nothing_to_review",
}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_EVENTS = 500
MAX_PEOPLE = 200


def doc(summary, *, body=False, parameters=None):
    words = re.sub(r"\(.*?\)", "", summary).lower().split()
    return extend_schema(
        tags=["team"],
        operation_id="team_" + "_".join(re.sub(r"\W", "", w) for w in words),
        summary=summary,
        request=OpenApiTypes.OBJECT if body else None,
        responses={200: OpenApiTypes.OBJECT},
        parameters=parameters,
    )


def _status_for(errors):
    first = errors[0] if errors else {}
    if first.get("code") in NOT_FOUND_CODES and not first.get("field"):
        return status.HTTP_404_NOT_FOUND
    if first.get("code") in CONFLICT_CODES:
        return status.HTTP_409_CONFLICT
    if first.get("code") in FORBIDDEN_CODES:
        return status.HTTP_403_FORBIDDEN
    if first.get("code") == "too_large":
        return status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    if first.get("code") == "precondition_failed":
        return status.HTTP_412_PRECONDITION_FAILED
    return status.HTTP_400_BAD_REQUEST


def _api_errors(exc):  # noqa: PLR0911
    """(status, errors, headers) for an exception, or None for a 500."""
    if isinstance(exc, ValidationError):
        errors = entries(exc)
        return _status_for(errors), errors, {}
    if isinstance(exc, (Http404, ObjectDoesNotExist, exceptions.NotFound)):
        return 404, entries(team_error("not_found", what="Resource")), {}
    if isinstance(exc, exceptions.Throttled):
        seconds = math.ceil(exc.wait or 1)
        return (
            429,
            entries(team_error("rate_limited", seconds=seconds)),
            {"Retry-After": str(seconds)},
        )
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return (
            401,
            entries(team_error("unauthorized")),
            {"WWW-Authenticate": 'Bearer realm="team"'},
        )
    if isinstance(exc, exceptions.PermissionDenied):
        return 403, entries(team_error("forbidden", scope=str(exc.detail))), {}
    if isinstance(exc, exceptions.MethodNotAllowed):
        return 405, entries(team_error("method_not_allowed")), {}
    if isinstance(exc, exceptions.UnsupportedMediaType):
        return 415, entries(team_error("unsupported_media_type")), {}
    if isinstance(exc, exceptions.APIException):
        return (
            exc.status_code,
            entries(team_error("bad_request", detail=str(exc.detail)[:200])),
            {},
        )
    return None


def team_exception_handler(exc, context):
    result = _api_errors(exc)
    if result is None:
        return None
    code, errors, headers = result
    return Response(
        {"error": errors[0], "errors": errors},
        status=code,
        headers=headers,
    )


class SafeJSONParser(JSONParser):
    """Deeply nested JSON is a bad request, not a crash."""

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise exceptions.ParseError(detail="JSON nested too deeply") from None


class TeamApiView(APIView):
    """Base: bot key auth, scope check, rate limits, audit as the Discord user."""

    authentication_classes = [BotKeyAuthentication]
    permission_classes = [KeyScope]
    throttle_classes = [KeyThrottle, DiscordUserThrottle]
    parser_classes = [SafeJSONParser, MultiPartParser, FormParser]
    required_scope = ADMIN
    discord_user = "writes"  # "always", "writes" or "never"

    def get_exception_handler(self):
        return team_exception_handler

    def dispatch(self, request, *args, **kwargs):
        with ExitStack() as stack:
            self.audit_stack = stack
            return super().dispatch(request, *args, **kwargs)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            length = int(request.headers.get("content-length") or 0)
        except ValueError:
            raise exceptions.ParseError(detail="Invalid Content-Length") from None
        if length > settings.TEAM_API_MAX_BODY:
            raise team_error("too_large", max=settings.TEAM_API_MAX_BODY // 2**20)
        required = self.discord_user == "always" or (
            self.discord_user == "writes" and request.method not in SAFE_METHODS
        )
        self.actor = discord_actor(request, required=required)
        self.audit_stack.enter_context(
            audit.scope(
                source="bot",
                client=(
                    f"Bot key: {request.auth.name}"
                    + (
                        f" · Discord {self.actor.discord_id}"
                        if self.actor.discord_id
                        else ""
                    )
                )[:120],
                ip=audit.client_ip(request),
                actor_name=self.actor.label,
            ),
        )

    def body(self, request, *, list_key=None):
        if not int(request.headers.get("content-length") or 0):
            return {}  # e.g. POST /approve without a body
        data = request.data
        if isinstance(data, QueryDict):
            data = data.dict()  # form fields: one value each
        if list_key and isinstance(data, dict) and list_key in data:
            return data[list_key]
        return data

    @staticmethod
    def check_if_match(request, obj):
        wanted = request.headers.get("If-Match")
        if wanted and wanted != "*" and wanted != serialize.etag(obj):
            raise team_error("precondition_failed")

    @staticmethod
    def person_response(person, code=status.HTTP_200_OK):
        person = Person.objects.prefetch_related("links").get(pk=person.pk)
        return Response(
            serialize.person_data(person),
            status=code,
            headers={"ETag": serialize.etag(person)},
        )

    @staticmethod
    def page_response():
        page = TeamPage.current()
        return Response(
            serialize.page_data(page),
            headers={"ETag": serialize.etag(page)},
        )


# ---------------------------------------------------------------------------
# Self service
# ---------------------------------------------------------------------------


class MeView(TeamApiView):
    required_scope = SELF
    discord_user = "always"
    throttle_classes = [*TeamApiView.throttle_classes, SelfDeleteThrottle]

    def own(self):
        person = Person.objects.filter(discord_id=self.actor.discord_id).first()
        if person is None:
            raise team_error("profile_not_found")
        return person

    @doc("Own profile")
    def get(self, request):
        return self.person_response(self.own())

    @doc("Create or update the own profile", body=True)
    def put(self, request):
        person, created = services.save_own_profile(
            self.actor.discord_id,
            self.actor.name,
            self.body(request),
            self.actor,
        )
        return self.person_response(
            person,
            status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @doc("Delete the own profile")
    def delete(self, request):
        services.delete_person(self.own(), self.actor)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeImageView(MeView):
    parser_classes = [MultiPartParser]
    throttle_classes = TeamApiView.throttle_classes
    http_method_names = ["put", "delete", "options"]

    @doc("Set the own image (multipart: image, source=upload|discord)", body=True)
    def put(self, request):
        person = services.set_person_image(
            self.own(),
            request.data.get("source", "upload"),
            request.FILES.get("image"),
            self.actor,
        )
        return self.person_response(person)

    @doc("Remove the own image (person icon)")
    def delete(self, request):
        return self.person_response(services.clear_person_image(self.own(), self.actor))


# ---------------------------------------------------------------------------
# Admin endpoints for people
# ---------------------------------------------------------------------------


class PeopleView(TeamApiView):
    @doc(
        "List people",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("section", str),
            OpenApiParameter("q", str),
            OpenApiParameter("review", str, description="open: waiting for review"),
            OpenApiParameter("limit", int),
            OpenApiParameter("offset", int),
        ],
    )
    def get(self, request):
        people = Person.objects.prefetch_related("links", "responsibilities").order_by(
            "display_name",
        )
        if request.query_params.get("review") == "open":
            people = people.filter(
                Q(status=Person.PENDING)
                | (
                    Q(status__in=[Person.ACTIVE, Person.HIDDEN])
                    & (~Q(pending_changes={}) | ~Q(pending_image_source=""))
                ),
            )
        state = request.query_params.get("status")
        if state:
            if state not in dict(Person.STATUSES):
                raise team_error("invalid_value", field="status")
            people = people.filter(status=state)
        if section := request.query_params.get("section"):
            people = people.filter(memberships__section=services.get_section(section))
        if query := request.query_params.get("q", "").strip():
            people = people.filter(
                Q(display_name__icontains=query)
                | Q(discord_name__icontains=query)
                | Q(discord_id=query),
            )
        limit, offset = (
            _int(request, "limit", 50, 1, MAX_PEOPLE),
            _int(
                request,
                "offset",
                0,
                0,
                10**6,
            ),
        )
        return Response(
            {
                "count": people.count(),
                "results": [
                    serialize.person_data(person)
                    for person in people[offset : offset + limit]
                ],
            },
        )

    @doc("Add a person (also without Discord)", body=True)
    def post(self, request):
        data = self.body(request)
        person = services.create_person(
            dict(data) if isinstance(data, dict) else data,
            self.actor,
        )
        return self.person_response(person, status.HTTP_201_CREATED)


class PersonView(TeamApiView):
    @doc("Read a person (Discord ID or slug)")
    def get(self, request, ref):
        return self.person_response(services.get_person(ref))

    @doc("Change a person", body=True)
    def patch(self, request, ref):
        person = services.get_person(ref)
        self.check_if_match(request, person)
        return self.person_response(
            services.update_person(person, self.body(request), self.actor),
        )

    @doc("Delete a person")
    def delete(self, request, ref):
        services.delete_person(services.get_person(ref), self.actor)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReviewView(TeamApiView):
    action = ""

    @doc("Approve, reject, hide or restore", body=True)
    def post(self, request, ref):
        data = self.body(request) or {}
        if not isinstance(data, dict):
            raise team_error("invalid_type", field_name="body", expected="{…}")
        person = services.get_person(ref)
        # The admin decides on the version they saw: the bot sends its ETag.
        self.check_if_match(request, person)
        person = services.review(
            person,
            self.action,
            self.actor,
            note=data.get("reason") or data.get("note") or "",
            memberships=data.get("memberships") if self.action == "approve" else None,
        )
        return self.person_response(person)


class ClaimView(TeamApiView):
    @doc("Take the open review (Ich prüfe das)")
    def post(self, request, ref):
        person = services.claim_review(services.get_person(ref), self.actor)
        return self.person_response(person)


class MembershipsView(TeamApiView):
    @doc("Replace all memberships", body=True)
    def put(self, request, ref):
        person = services.set_memberships(
            services.get_person(ref),
            self.body(request, list_key="memberships"),
            self.actor,
        )
        return self.person_response(person)

    @doc("Add one membership or change its role", body=True)
    def post(self, request, ref):
        person = services.add_membership(
            services.get_person(ref),
            self.body(request),
            self.actor,
        )
        return self.person_response(person)


class MembershipView(TeamApiView):
    @doc("Remove a person from a section")
    def delete(self, request, ref, section):
        person = services.remove_membership(
            services.get_person(ref),
            section,
            self.actor,
        )
        return self.person_response(person)


class PersonImageView(TeamApiView):
    parser_classes = [MultiPartParser]

    @doc("Set a person's image (multipart: image, source)", body=True)
    def put(self, request, ref):
        person = services.set_person_image(
            services.get_person(ref),
            request.data.get("source", "upload"),
            request.FILES.get("image"),
            self.actor,
            direct=True,
        )
        return self.person_response(person)

    @doc("Remove a person's image")
    def delete(self, request, ref):
        person = services.clear_person_image(
            services.get_person(ref),
            self.actor,
            direct=True,
        )
        return self.person_response(person)


# ---------------------------------------------------------------------------
# Admin endpoints for sections and roles
# ---------------------------------------------------------------------------


def _sections():
    return TeamPage.current().sections.prefetch_related("roles")


class SectionsView(TeamApiView):
    @doc("List sections with roles")
    def get(self, request):
        return Response(
            {"results": [serialize.section_data(section) for section in _sections()]},
        )

    @doc("Create a section (roles default to one 'member' role)", body=True)
    def post(self, request):
        section = services.create_section(self.body(request), self.actor)
        return Response(serialize.section_data(section), status=status.HTTP_201_CREATED)


class SectionReorderView(TeamApiView):
    @doc("Order of all sections: [keys]", body=True)
    def post(self, request):
        keys = services.reorder_sections(
            self.body(request, list_key="order"),
            self.actor,
        )
        return Response({"order": keys})


class SectionView(TeamApiView):
    @doc("Read a section")
    def get(self, request, key):
        return Response(serialize.section_data(services.get_section(key)))

    @doc("Change a section", body=True)
    def patch(self, request, key):
        section = services.update_section(
            services.get_section(key),
            self.body(request),
            self.actor,
        )
        return Response(serialize.section_data(section))

    @doc("Delete a section (members move to the default section)")
    def delete(self, request, key):
        services.delete_section(services.get_section(key), self.actor)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RolesView(TeamApiView):
    @doc("Roles of a section")
    def get(self, request, key):
        section = services.get_section(key)
        return Response(
            {"results": [serialize.role_data(role) for role in section.roles.all()]},
        )

    @doc("Add a role", body=True)
    def post(self, request, key):
        role = services.create_role(
            services.get_section(key),
            self.body(request),
            self.actor,
        )
        return Response(serialize.role_data(role), status=status.HTTP_201_CREATED)


class RoleView(TeamApiView):
    @doc("Change a role", body=True)
    def patch(self, request, key, role):
        item = services.get_role(services.get_section(key), role)
        item = services.update_role(item, self.body(request), self.actor)
        return Response(serialize.role_data(item))

    @doc("Delete a role (members keep the section without a role)")
    def delete(self, request, key, role):
        services.delete_role(
            services.get_role(services.get_section(key), role),
            self.actor,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Admin endpoints for the page
# ---------------------------------------------------------------------------


class PageView(TeamApiView):
    @doc("Hero, SEO, empty text, default section, auto approval")
    def get(self, request):
        return self.page_response()

    @doc("Change page settings", body=True)
    def patch(self, request):
        self.check_if_match(request, TeamPage.current())
        services.update_page(self.body(request), self.actor)
        return self.page_response()


class HeroImageView(TeamApiView):
    parser_classes = [MultiPartParser]

    @doc("Set the hero image (multipart: image, hero_image_alt_de/_en)", body=True)
    def put(self, request):
        services.set_hero_image(
            request.FILES.get("image"),
            self.actor,
            alt={
                name: request.data[name]
                for name in ("hero_image_alt_de", "hero_image_alt_en")
                if name in request.data
            },
        )
        return self.page_response()

    @doc("Remove the hero image")
    def delete(self, request):
        services.clear_hero_image(self.actor)
        return self.page_response()


class PreviewView(TeamApiView):
    @doc("What the page shows", parameters=[OpenApiParameter("language", str)])
    def get(self, request):
        language = request.query_params.get("language", "de")
        language = language if language in {"de", "en"} else "de"
        page = TeamPage.current()
        counts = dict(
            Person.objects.values_list("status").annotate(n=Count("pk")).order_by(),
        )
        return Response(
            {
                "url": serialize.page_url(),
                "language": language,
                "hero_title": page.text("hero_title", language),
                "seo_title": page.text("seo_title", language),
                "meta_description": page.text("meta_description", language),
                "hero_image": serialize.image_data(page.hero_image)["url"],
                "people": {state: counts.get(state, 0) for state, _ in Person.STATUSES},
                "sections": [
                    {
                        "key": entry["key"],
                        "title": entry["title"],
                        "layout": entry["layout"],
                        "groups": [
                            {
                                "role": group["role"].key if group["role"] else None,
                                "label": group["label"],
                                "people": [
                                    serialize.person_ref(card["person"])
                                    for card in group["cards"]
                                ],
                            }
                            for group in entry["groups"]
                        ],
                    }
                    for entry in team_sections(page, language)
                ],
                "hidden_sections": list(
                    page.sections.filter(visible=False).values_list("key", flat=True),
                ),
            },
        )


# ---------------------------------------------------------------------------
# Meta and events
# ---------------------------------------------------------------------------


class ResponsibilitiesView(TeamApiView):
    """GET for every key (the bot fills its select); changes need team:admin."""

    @property
    def required_scope(self):
        return None if self.request.method in SAFE_METHODS else ADMIN

    @doc("Responsibilities to choose from", parameters=[OpenApiParameter("all", bool)])
    def get(self, request):
        items = Responsibility.objects.all()
        if request.query_params.get("all") not in {"1", "true"}:
            items = items.filter(active=True)
        return Response(
            {
                "max": MAX_RESPONSIBILITIES,
                "results": [serialize.responsibility_data(item) for item in items],
            },
        )

    @doc("Add a responsibility", body=True)
    def post(self, request):
        item = services.create_responsibility(self.body(request), self.actor)
        return Response(
            serialize.responsibility_data(item),
            status=status.HTTP_201_CREATED,
        )


class ResponsibilityView(TeamApiView):
    @doc("Change a responsibility", body=True)
    def patch(self, request, key):
        item = services.update_responsibility(
            services.get_responsibility(key),
            self.body(request),
            self.actor,
        )
        return Response(serialize.responsibility_data(item))

    @doc("Delete a responsibility (cards lose the tag)")
    def delete(self, request, key):
        services.delete_responsibility(services.get_responsibility(key), self.actor)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformsView(TeamApiView):
    required_scope = None
    discord_user = "never"

    @doc("Link platforms, aliases and examples")
    def get(self, request):
        return Response({"results": links.platform_catalog()})


class LimitsView(TeamApiView):
    required_scope = None
    discord_user = "never"

    @doc("Field lengths, link and image limits")
    def get(self, request):
        def lengths(model, names):
            return {name: model._meta.get_field(name).max_length for name in names}  # noqa: SLF001

        return Response(
            {
                "person": {
                    "display_name": Person._meta.get_field("display_name").max_length,  # noqa: SLF001
                    "bio": BIO_MAX,
                    "responsibilities": MAX_RESPONSIBILITIES,
                },
                "links": {
                    "max": links.MAX_LINKS,
                    "max_url_length": links.MAX_URL_LENGTH,
                },
                "section": lengths(Section, ["key", "title_de", "intro_de"]),
                "page": lengths(
                    TeamPage,
                    [
                        "hero_eyebrow_de",
                        "hero_title_de",
                        "seo_title_de",
                        "meta_description_de",
                        "hero_image_alt_de",
                        "empty_text_de",
                    ],
                )
                | {"hero_text_de": 400},
                "image": images.limits(),
                "statuses": [state for state, _ in Person.STATUSES],
                "layouts": [layout for layout, _ in Section.LAYOUTS],
            },
        )


class LinkCheckView(TeamApiView):
    required_scope = None
    discord_user = "never"

    @doc("Validate and normalize links without saving", body=True)
    def post(self, request):
        items = self.body(request, list_key="links")
        if not isinstance(items, list):
            raise team_error("invalid_type", field="links", expected="[…]")
        cleaned = links.clean_links(items)
        return Response(
            {
                "links": [
                    {
                        "platform": key,
                        "label": links.PLATFORMS[key].label,
                        "url": url,
                    }
                    for key, url in cleaned
                ],
            },
        )


class EventsView(TeamApiView):
    required_scope = EVENTS
    discord_user = "never"

    @doc(
        "Events after an ID",
        parameters=[OpenApiParameter("after", int), OpenApiParameter("limit", int)],
    )
    def get(self, request):
        after = _int(request, "after", 0, 0, 2**62)
        limit = _int(request, "limit", 100, 1, MAX_EVENTS)
        events = list(
            TeamEvent.objects.filter(pk__gt=after).order_by("pk")[: limit + 1],
        )
        latest = TeamEvent.objects.order_by("-pk").values_list("pk", flat=True).first()
        page = events[:limit]
        return Response(
            {
                "events": [event.as_dict() for event in page],
                "last_id": page[-1].pk if page else after,
                "latest_id": latest or 0,
                "has_more": len(events) > limit,
            },
        )


def _int(request, name, default, low, high):
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise team_error("invalid_type", field=name, expected="integer") from None
    return min(max(value, low), high)
