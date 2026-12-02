# ruff: noqa: C901, PLR0911, PLR0912, PLR0913, PLR0915, PLR0917
"""Versioned CMS content for the MCP tools: pages, aliases, stories and plugins.

Every operation runs through the same permission checks, forms and views the
django CMS admin uses, so the MCP can do exactly what the acting admin can.
"""

import json

from cms.api import add_plugin
from cms.api import create_page
from cms.api import create_page_content
from cms.exceptions import PluginLimitReached
from cms.models import CMSPlugin
from cms.models import Page
from cms.models import PageContent
from cms.plugin_pool import plugin_pool
from cms.utils import page_permissions
from cms.utils.placeholder import get_declared_placeholders_for_obj
from cms.utils.placeholder import get_placeholder_conf
from cms.utils.placeholder import rescan_placeholders_for_obj
from cms.utils.plugins import copy_plugins_to_placeholder
from cms.utils.plugins import has_reached_plugin_limit
from django.conf import settings
from django.contrib import admin
from django.contrib.contenttypes.models import ContentType
from django.contrib.sites.models import Site
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from djangocms_alias.constants import DEFAULT_STATIC_ALIAS_CATEGORY_NAME
from djangocms_alias.models import Alias
from djangocms_alias.models import AliasContent
from djangocms_alias.models import Category
from djangocms_frontend.fields import HTMLFormField
from djangocms_frontend.models import FrontendUIItem
from djangocms_stories.models import Post
from djangocms_stories.models import PostContent
from djangocms_versioning.models import Version

from space_game.control.services import audit
from space_game.control.services import clean_form
from space_game.control.services import current_values
from space_game.control.services import form_data
from space_game.control.services import plain
from space_game.control.services import request_for
from space_game.control.services import schema
from space_game.theme.layout import HERO_PLUGIN
from space_game.theme.layout import hero_slot

KINDS = {"page": PageContent, "story": PostContent, "alias": AliasContent}
MAX_TREE_NODES = 200
# Page content fields the native "Page settings" form edits (per language, drafted).
PAGE_CONTENT_FIELDS = {
    "title",
    "slug",
    "template",
    "page_title",
    "menu_title",
    "meta_description",
    "overwrite_url",
    "redirect",
    "soft_root",
    "limit_visibility_in_menu",
    "xframe_options",
}
# Page fields of the native "Advanced settings" form (shared, live at once).
PAGE_ADVANCED_FIELDS = {
    "login_required",
    "reverse_id",
    "navigation_extenders",
    "application_urls",
    "application_namespace",
    "application_configs",
}


def permit(user, permission):
    if not user.has_perm(permission):
        raise PermissionDenied(permission)


def page_permission(user, content, action="change"):
    permit(user, f"cms.{action}_page")
    if action == "view" and not page_permissions.user_can_view_page(
        user,
        page=content.page,
    ):
        raise PermissionDenied
    if action == "change" and not page_permissions.user_can_change_page(
        user,
        page=content.page,
    ):
        raise PermissionDenied
    if action == "delete" and not page_permissions.user_can_delete_page(
        user,
        page=content.page,
    ):
        raise PermissionDenied


def version_content(kind, pk):
    model = KINDS.get(kind)
    if model is None:
        msg = "Content kind must be page, story or alias."
        raise ValidationError(msg)
    if pk is None:
        msg = f"content_id of the {kind} content is required."
        raise ValidationError(msg)
    if model is PageContent:
        return model.admin_manager.select_related("page").get(
            pk=pk,
            page__site_id=settings.SITE_ID,
        )
    return model.admin_manager.get(pk=pk)


def kind_of(content):
    for kind, model in KINDS.items():
        if isinstance(content, model):
            return kind
    msg = "Unsupported content."
    raise ValidationError(msg)


def content_permission(user, content, action="change"):
    if isinstance(content, PageContent):
        page_permission(user, content, action)
    elif isinstance(content, AliasContent):
        permit(user, f"djangocms_alias.{action}_aliascontent")
    else:
        permit(user, f"djangocms_stories.{action}_post")


def template_of(content):
    getter = getattr(content, "get_template", None)
    return getter() if getter else None


def draft_for(user, content):
    content_permission(user, content)
    version = Version.objects.get_for_content(content)
    if not version.check_edit_redirect.as_bool(user):
        raise PermissionDenied
    if version.state == "draft":
        return content
    ids = version.versionable.for_content_grouping_values(content).values_list(
        "pk",
        flat=True,
    )
    existing = Version.objects.filter(
        content_type=version.content_type,
        object_id__in=ids,
        state="draft",
    ).first()
    if existing:
        if not existing.check_edit_redirect.as_bool(user):
            raise PermissionDenied
        return existing.content
    return version.copy(user).content


def require_draft(user, content):
    content_permission(user, content)
    version = Version.objects.get_for_content(content)
    if version.state != "draft":
        msg = (
            f"{kind_of(content)} content {content.pk} is {version.state}. Call "
            "content_versions(action='draft') first, then use the returned draft "
            "id and the plugin IDs listed for that draft."
        )
        raise ValidationError(msg)
    if not version.check_edit_redirect.as_bool(user):
        raise PermissionDenied


