"""Fixed game colours for crews, roadmap tiles and steps.

Editors and MCP clients pick from this list instead of typing hex values, so
every accent keeps enough contrast on the dark panels.
"""

from django.utils.translation import gettext_lazy as _

CREW_COLORS = (
    ("#8be0ec", _("Cyan (Bridge)")),
    ("#62f568", _("Green (Shipyard)")),
    ("#ff8a3d", _("Orange (Engineering)")),
    ("#598cff", _("Blue (Optics)")),
    ("#cd7aff", _("Violet (Cartography)")),
    ("#fde868", _("Yellow (Navigators)")),
    ("#5eb5ff", _("Sky blue (Comms)")),
    ("#3fc9a5", _("Teal (Sound Deck)")),
    ("#d6b07a", _("Sand (Quartermasters)")),
    ("#ff7eb6", _("Pink (Security)")),
    ("#ffb454", _("Amber")),
    ("#50f883", _("Mint")),
)
CREW_COLOR_VALUES = frozenset(value for value, _label in CREW_COLORS)
DEFAULT_COLOR = "#8be0ec"


def safe_color(value):
    """A palette colour or the default; never echoes arbitrary input into CSS."""
    return value if value in CREW_COLOR_VALUES else DEFAULT_COLOR
