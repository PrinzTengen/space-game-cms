# ruff: noqa: C901, PLR0912, PLR0913, PLR0917
"""Read-mostly helpers that let an MCP client orient itself and check its work:
site overview, rendered draft previews, content search, audit log and
djangocms-transfer export/import.
"""

import json
import re
from html.parser import HTMLParser

from cms.models import CMSPlugin
from cms.models import Page
from cms.models import PageContent
from cms.plugin_pool import plugin_pool
from cms.plugin_rendering import ContentRenderer
from cms.toolbar.toolbar import CMSToolbar
from cms.toolbar.utils import get_object_preview_url
from cms.utils import page_permissions
from cms.utils.placeholder import get_placeholder_conf
from cms.utils.placeholder import get_placeholders
from cms.utils.placeholder import rescan_placeholders_for_obj
from django.conf import settings
from django.contrib.sites.models import Site
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Max
from django.db.models import Q
from django.forms.models import model_to_dict
from django.utils import translation
from django.utils.dateparse import parse_datetime
from djangocms_alias.models import Alias
from djangocms_alias.models import AliasContent
from djangocms_frontend.models import FrontendUIItem
from djangocms_stories.cms_appconfig import StoriesConfig
from djangocms_stories.models import PostContent
from djangocms_transfer.datastructures import ArchivedPlugin
from djangocms_transfer.exporter import get_placeholder_export_data
from djangocms_transfer.exporter import get_plugin_export_data
from djangocms_transfer.importer import import_plugins
from sekizai.context import SekizaiContext

from space_game.control import cms_services as cms
from space_game.control.models import AuditEvent
from space_game.control.services import audit
from space_game.control.services import catalog
from space_game.control.services import plain
from space_game.control.services import request_for

MAX_PREVIEW_TEXT = 20_000
MAX_SEARCH_HITS = 100
WORKFLOW = [
    "1. site_overview: page tree, templates with their slots, aliases (footer).",
    (
        "2. Edit content: content_versions(action='draft') returns the draft id; "
        "plugins_read(action='list') on that draft lists the plugin IDs to edit."
    ),
    (
        "3. plugins_read(action='types', content_id, slot) shows what a slot "
        "allows; plugins_read(action='schema', plugin_type) shows the fields."
    ),
    "4. plugins_write(action='tree') builds nested components in one call.",
    (
        "5. content_preview on the draft, content_versions(action='compare'), then "
        "content_versions(action='publish') (needs the mcp:publish scope)."
    ),
]


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------


def template_slots(template):
    slots = []
    for declared in get_placeholders(template):
        slot = declared.slot
        slots.append(
            {
                "slot": slot,
                "allowed_root_plugins": get_placeholder_conf("plugins", slot, template),
                "excluded_plugins": get_placeholder_conf(
                    "excluded_plugins",
                    slot,
                    template,
                )
                or [],
                "limits": get_placeholder_conf("limits", slot, template) or {},
            },
        )
    return slots


def site_overview(user):
    if not user.has_perm("cms.view_page"):
        raise PermissionDenied
    site = Site.objects.get(pk=settings.SITE_ID)
    contents = {}
    for content in PageContent.admin_manager.latest_content().filter(
        page__site_id=settings.SITE_ID,
    ):
        contents.setdefault(content.page_id, []).append(content)
    pages = []
    for page in Page.objects.filter(site_id=settings.SITE_ID).order_by("path"):
        if not page_permissions.user_can_view_page(user, page):
            continue
        pages.append(
            {
                "page_id": page.pk,
                "parent_id": page.parent_id,
                "depth": page.depth,
                "is_home": page.is_home,
                "reverse_id": page.reverse_id,
                "application_urls": page.application_urls,
                "contents": [
                    cms.content_info(item) for item in contents.get(page.pk, [])
                ],
            },
        )
    templates = []
    for template, name in settings.CMS_TEMPLATES:
        try:
            slots = template_slots(template)
        except Exception as exc:  # noqa: BLE001 - report broken templates, go on
            slots = [{"error": str(exc)}]
        templates.append({"template": template, "name": str(name), "slots": slots})
    result = {
        "site": {"id": site.pk, "domain": site.domain, "name": site.name},
        "you": {"username": user.username, "superuser": user.is_superuser},
        "languages": [code for code, _ in settings.LANGUAGES],
        "pages": pages,
        "templates": templates,
        "workflow": WORKFLOW,
    }
    if user.has_perm("djangocms_alias.view_alias"):
        result["aliases"] = [
            {
                "alias_id": alias.pk,
                "name": alias.name,
                "static_code": alias.static_code,
                "contents": [
                    cms.content_info(item)
                    for item in AliasContent.admin_manager.latest_content().filter(
                        alias=alias,
                    )
                ],
            }
            for alias in Alias.objects.filter(
                Q(site_id=settings.SITE_ID) | Q(site__isnull=True),
            )
        ]
    if user.has_perm("djangocms_stories.view_post"):
        result["stories"] = {
            "configs": [
                {"app_config_id": config.pk, "namespace": config.namespace}
                for config in StoriesConfig.objects.all()
            ],
            "latest": [
                {
                    "id": item.pk,
                    "language": item.language,
                    "title": item.title,
                    "state": cms.content_info(item)["state"],
                }
                for item in PostContent.admin_manager.latest_content().order_by(
                    "-pk",
                )[:10]
            ],
        }
    result["records"] = [item["model"] for item in catalog(user)]
    return result


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------