def content_info(content, *, detail=False):
    version = Version.objects.get_for_content(content)
    result = {
        "kind": kind_of(content),
        "id": content.pk,
        "language": content.language,
        "version": version.pk,
        "state": version.state,
    }
    if isinstance(content, PageContent):
        page = content.page
        result.update(
            title=content.title,
            page_id=content.page_id,
            template=content.template,
            url=content.get_absolute_url(),
            in_navigation=content.in_navigation,
        )
        if detail:
            result.update(
                slug=content.slug,
                page_title=content.page_title,
                menu_title=content.menu_title,
                meta_description=content.meta_description,
                overwrite_url=content.overwrite_url,
                redirect=content.redirect,
                soft_root=content.soft_root,
                limit_visibility_in_menu=content.limit_visibility_in_menu,
                xframe_options=content.xframe_options,
                page={
                    "parent_id": page.parent_id,
                    "is_home": page.is_home,
                    "reverse_id": page.reverse_id,
                    "login_required": page.login_required,
                    "navigation_extenders": page.navigation_extenders,
                    "application_urls": page.application_urls,
                    "application_namespace": page.application_namespace,
                    "languages": page.get_languages(),
                },
            )
    elif isinstance(content, AliasContent):
        alias = content.alias
        result.update(
            title=content.name,
            alias_id=alias.pk,
            static_code=alias.static_code,
            category_id=alias.category_id,
        )
    else:
        result.update(
            title=content.title,
            post_id=content.post_id,
            slug=content.slug,
            abstract=content.abstract,
            subtitle=content.subtitle,
            post_text=content.post_text,
            metadata={
                "image_id": content.post.main_image_id,
                "app_config_id": content.post.app_config_id,
                "author_id": content.post.author_id,
                "category_ids": list(
                    content.post.categories.values_list("pk", flat=True),
                ),
                "tags": list(content.post.tags.values_list("name", flat=True)),
                "date_published": content.post.date_published,
                "date_published_end": content.post.date_published_end,
            },
        )
        if detail:
            result.update(meta_description=content.meta_description)
    return result


def delete_versioned_grouper(user, grouper, content_model):
    field = {PageContent: "page", PostContent: "post", AliasContent: "alias"}
    ids = content_model.admin_manager.filter(
        **{field[content_model]: grouper},
    ).values_list("pk", flat=True)
    versions = Version.objects.filter(
        content_type=ContentType.objects.get_for_model(content_model),
        object_id__in=ids,
    ).order_by("-pk")
    for version in versions:
        if version.state == "draft" and not version.check_discard.as_bool(user):
            raise PermissionDenied
        if version.state == "published":
            if not version.check_unpublish.as_bool(user):
                raise PermissionDenied
            version.unpublish(user)
        version.delete()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


def _page_admin_call(user, view_name, page, data, path):
    """Run a native PageAdmin POST view and translate its JSON-ish response."""
    page_admin = admin.site._registry[Page]  # noqa: SLF001
    request = request_for(
        user,
        path=path,
        data={**data, "site": settings.SITE_ID},
        method="post",
    )
    response = getattr(page_admin, view_name)(request, page.pk)
    body = response.content.decode(response.charset or "utf-8")
    status = response.status_code
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None
    if isinstance(payload, dict) and "status" in payload and "content" in payload:
        status, body = payload["status"], payload["content"]
        payload = None
    if status == 403:  # noqa: PLR2004
        raise PermissionDenied(body)
    if status >= 400:  # noqa: PLR2004
        raise ValidationError(body or "The CMS rejected the page operation.")
    return payload


def _page_change(user, content, values):
    """Edit page content through the native "Page settings" form."""
    unknown = set(values) - PAGE_CONTENT_FIELDS
    if unknown:
        msg = (
            f"Unsupported page fields: {', '.join(sorted(unknown))}. Content fields: "
            f"{', '.join(sorted(PAGE_CONTENT_FIELDS | {'in_navigation'}))}. "
            "Use action='settings' for "
            f"{', '.join(sorted(PAGE_ADVANCED_FIELDS))}."
        )
        raise ValidationError(msg)
    if "template" in values and values["template"] not in dict(settings.CMS_TEMPLATES):
        msg = (
            "Unknown page template. Choose one of: "
            f"{', '.join(dict(settings.CMS_TEMPLATES))}"
        )
        raise ValidationError(msg)
    content_admin = admin.site._registry[PageContent]  # noqa: SLF001
    request = request_for(user, path=f"/admin/cms/pagecontent/{content.pk}/change/")
    form_class = content_admin.get_form(request, content, change=True)
    data = {**current_values(form_class(instance=content)), **values}
    form = clean_form(form_class(data=form_data(data, form_class), instance=content))
    form.save()


def _page_tree(user, page):
    return [
        content_info(item, detail=True)
        for item in PageContent.admin_manager.latest_content().filter(page=page)
    ]


