from cms.app_base import CMSApp
from cms.apphook_pool import apphook_pool
from django.utils.translation import gettext_lazy as _


@apphook_pool.register
class TeamApphook(CMSApp):
    app_name = "team"
    name = _("Team (Contributors)")

    def get_urls(self, page=None, language=None, **kwargs):
        return ["space_game.team.urls"]