class Summary(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.headings = []
        self.links = []
        self.images = []
        self._skip = 0
        self._heading = None
        self._link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading = [tag, []]
        elif tag == "a":
            self._link = [attrs.get("href"), []]
        elif tag == "img":
            self.images.append({"src": attrs.get("src"), "alt": attrs.get("alt")})
        elif tag in {"br", "p", "div", "li", "section", "article"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif self._heading and tag == self._heading[0]:
            self.headings.append(
                {
                    "level": int(tag[1]),
                    "text": " ".join("".join(self._heading[1]).split()),
                },
            )
            self._heading = None
        elif tag == "a" and self._link:
            self.links.append(
                {
                    "href": self._link[0],
                    "text": " ".join("".join(self._link[1]).split()),
                },
            )
            self._link = None

    def handle_data(self, data):
        if self._skip:
            return
        self.text.append(data)
        if self._heading:
            self._heading[1].append(data)
        if self._link:
            self._link[1].append(data)

    def result(self):
        text = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.text))
        text = re.sub(r"\n\s*", "\n", text).strip()
        return {
            "text": text[:MAX_PREVIEW_TEXT],
            "truncated": len(text) > MAX_PREVIEW_TEXT,
            "headings": self.headings,
            "links": self.links,
            "images": self.images,
        }


def summarize(html):
    parser = Summary()
    parser.feed(html)
    parser.close()
    return parser.result()


def render_content(user, content):
    """Render every placeholder of a content object (any version state)."""
    request = request_for(user, path=get_object_preview_url(content, content.language))
    request.LANGUAGE_CODE = content.language
    page = content.page if isinstance(content, PageContent) else None
    request.current_page = page
    request.toolbar = CMSToolbar(request)
    request.toolbar.set_object(content)
    renderer = ContentRenderer(request)
    slots = {}
    with translation.override(content.language):
        for slot, placeholder in rescan_placeholders_for_obj(content).items():
            context = SekizaiContext(
                {"request": request, "LANGUAGE_CODE": content.language},
            )
            try:
                slots[slot] = {
                    "html": str(
                        renderer.render_placeholder(
                            placeholder,
                            context,
                            language=content.language,
                            page=page,
                            editable=False,
                            use_cache=False,
                        ),
                    ),
                }
            except Exception as exc:  # noqa: BLE001 - report the failing slot
                slots[slot] = {"error": f"{exc.__class__.__name__}: {exc}"}
    return slots


def preview(user, kind, content_id, output="summary"):
    content = cms.version_content(kind, content_id)
    cms.content_permission(user, content, "view")
    rendered = render_content(user, content)
    result = {
        **cms.content_info(content, detail=True),
        "preview_url": get_object_preview_url(content, content.language),
        "placeholders": {},
    }
    if isinstance(content, PostContent) and content.post_text:
        rendered = {"post_text": {"html": content.post_text}, **rendered}
    for slot, item in rendered.items():
        if "error" in item or output == "html":
            result["placeholders"][slot] = item
        else:
            result["placeholders"][slot] = summarize(item["html"])
    return result


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def plugin_text(plugin):
    instance, _ = plugin.get_plugin_instance()
    if instance is None:
        return ""
    if isinstance(instance, FrontendUIItem):
        data = instance.config
    else:
        data = model_to_dict(instance)
        for key in ("id", "cmsplugin_ptr", "placeholder", "parent", "language"):
            data.pop(key, None)
    return json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, default=str)


def snippet(text, needle):
    index = text.lower().find(needle)
    if index < 0:
        return None
    start = max(0, index - 60)
    return ("…" if start else "") + text[start : index + len(needle) + 60]


def _search_content(user, content, needle, hits, fields):
    kind = cms.kind_of(content)
    base = {
        "kind": kind,
        "content_id": content.pk,
        "language": content.language,
        "title": cms.content_info(content)["title"],
    }
    for field in fields:
        value = str(getattr(content, field, "") or "")
        if found := snippet(value, needle):
            hits.append({**base, "field": field, "snippet": found})
    for placeholder in content.placeholders.all():
        for plugin in placeholder.get_plugins(content.language):
            if found := snippet(plugin_text(plugin), needle):
                hits.append(
                    {
                        **base,
                        "slot": placeholder.slot,
                        "plugin_id": plugin.pk,
                        "plugin_type": plugin.plugin_type,
                        "snippet": found,
                    },
                )
            if len(hits) >= MAX_SEARCH_HITS:
                return