@transaction.atomic
def pages(
    user,
    action,
    content_id=None,
    values=None,
    language="en",
    parent_id=None,
    position=None,
):
    values = dict(values or {})
    if action == "list":
        permit(user, "cms.view_page")
        return [
            content_info(c)
            for c in PageContent.admin_manager.latest_content().filter(
                page__site_id=settings.SITE_ID,
                language=language,
            )
            if page_permissions.user_can_view_page(user, c.page)
        ]
    if action == "create":
        permit(user, "cms.add_page")
        if not values.get("title"):
            msg = "values.title is required to create a page."
            raise ValidationError(msg)
        parent = (
            Page.objects.get(pk=parent_id, site_id=settings.SITE_ID)
            if parent_id
            else None
        )
        site = Site.objects.get(pk=settings.SITE_ID)
        can_add = (
            page_permissions.user_can_add_subpage(user, parent, site)
            if parent
            else page_permissions.user_can_add_page(user, site)
        )
        if not can_add:
            raise PermissionDenied
        template = values.pop("template", "cms/default.html")
        if template not in dict(settings.CMS_TEMPLATES):
            choices = ", ".join(dict(settings.CMS_TEMPLATES))
            msg = f"Unknown page template. Choose one of: {choices}"
            raise ValidationError(msg)
        page = create_page(
            values.pop("title"),
            template,
            language,
            slug=values.pop("slug", None),
            parent=parent,
            site=site,
            created_by=user,
            in_navigation=values.pop("in_navigation", True),
        )
        content = PageContent.admin_manager.get(page=page, language=language)
        if values:
            _page_change(user, content, values)
            content.refresh_from_db()
        audit(user, "pages.create", content.pk)
        return content_info(content, detail=True)

    original = version_content("page", content_id)
    page = original.page
    if action == "get":
        content_permission(user, original, "view")
        return content_info(original, detail=True)
    if action == "delete":
        content_permission(user, original, "delete")
        target = original.page_id
        tree = [*page.get_descendants().order_by("-depth"), page]
        for item in tree:
            if not page_permissions.user_can_delete_page(user, page=item):
                raise PermissionDenied
        for item in tree:
            delete_versioned_grouper(user, item, PageContent)
        audit(user, "pages.delete", target)
        return {"deleted_page": target}
    if action == "translate":
        content_permission(user, original)
        permit(user, "cms.add_page")
        if language in page.get_languages():
            msg = (
                f"The page already has a {language} translation. Use action='update' "
                "with that content id instead (see pages_read get)."
            )
            raise ValidationError(msg)
        create_page_content(
            language,
            values.pop("title", original.title),
            page=page,
            created_by=user,
            slug=values.pop("slug", None),
            template=original.template,
        )
        content = PageContent.admin_manager.get(
            page=page,
            language=language,
            versions__state="draft",
        )
        if values:
            _page_change(user, content, values)
            content.refresh_from_db()
    elif action == "update":
        content = draft_for(user, original)
        in_navigation = values.pop("in_navigation", None)
        if values:
            _page_change(user, content, values)
            content.refresh_from_db()
        if in_navigation is not None:
            content.in_navigation = bool(in_navigation)
            content.save(update_fields=["in_navigation"])
    elif action == "settings":
        content_permission(user, original)
        unknown = set(values) - PAGE_ADVANCED_FIELDS
        if unknown or not values:
            msg = (
                f"Advanced settings fields: {', '.join(sorted(PAGE_ADVANCED_FIELDS))}"
                + (f" (unknown: {', '.join(sorted(unknown))})" if unknown else "")
            )
            raise ValidationError(msg)
        page_admin = admin.site._registry[Page]  # noqa: SLF001
        request = request_for(
            user,
            path=f"/admin/cms/page/{page.pk}/advanced-settings/",
        )
        if not page_admin.has_change_advanced_settings_permission(request, page):
            raise PermissionDenied
        form_class = page_admin.get_form(request, page, change=True)
        if set(values) - set(form_class.base_fields):
            raise PermissionDenied
        data = {**current_values(form_class(instance=page)), **values}
        clean_form(form_class(data=form_data(data, form_class), instance=page)).save()
        content = original
    elif action == "move":
        content_permission(user, original)
        if not page.urls.filter(slug__isnull=False).exists():
            msg = (
                "django CMS can only move a page that has been published once "
                "(it needs the page URL). Publish it first, or create it under the "
                "right parent with pages_write(create, parent_id=...)."
            )
            raise ValidationError(msg)
        _page_admin_call(
            user,
            "move_page",
            page,
            {"target": parent_id or "", "position": position or 0},
            f"/admin/cms/page/{page.pk}/move-page/",
        )
        content = original
    elif action == "set_home":
        content_permission(user, original)
        _page_admin_call(
            user,
            "set_home",
            page,
            {},
            f"/admin/cms/page/{page.pk}/set-home/",
        )
        content = original
    elif action == "duplicate":
        content_permission(user, original, "view")
        payload = _page_admin_call(
            user,
            "copy_page",
            page,
            {
                "target": parent_id or page.parent_id or "",
                "position": position if position is not None else 10_000,
                "copy_permissions": "",
            },
            f"/admin/cms/page/{page.pk}/copy-page/",
        )
        new_page = Page.objects.get(pk=payload["id"])
        audit(user, "pages.duplicate", new_page.pk)
        return {"page_id": new_page.pk, "contents": _page_tree(user, new_page)}
    else:
        msg = "Unsupported page operation."
        raise ValidationError(msg)
    audit(user, f"pages.{action}", content.pk)
    content.refresh_from_db()
    return content_info(content, detail=True)


# ---------------------------------------------------------------------------
# Aliases (static aliases such as the footer, and reusable content aliases)
# ---------------------------------------------------------------------------


