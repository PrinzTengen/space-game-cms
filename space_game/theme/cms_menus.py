"""Mark the main menu entry that belongs to the current page.

django CMS marks the first node whose URL equals the request path. Two cases
need a correction for our navigation, which shows CMS pages only:

* The stories apphook adds category and post nodes below "Logbuch". A
  category without a translation falls back to the list URL /stories/ and wins
  over the page itself, so no menu entry is highlighted.
* A redirect page such as "Presse" (/presse/ -> /stories/tag/presse/) never
  matches, because the browser shows the redirect target.

``attr["current"]`` marks the entry whose own address is open right now
(aria-current="page"); ``selected`` and ``ancestor`` keep their CMS meaning.
"""

from urllib.parse import urlsplit

from menus.base import Modifier
from menus.menu_pool import menu_pool


def _redirect_path(node):
    redirect = node.attr.get("redirect_url")
    return urlsplit(redirect).path if redirect else None


class CurrentPageModifier(Modifier):
    def modify(self, request, nodes, namespace, root_id, post_cut, breadcrumb):  # noqa: PLR0913, PLR0917 (CMS API)
        if post_cut or breadcrumb:
            return nodes
        pages = [node for node in nodes if node.attr.get("is_page")]
        target = next(
            (node for node in pages if _redirect_path(node) == request.path),
            None,
        )
        if target is None:
            selected = next((node for node in nodes if node.selected), None)
            if selected is None or selected.attr.get("is_page"):
                self._mark_current(request, selected)
                return nodes
            current_page = getattr(request, "current_page", None)
            target = next(
                (node for node in pages if current_page and node.id == current_page.pk),
                None,
            )
            if target is None:
                return nodes
        for node in nodes:
            node.selected = False
            node.ancestor = False
        target.selected = True
        parent = target.parent
        while parent is not None:
            parent.ancestor = True
            parent = parent.parent
        self._mark_current(request, target)
        return nodes

    @staticmethod
    def _mark_current(request, node):
        if node is not None and request.path in {
            node.get_absolute_url(),
            _redirect_path(node),
        }:
            node.attr["current"] = True


menu_pool.register_modifier(CurrentPageModifier)