def search(user, query, kinds=None, language=None):
    needle = (query or "").strip().lower()
    if len(needle) < 2:  # noqa: PLR2004
        msg = "Search for at least two characters."
        raise ValidationError(msg)
    kinds = set(kinds or ["page", "story", "alias"])
    hits = []
    sources = []
    if "page" in kinds and user.has_perm("cms.view_page"):
        sources.append(
            (
                PageContent.admin_manager.latest_content().filter(
                    page__site_id=settings.SITE_ID,
                ),
                ["title", "page_title", "menu_title", "meta_description", "slug"],
            ),
        )
    if "story" in kinds and user.has_perm("djangocms_stories.view_post"):
        sources.append(
            (
                PostContent.admin_manager.latest_content(),
                ["title", "subtitle", "abstract", "post_text", "slug"],
            ),
        )
    if "alias" in kinds and user.has_perm("djangocms_alias.view_aliascontent"):
        sources.append((AliasContent.admin_manager.latest_content(), ["name"]))
    for contents, fields in sources:
        queryset = contents.filter(language=language) if language else contents
        for content in queryset:
            if isinstance(content, PageContent) and not (
                page_permissions.user_can_view_page(user, content.page)
            ):
                continue
            _search_content(user, content, needle, hits, fields)
            if len(hits) >= MAX_SEARCH_HITS:
                return {"hits": hits, "truncated": True}
    return {"hits": hits, "truncated": False}


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


AUDIT_SOURCES = {key for key, _ in AuditEvent.SOURCES}
AUDIT_ACTIONS = {key for key, _ in AuditEvent.ACTIONS}
AUDIT_CHANGES_PER_GROUP = 25


def _audit_event(event, *, who=True):
    data = {
        "id": event.pk,
        "when": event.created,
        "action": event.action,
    }
    if who:
        data |= {
            "who": event.actor_name or "system",
            "user_id": event.actor_id,
            "source": event.source,
        }
    for key in ["tool", "target", "model", "object_id", "object_repr"]:
        if value := getattr(event, key):
            data["object" if key == "object_repr" else key] = value
    if event.changes:
        data["changes"] = event.changes
    return data


def audit_log(
    user,
    *,
    who="",
    source="",
    action="",
    model="",
    tool="",
    query="",
    since=None,
    until=None,
    mine=False,
    grouped=True,
    limit=30,
):
    """Everything that happened on the site, newest first, with names.

    grouped=True folds all events of one request/MCP call into one entry
    ("who did what when, and which objects changed").
    """
    if not (user.is_superuser or user.has_perm("control.view_auditevent")):
        raise PermissionDenied
    limit = min(max(limit, 1), 200)
    events = AuditEvent.objects.all()
    for name, value in [("since", since), ("until", until)]:
        if not value:
            continue
        moment = parse_datetime(value)
        if moment is None:
            msg = f"{name} must be an ISO 8601 datetime."
            raise ValidationError(msg)
        events = events.filter(
            **{"created__gte" if name == "since" else "created__lte": moment},
        )
    if source:
        if source not in AUDIT_SOURCES:
            msg = f"source must be one of {sorted(AUDIT_SOURCES)}."
            raise ValidationError(msg)
        events = events.filter(source=source)
    if action:
        if action not in AUDIT_ACTIONS:
            msg = f"action must be one of {sorted(AUDIT_ACTIONS)}."
            raise ValidationError(msg)
        events = events.filter(action=action)
    if mine:
        events = events.filter(actor=user)
    if who:
        events = events.filter(
            Q(actor_name__icontains=who) | Q(actor__username__iexact=who),
        )
    if model:
        events = events.filter(model__startswith=model.lower())
    if tool:
        events = events.filter(tool__startswith=tool)
    if query:
        events = events.filter(
            Q(object_repr__icontains=query) | Q(target__icontains=query),
        )
    if not grouped:
        return [_audit_event(event) for event in events[:limit]]

    request_ids = list(
        events.values("request_id")
        .annotate(last=Max("created"))
        .order_by("-last")
        .values_list("request_id", flat=True)[:limit],
    )
    rows = AuditEvent.objects.filter(request_id__in=request_ids).order_by(
        "created",
        "id",
    )
    groups = {}
    for event in rows:
        group = groups.setdefault(
            event.request_id,
            {
                "when": event.created,
                "who": event.actor_name or "system",
                "user_id": event.actor_id,
                "source": event.source,
                "client": event.client,
                "ip": event.ip,
                "request_id": event.request_id,
                "actions": [],
                "changes": [],
                "changes_total": 0,
            },
        )
        group["when"] = event.created
        if event.action in {"tool", "login", "logout", "login_failed", "denied"}:
            group["actions"].append(_audit_event(event, who=False))
            continue
        group["changes_total"] += 1
        if len(group["changes"]) < AUDIT_CHANGES_PER_GROUP:
            group["changes"].append(_audit_event(event, who=False))
    result = []
    for request_id in request_ids:
        group = groups[request_id]
        group["summary"] = _audit_summary(group)
        result.append(
            {key: value for key, value in group.items() if value not in ("", None)},
        )
    return result