def _alias_category(category_id):
    if category_id:
        return Category.objects.get(pk=category_id)
    return Category.objects.filter(
        translations__name=DEFAULT_STATIC_ALIAS_CATEGORY_NAME,
    ).first() or Category.objects.create(name=DEFAULT_STATIC_ALIAS_CATEGORY_NAME)


def alias_info(alias):
    contents = AliasContent.admin_manager.latest_content().filter(alias=alias)
    return {
        "alias_id": alias.pk,
        "name": alias.name,
        "static_code": alias.static_code,
        "category_id": alias.category_id,
        "category": str(alias.category),
        "site_id": alias.site_id,
        "in_use": alias.is_in_use,
        "contents": [content_info(content) for content in contents],
    }


@transaction.atomic
def aliases(user, action, content_id=None, alias_id=None, values=None, language="en"):
    values = dict(values or {})
    if action == "list":
        permit(user, "djangocms_alias.view_alias")
        return [
            alias_info(alias)
            for alias in Alias.objects.filter(
                Q(site_id=settings.SITE_ID) | Q(site__isnull=True),
            ).select_related("category")
        ]
    if action == "create":
        permit(user, "djangocms_alias.add_alias")
        if not values.get("name"):
            msg = "values.name is required to create an alias."
            raise ValidationError(msg)
        if set(values) - {"name", "category_id", "static_code"}:
            msg = "Alias create fields: name, category_id, static_code."
            raise ValidationError(msg)
        if (
            values.get("static_code")
            and Alias.objects.filter(
                static_code=values["static_code"],
            ).exists()
        ):
            msg = "An alias with this static_code exists already."
            raise ValidationError(msg)
        alias = Alias(
            category=_alias_category(values.get("category_id")),
            static_code=values.get("static_code") or None,
            site_id=None if values.get("static_code") else settings.SITE_ID,
        )
        alias.full_clean()
        alias.save()
        content = AliasContent.objects.with_user(user).create(
            alias=alias,
            name=values["name"],
            language=language,
        )
        audit(user, "aliases.create", alias.pk)
        return content_info(content, detail=True)
    if action == "get":
        if alias_id and not content_id:
            permit(user, "djangocms_alias.view_alias")
            return alias_info(Alias.objects.get(pk=alias_id))
        content = version_content("alias", content_id)
        content_permission(user, content, "view")
        return {
            **content_info(content, detail=True),
            "alias": alias_info(content.alias),
        }
    if action == "category":
        alias = Alias.objects.get(pk=alias_id)
        permit(user, "djangocms_alias.change_alias")
        alias.category = _alias_category(values.get("category_id"))
        alias.full_clean()
        alias.save()
        audit(user, "aliases.category", alias.pk)
        return alias_info(alias)
    if action == "delete":
        alias = Alias.objects.get(pk=alias_id) if alias_id else None
        if alias is None:
            alias = version_content("alias", content_id).alias
        alias_admin = admin.site._registry[Alias]  # noqa: SLF001
        if not alias_admin.has_delete_permission(request_for(user), alias):
            msg = "The alias is used on pages; only superusers may delete it."
            raise PermissionDenied(msg)
        target = alias.pk
        delete_versioned_grouper(user, alias, AliasContent)
        alias.delete()
        audit(user, "aliases.delete", target)
        return {"deleted_alias": target}
    original = version_content("alias", content_id)
    if action == "translate":
        content_permission(user, original)
        permit(user, "djangocms_alias.add_aliascontent")
        if AliasContent.admin_manager.filter(
            alias=original.alias,
            language=language,
        ).exists():
            msg = f"The alias already has {language} content; edit that one."
            raise ValidationError(msg)
        content = AliasContent.objects.with_user(user).create(
            alias=original.alias,
            name=values.get("name", original.name),
            language=language,
        )
    elif action == "update":
        if set(values) - {"name"}:
            msg = "Alias content fields: name. Edit its plugins with plugins_write."
            raise ValidationError(msg)
        content = draft_for(user, original)
        if "name" in values:
            content.name = values["name"]
            content.full_clean()
            content.save()
    else:
        msg = "Unsupported alias operation."
        raise ValidationError(msg)
    audit(user, f"aliases.{action}", content.pk)
    return content_info(content, detail=True)


# ---------------------------------------------------------------------------
# Plugins
# ---------------------------------------------------------------------------


def plugin_info(plugin, user):
    instance, _ = plugin.get_plugin_instance()
    result = {
        "id": plugin.pk,
        "type": plugin.plugin_type,
        "position": plugin.position,
        "parent_id": plugin.parent_id,
        "placeholder_id": plugin.placeholder_id,
    }
    if isinstance(instance, FrontendUIItem):
        result["values"] = instance.config
    elif instance is not None:
        cls = plugin.get_plugin_class()
        form_class = cls(cls.model, admin.site).get_form(request_for(user), instance)
        form = form_class(instance=instance)
        result["values"] = {
            name: list(value.values_list("pk", flat=True))
            if hasattr(value, "values_list")
            else value.pk
            if hasattr(value, "pk")
            else value
            for name, value in form.initial.items()
            if name in form.fields and name not in {"id", "cmsplugin_ptr"}
        }
    return result


