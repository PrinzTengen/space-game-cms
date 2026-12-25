"""Logbook helpers: the editable overview page and links across languages."""

from http import HTTPStatus

from cms.models import PageContent
from django.conf import settings
from django.http import HttpResponseRedirect
from django.utils.cache import patch_vary_headers
from django.utils.deprecation import MiddlewareMixin
from django.utils.translation import activate
from django.utils.translation import get_language

from space_game.theme.story_urls import story_destination


class LogbookToolbarMiddleware(MiddlewareMixin):
    def process_template_response(self, request, response):
        match = request.resolver_match
        if (
            not match
            or match.url_name != "posts-latest"
            or not request.user.is_staff
            or not hasattr(request, "toolbar")
        ):
            return response

        toolbar = request.toolbar
        page = getattr(request, "current_page", None)
        if page and page.reverse_id == "stories" and toolbar.get_object() is None:
            # Stories sets an object on article pages, but not on its list view.
            # Versioning needs the page object to offer Edit / New Draft.
            content = PageContent.objects.filter(
                page=page,
                language=toolbar.request_language,
            ).first()
            if content:
                toolbar.set_object(content)
        return response


class StoryLanguageMiddleware:
    """Make shared logbook links work in every language.

    Only runs after a 404. A link in the other language's form is redirected to
    the path of the visitor's language. A story without a translation is shown in
    its own language, without changing the visitor's language cookie.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code != HTTPStatus.NOT_FOUND or request.method not in {
            "GET",
            "HEAD",
        }:
            return response
        active = get_language()
        destination = story_destination(request.path_info, active)
        if destination is None:
            return response
        if destination.path != request.path_info:
            query = request.META.get("QUERY_STRING", "")
            url = f"{destination.path}?{query}" if query else destination.path
            response = HttpResponseRedirect(url)
        elif destination.language != active:
            response = self.show_in(destination.language, request)
        else:
            return response
        # The answer depends on the language cookie and the browser language.
        patch_vary_headers(response, ["Accept-Language", "Cookie"])
        return response

    def show_in(self, language, request):
        activate(language)
        request.LANGUAGE_CODE = language
        # The CMS remembers the page it did not find in the first attempt.
        if hasattr(request, "_current_page_cache"):
            del request._current_page_cache  # noqa: SLF001
        response = self.get_response(request)
        response.cookies.pop(settings.LANGUAGE_COOKIE_NAME, None)
        return response