def _audit_summary(group):
    verbs = {"create": "created", "update": "changed", "delete": "deleted"}
    parts = [item.get("tool") or item["action"] for item in group["actions"]]
    counts = {}
    for change in group["changes"]:
        key = (verbs.get(change["action"], change["action"]), change.get("model", ""))
        counts[key] = counts.get(key, 0) + 1
    parts += [f"{verb} {count}x {model}" for (verb, model), count in counts.items()]
    if group["changes_total"] > len(group["changes"]):
        parts.append(f"+{group['changes_total'] - len(group['changes'])} more changes")
    return f"{group['who']} via {group['source']}: " + "; ".join(parts)


# ---------------------------------------------------------------------------
# Transfer (djangocms-transfer JSON)
# ---------------------------------------------------------------------------


def _archived(data):
    keys = set(ArchivedPlugin._fields)
    if not isinstance(data, list) or not all(
        isinstance(item, dict) and keys <= set(item) for item in data
    ):
        msg = (
            "plugins must be a djangocms-transfer list of "
            f"{{{', '.join(ArchivedPlugin._fields)}}} objects."
        )
        raise ValidationError(msg)
    return [ArchivedPlugin(**{key: item[key] for key in keys}) for item in data]


@transaction.atomic
def transfer(
    user,
    action,
    kind,
    content_id,
    slot=None,
    plugin_id=None,
    parent_id=None,
    data=None,
):
    content = cms.version_content(kind, content_id)
    if action == "export":
        cms.content_permission(user, content, "view")
        placeholders = {p.slot: p for p in content.placeholders.all()}
        if plugin_id:
            plugin = CMSPlugin.objects.get(
                pk=plugin_id,
                placeholder__in=placeholders.values(),
            )
            exported = {
                "slot": plugin.placeholder.slot,
                "plugins": get_plugin_export_data(plugin),
            }
        elif slot:
            exported = {
                "slot": slot,
                "plugins": get_placeholder_export_data(
                    placeholders[slot],
                    content.language,
                ),
            }
        else:
            exported = {
                "placeholders": [
                    {
                        "placeholder": name,
                        "plugins": get_placeholder_export_data(p, content.language),
                    }
                    for name, p in placeholders.items()
                ],
            }
        return plain({**cms.content_info(content), **exported})
    if action != "import":
        msg = "transfer action must be export or import."
        raise ValidationError(msg)
    cms.require_draft(user, content)
    placeholders = rescan_placeholders_for_obj(content)
    if not isinstance(data, dict):
        msg = "data must be an export result: {slot, plugins} or {placeholders}."
        raise ValidationError(msg)
    if "placeholders" in data:
        batches = [
            (item.get("placeholder"), item.get("plugins"))
            for item in data["placeholders"]
        ]
    else:
        batches = [(slot or data.get("slot"), data.get("plugins"))]
    imported = 0
    for name, items in batches:
        if name not in placeholders:
            msg = f"Unknown slot {name}. Slots: {', '.join(placeholders)}"
            raise ValidationError(msg)
        placeholder = placeholders[name]
        archived = _archived(items or [])
        roots = {item.pk for item in archived}
        parent = (
            placeholder.get_plugins(content.language).get(pk=parent_id)
            if parent_id
            else None
        )
        for item in archived:
            try:
                plugin_pool.get_plugin(item.plugin_type)
            except KeyError:
                msg = f"Unknown plugin type {item.plugin_type}."
                raise ValidationError(msg) from None
            if not placeholder.has_add_plugin_permission(user, item.plugin_type):
                raise PermissionDenied
            if item.parent_id not in roots:
                cms.validate_plugin_parent(
                    plugin_pool.get_plugin(item.plugin_type),
                    parent,
                    name,
                    content,
                )
        import_plugins(
            archived,
            placeholder,
            content.language,
            root_plugin_id=parent_id,
        )
        imported += len(archived)
    audit(user, "transfer.import", f"{kind}:{content.pk}")
    return {"imported": imported, **cms.content_info(content)}