def plugin_tree(plugins, user):
    """Nest plugin_info dicts under their parents, ordered by position."""
    nodes = {}
    roots = []
    for plugin in sorted(plugins, key=lambda item: item.position):
        node = {**plugin_info(plugin, user), "children": []}
        nodes[plugin.pk] = node
        parent = nodes.get(plugin.parent_id)
        (parent["children"] if parent else roots).append(node)
    return roots


def placeholder_rules(content, slot):
    template = template_of(content)
    allowed = [cls.__name__ for cls in plugin_pool.get_all_plugins(slot, content)]
    return {
        "slot": slot,
        "name": str(get_placeholder_conf("name", slot, template, default=slot)),
        "allowed_root_plugins": get_placeholder_conf("plugins", slot, template),
        "allowed_plugins": allowed,
        "limits": get_placeholder_conf("limits", slot, template) or {},
    }


def declared_slots(content):
    return [item.slot for item in get_declared_placeholders_for_obj(content)]


def plugin_type_info(cls, slot=None, content=None):
    result = {
        "type": cls.__name__,
        "name": str(cls.name),
        "module": str(cls.module or ""),
        "allow_children": bool(cls.allow_children),
        "require_parent": cls.require_parent,
    }
    if slot is not None:
        template = template_of(content) if content is not None else None
        restricted = cls.child_classes or get_placeholder_conf(
            "child_classes",
            slot,
            template,
        )
        if not cls.allow_children:
            result["child_types"] = []
        elif restricted:
            result["child_types"] = cls.get_child_classes(slot, page=content)
        else:
            result["child_types"] = "any"
        result["parent_types"] = cls.get_parent_classes(slot, page=content) or None
    return result


def validate_plugin_parent(cls, parent, slot, content):
    if cls.require_parent and parent is None:
        parents = cls.get_parent_classes(slot, page=content) or []
        msg = (
            f"{cls.__name__} requires a parent plugin"
            + (f" of type {', '.join(parents)}" if parents else "")
            + ". Pass parent_id."
        )
        raise ValidationError(msg)
    if parent:
        parent_admin = parent.get_plugin_class()
        allowed = parent_admin.get_child_classes(slot, page=content, instance=parent)
        if not parent_admin.allow_children or (
            allowed is not None and cls.__name__ not in allowed
        ):
            msg = (
                f"{cls.__name__} is not allowed under {parent.plugin_type}. "
                f"Allowed children: {', '.join(allowed or []) or 'none'}"
            )
            raise ValidationError(msg)
        parents = cls.get_parent_classes(slot, page=content, instance=parent)
        if parents and parent.plugin_type not in parents:
            msg = f"{cls.__name__} requires a parent of type {', '.join(parents)}."
            raise ValidationError(msg)


def _check_excluded(plugin_type, slot, template):
    """The slot's excluded_plugins apply at every depth, like in the editor."""
    excluded = get_placeholder_conf("excluded_plugins", slot, template) or []
    if plugin_type in excluded:
        hint = ""
        if plugin_type == HERO_PLUGIN:
            hint = f" A hero goes into the slot '{hero_slot(template)}'."
        msg = f"{plugin_type} is not allowed in '{slot}'.{hint}"
        raise ValidationError(msg)


def _validate_new_plugin(user, content, placeholder, slot, plugin_type, parent):
    try:
        cls = plugin_pool.get_plugin(plugin_type)
    except KeyError:
        msg = f"Unknown plugin type {plugin_type}. Use plugins_read(action='types')."
        raise ValidationError(msg) from None
    if not placeholder.has_add_plugin_permission(user, plugin_type):
        raise PermissionDenied
    template = template_of(content)
    configured = get_placeholder_conf("plugins", slot, template)
    # Like the CMS editor, the slot whitelist applies to root plugins; children are
    # governed by their parent's child_classes.
    if parent is None and configured is not None and plugin_type not in configured:
        msg = (
            f"{plugin_type} is not allowed at the root of '{slot}'. Allowed: "
            f"{', '.join(configured)}"
        )
        raise ValidationError(msg)
    _check_excluded(plugin_type, slot, template)
    try:
        has_reached_plugin_limit(placeholder, plugin_type, content.language, template)
    except PluginLimitReached as exc:
        raise ValidationError(str(exc)) from exc
    validate_plugin_parent(cls, parent, slot, content)
    return cls


def _add_plugin(user, content, placeholder, slot, plugin_type, parent, values):
    cls = _validate_new_plugin(user, content, placeholder, slot, plugin_type, parent)
    request = request_for(user)
    form_class = cls(cls.model, admin.site).get_form(request)
    if unknown := set(values or {}) - set(form_class.base_fields):
        msg = (
            f"Unknown {plugin_type} fields: {', '.join(sorted(unknown))}. "
            f"Fields: {', '.join(form_class.base_fields)}"
        )
        raise ValidationError(msg)
    empty = form_class()
    defaults = {
        name: empty.get_initial_for_field(field, name)
        for name, field in empty.fields.items()
        if field.initial is not None
    }
    form = clean_form(
        form_class(data=form_data({**defaults, **(values or {})}, form_class)),
    )
    if issubclass(cls.model, FrontendUIItem):
        return add_plugin(
            placeholder,
            plugin_type,
            content.language,
            target=parent,
            config=form.cleaned_data.get("config", {}),
        )
    fields = {field.name for field in cls.model._meta.concrete_fields}  # noqa: SLF001
    data = {
        key: value
        for key, value in form.cleaned_data.items()
        if key in fields
        and key
        not in {
            "id",
            "cmsplugin_ptr",
            "placeholder",
            "position",
            "language",
            "parent",
            "plugin_type",
        }
    }
    form.save(commit=False)
    added = add_plugin(
        placeholder,
        plugin_type,
        content.language,
        target=parent,
        **data,
    )
    form.instance = added
    form.save_m2m()
    return added


