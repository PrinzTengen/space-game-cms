"""The event bar of the home hero under the navbar of every other page."""

from django import template
from django.utils.translation import get_language

from space_game.theme import countdown

register = template.Library()


@register.inclusion_tag("theme/components/site_event_bar.html", takes_context=True)
def site_event_bar(context):
    """Show the bar of the home hero's countdown, except on the home page itself.

    The home page renders the bar inside its hero. Everywhere else it appears
    while the published home hero has a countdown with the bar switched on.
    """
    request = context.get("request")
    page = getattr(request, "current_page", None)
    if page is not None and getattr(page, "is_home", False):
        return {}
    found = countdown.home_bar(get_language() or "en")
    if found is None:
        return {}
    instance, data = found
    return {"instance": instance, "countdown": data}
