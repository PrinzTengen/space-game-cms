"""The page frame every template shares: a full-width hero slot, then one container."""

HERO_PLUGIN = "SpaceGameHeroPlugin"
CONTRIBUTORS_TEMPLATE = "cms/contributors.html"


def hero_slot(template):
    """The slot a template renders full width above the content container."""
    return "contributor_hero" if template == CONTRIBUTORS_TEMPLATE else "hero"