def _add_tree(user, content, placeholder, slot, nodes, parent, counter):
    if not isinstance(nodes, list):
        msg = "tree must be a list of {plugin_type, values, children} objects."
        raise ValidationError(msg)
    created = []
    for node in nodes:
        if not isinstance(node, dict) or not (
            node.get("plugin_type") or node.get("type")
        ):
            msg = "Every tree node needs plugin_type, optional values and children."
            raise ValidationError(msg)
        counter[0] += 1
        if counter[0] > MAX_TREE_NODES:
            msg = f"A tree may create at most {MAX_TREE_NODES} plugins per call."
            raise ValidationError(msg)
        if parent is not None:
            # add_plugin derives the position from the in-memory parent.
            parent.refresh_from_db()
        added = _add_plugin(
            user,
            content,
            placeholder,
            slot,
            node.get("plugin_type") or node.get("type"),
            parent,
            node.get("values"),
        )
        base = CMSPlugin.objects.get(pk=added.pk)
        children = _add_tree(
            user,
            content,
            placeholder,
            slot,
            node.get("children") or [],
            base,
            counter,
        )
        created.append({"id": base.pk, "type": base.plugin_type, "children": children})
    return created


def _source_plugins(user, source):
    if not isinstance(source, dict):
        msg = "source must be {kind, content_id, slot, plugin_id?}."
        raise ValidationError(msg)
    content = version_content(source.get("kind", "page"), source.get("content_id"))
    content_permission(user, content, "view")
    placeholder = content.placeholders.get(slot=source.get("slot"))
    plugins = placeholder.get_plugins(content.language)
    if source.get("plugin_id"):
        base = plugins.get(pk=source["plugin_id"])
        return [base, *base.get_descendants().order_by("position")]
    return list(plugins.order_by("position"))


@transaction.atomic
def plugins(
    user,
    action,
    content_id=None,
    slot=None,
    plugin_type=None,
    plugin_id=None,
    parent_id=None,
    values=None,
    position=None,
    kind="page",
    tree=None,
    source=None,
):
    if action == "types" and content_id is None:
        plugin_pool.discover_plugins()
        result = []
        for cls in plugin_pool.plugins.values():
            label = cls.model._meta.app_label  # noqa: SLF001
            name = cls.model._meta.model_name  # noqa: SLF001
            if user.has_perm(f"{label}.add_{name}") or user.has_perm(
                f"{label}.view_{name}",
            ):
                result.append(plugin_type_info(cls))
        return result
    if action == "schema":
        try:
            cls = plugin_pool.get_plugin(plugin_type)
        except KeyError:
            msg = f"Unknown plugin type {plugin_type}."
            raise ValidationError(msg) from None
        result = plugin_type_info(cls)
        result["fields"] = schema(
            cls(cls.model, admin.site).get_form(request_for(user)),
        )
        if content_id is not None and slot:
            content = version_content(kind, content_id)
            result.update(plugin_type_info(cls, slot, content))
        return result
    content = version_content(kind, content_id)
    if action == "types":
        content_permission(user, content, "view")
        if not slot:
            # Compact: the rules of every slot; pass slot for its plugin types.
            result = []
            for name in declared_slots(content):
                rules = placeholder_rules(content, name)
                rules["allowed_plugin_count"] = len(rules.pop("allowed_plugins"))
                result.append(rules)
            return result
        return [
            {
                **placeholder_rules(content, slot),
                "plugins": [
                    plugin_type_info(cls, slot, content)
                    for cls in plugin_pool.get_all_plugins(slot, content)
                ],
            },
        ]
    if action == "list":
        content_permission(user, content, "view")
        existing = {p.slot: p for p in content.placeholders.all()}
        slots = declared_slots(content)
        slots += [name for name in existing if name not in slots]
        return [
            {
                "slot": name,
                "placeholder_id": existing[name].pk if name in existing else None,
                "plugins": plugin_tree(
                    existing[name].get_plugins(content.language),
                    user,
                )
                if name in existing
                else [],
            }
            for name in slots
            if slot is None or name == slot
        ]
    # Operate on explicit draft IDs so a published plugin ID can never refer to
    # a different copied child after a version copy.
    require_draft(user, content)
    placeholders = rescan_placeholders_for_obj(content)
    if slot not in placeholders:
        msg = f"Unknown slot {slot}. Slots: {', '.join(placeholders)}"
        raise ValidationError(msg)
    placeholder = placeholders[slot]
    language_plugins = placeholder.get_plugins(content.language)
    parent = language_plugins.get(pk=parent_id) if parent_id else None
    instance = None
    if plugin_id:
        base = language_plugins.get(pk=plugin_id)
        instance, _ = base.get_plugin_instance()
    if action == "delete":
        if not all(
            placeholder.has_delete_plugin_permission(user, child)
            for child in [base, *base.get_descendants()]
        ):
            raise PermissionDenied
        placeholder.delete_plugin(base)
        audit(user, "plugins.delete", plugin_id)
        return {"deleted": plugin_id}
    if action == "move":
        if not placeholder.has_move_plugin_permission(user, base, placeholder):
            raise PermissionDenied
        if parent and (
            parent.pk == base.pk or base.get_descendants().filter(pk=parent.pk).exists()
        ):
            msg = "A plugin cannot be moved inside itself."
            raise ValidationError(msg)
        validate_plugin_parent(base.get_plugin_class(), parent, slot, content)
        if (
            not isinstance(position, int)
            or position < 1
            or position > language_plugins.count()
        ):
            msg = (
                "Supply an existing positive target position (1.."
                f"{language_plugins.count()}, placeholder-wide)."
            )
            raise ValidationError(msg)
        placeholder.move_plugin(base, target_position=position, target_plugin=parent)
        audit(user, "plugins.move", plugin_id)
        return plugin_info(placeholder.get_plugins().get(pk=plugin_id), user)
    if action == "add":
        instance = _add_plugin(
            user,
            content,
            placeholder,
            slot,
            plugin_type,
            parent,
            values,
        )
    elif action == "tree":
        created = _add_tree(user, content, placeholder, slot, tree, parent, [0])
        audit(user, "plugins.tree", f"{kind}:{content.pk}:{slot}")
        return {"created": created}
    elif action == "copy":
        sources = _source_plugins(user, source)
        if not sources:
            msg = "The source contains no plugins."
            raise ValidationError(msg)
        ids = {plugin.pk for plugin in sources}
        template = template_of(content)
        for plugin in sources:
            if not placeholder.has_add_plugin_permission(user, plugin.plugin_type):
                raise PermissionDenied
            _check_excluded(plugin.plugin_type, slot, template)  # nested ones too
            if plugin.parent_id not in ids:
                _validate_new_plugin(
                    user,
                    content,
                    placeholder,
                    slot,
                    plugin.plugin_type,
                    parent,
                )
        before = set(placeholder.get_plugins().values_list("pk", flat=True))
        copy_plugins_to_placeholder(
            sources,
            placeholder,
            language=content.language,
            root_plugin=parent,
        )
        new = placeholder.get_plugins().exclude(pk__in=before)
        audit(user, "plugins.copy", f"{kind}:{content.pk}:{slot}")
        return {"created": plugin_tree(new, user)}
    elif action == "update":
        if not placeholder.has_change_plugin_permission(user, base):
            raise PermissionDenied
        plugin_admin = base.get_plugin_class()(instance.__class__, admin.site)
        form_class = plugin_admin.get_form(request_for(user), instance)
        initial = form_class(instance=instance).initial
        if unknown := set(values or {}) - set(form_class.base_fields):
            msg = (
                f"Unknown {base.plugin_type} fields: {', '.join(sorted(unknown))}. "
                f"Fields: {', '.join(form_class.base_fields)}"
            )
            raise ValidationError(msg)
        # djangocms-frontend stores "all devices" as None, which a resubmitted
        # form would reject as "select at least one"; restore the full list.
        for name, field in form_class.base_fields.items():
            if initial.get(name) is None and isinstance(field.initial, (list, tuple)):
                initial[name] = field.initial
        data = form_data({**initial, **(values or {})}, form_class)
        form = clean_form(form_class(data=data, instance=instance))
        instance = form.save()
    else:
        msg = "Unsupported plugin operation."
        raise ValidationError(msg)
    audit(user, f"plugins.{action}", instance.pk)
    return plugin_info(instance, user)


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------


def outline(content, user):
    """Placeholder → nested (type, values) without IDs, for comparisons."""

    def strip(nodes):
        return [
            {
                "type": node["type"],
                "values": node.get("values"),
                "children": strip(node["children"]),
            }
            for node in nodes
        ]

    return {
        placeholder.slot: strip(
            plugin_tree(placeholder.get_plugins(content.language), user),
        )
        for placeholder in content.placeholders.all()
    }


def compare(content, other, user):
    skip = {"id", "version", "state", "url"}
    left = plain(content_info(content, detail=True))
    right = plain(content_info(other, detail=True))
    fields = {
        key: {"this": left.get(key), "other": right.get(key)}
        for key in sorted(set(left) | set(right))
        if key not in skip and left.get(key) != right.get(key)
    }
    left_outline = plain(outline(content, user))
    right_outline = plain(outline(other, user))
    placeholders = {
        slot: {"this": left_outline.get(slot, []), "other": right_outline.get(slot, [])}
        for slot in sorted(set(left_outline) | set(right_outline))
        if left_outline.get(slot, []) != right_outline.get(slot, [])
    }
    return {
        "this": {
            "id": content.pk,
            "state": Version.objects.get_for_content(content).state,
        },
        "other": {
            "id": other.pk,
            "state": Version.objects.get_for_content(other).state,
        },
        "identical": not fields and not placeholders,
        "fields": fields,
        "placeholders": placeholders,
    }


@transaction.atomic
def versions(user, action, kind, content_id, other_id=None):
    content = version_content(kind, content_id)
    content_permission(
        user,
        content,
        "view" if action in {"list", "compare"} else "change",
    )
    if action == "draft":
        result = draft_for(user, content)
        audit(user, "versions.draft", result.pk)
        return content_info(result)
    version = Version.objects.get_for_content(content)
    ids = version.versionable.for_content_grouping_values(content).values_list(
        "pk",
        flat=True,
    )
    siblings = Version.objects.filter(
        content_type=ContentType.objects.get_for_model(content),
        object_id__in=ids,
    )
    if action == "list":
        return list(
            siblings.order_by("-number").values(
                "id",
                "object_id",
                "number",
                "state",
                "created",
                "modified",
                "created_by_id",
            ),
        )
    if action == "compare":
        if other_id is not None:
            other = version_content(kind, other_id)
            if other.pk not in set(ids):
                msg = "Both contents must be versions of the same object and language."
                raise ValidationError(msg)
        else:
            # Compare with the published version, else the newest other version.
            reference = (
                siblings.exclude(pk=version.pk).filter(state="published").first()
                or siblings.exclude(pk=version.pk).order_by("-number").first()
            )
            if reference is None:
                msg = "There is no other version to compare with."
                raise ValidationError(msg)
            other = reference.content
        return compare(content, other, user)
    if action == "revert":
        if not version.check_revert.as_bool(user):
            msg = "Only archived or unpublished versions can be reverted."
            raise PermissionDenied(msg)
        if siblings.filter(state="draft").exists():
            msg = (
                "A draft already exists. Publish or discard it first "
                "(content_versions action='discard' on the draft id)."
            )
            raise ValidationError(msg)
        draft = version.copy(user).content
        audit(user, "versions.revert", version.pk)
        return content_info(draft)
    if action not in {"publish", "unpublish", "archive", "discard"}:
        msg = "Unsupported version operation."
        raise ValidationError(msg)
    check = getattr(version, f"check_{action}", None)
    if check is None or not check.as_bool(user):
        msg = f"Cannot {action} a version in state {version.state}."
        raise PermissionDenied(msg)
    if action == "discard":
        pk = version.pk
        version.delete()
        audit(user, "versions.discard", pk)
        return {"deleted_version": pk}
    getattr(version, action)(user)
    audit(user, f"versions.{action}", version.pk)
    return {**content_info(content), "version": version.pk, "state": version.state}


# ---------------------------------------------------------------------------
# Stories
# ---------------------------------------------------------------------------


@transaction.atomic
def stories(user, action, content_id=None, values=None, language="en", search=""):
    values = values or {}
    if "post_text" in values:
        values = {**values, "post_text": HTMLFormField().clean(values["post_text"])}
    if action == "list":
        permit(user, "djangocms_stories.view_post")
        queryset = PostContent.admin_manager.latest_content().filter(language=language)
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(slug__icontains=search),
            )
        return [content_info(item) for item in queryset.order_by("-pk")[:100]]
    allowed = {"title", "slug", "subtitle", "abstract", "post_text", "meta_description"}
    if action == "create":
        permit(user, "djangocms_stories.add_post")
        if "app_config_id" not in values or not values.get("title"):
            msg = "Story creation needs values.app_config_id and values.title."
            raise ValidationError(msg)
        post = Post.objects.create(
            author=user,
            app_config_id=values["app_config_id"],
            main_image_id=values.get("image_id"),
        )
        post.sites.add(settings.SITE_ID)
        content = PostContent.objects.with_user(user).create(
            post=post,
            language=language,
            **{k: v for k, v in values.items() if k in allowed},
        )
    else:
        original = version_content("story", content_id)
        content_permission(
            user,
            original,
            "view" if action == "get" else "delete" if action == "delete" else "change",
        )
        if action == "get":
            return content_info(original, detail=True)
        if action == "metadata":
            post = original.post
            fields = {
                "image_id": "main_image",
                "app_config_id": "app_config",
                "author_id": "author",
                "date_published": "date_published",
                "date_published_end": "date_published_end",
            }
            if set(values) - {*fields, "category_ids", "tags"}:
                msg = (
                    "Unsupported article metadata fields. Allowed: "
                    f"{', '.join([*fields, 'category_ids', 'tags'])}"
                )
                raise ValidationError(msg)
            for key, value in values.items():
                if key in fields:
                    field = Post._meta.get_field(fields[key])  # noqa: SLF001
                    setattr(post, field.attname, field.clean(value, post))
            post.full_clean()
            post.save()
            if "category_ids" in values:
                post.categories.set(values["category_ids"])
            if "tags" in values:
                post.tags.set(values["tags"])
            audit(user, "stories.metadata", post.pk)
            return content_info(original)
        if action == "delete":
            pk = original.post_id
            delete_versioned_grouper(user, original.post, PostContent)
            audit(user, "stories.delete", pk)
            return {"deleted_post": pk}
        if action == "translate":
            permit(user, "djangocms_stories.add_post")
            content = PostContent.objects.with_user(user).create(
                post=original.post,
                language=language,
                **{k: v for k, v in values.items() if k in allowed},
            )
        elif action == "update":
            if set(values) - allowed:
                names = ", ".join(sorted(allowed))
                msg = f"Unsupported article content fields. Allowed: {names}"
                raise ValidationError(msg)
            content = draft_for(user, original)
            for key, value in values.items():
                setattr(content, key, value)
            content.full_clean()
            content.save()
        else:
            msg = "Unsupported article operation."
            raise ValidationError(msg)
    audit(user, f"stories.{action}", content.pk)
    return content_info(content)
