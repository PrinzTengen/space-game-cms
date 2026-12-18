# ruff: noqa: C901, FBT001, FBT002, PLR0913, PLR0915, PLR0917
"""The management MCP server: OAuth-authenticated, stateless Streamable HTTP."""

from typing import Annotated
from typing import Any
from typing import Literal

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from oauth2_provider.models import Application
from pydantic import Field

from space_game.control import audit
from space_game.control import cms_services
from space_game.control import insight_services
from space_game.control import media_services
from space_game.control import services
from space_game.control.oauth import DjangoTokenVerifier

Kind = Literal["page", "story", "alias"]
ContentId = Annotated[
    int | None,
    Field(
        description=(
            "Content id (PageContent/PostContent/AliasContent) of one language "
            "version, as returned by site_overview or the *_read tools; not a "
            "page_id/post_id/alias_id."
        ),
    ),
]
Values = Annotated[
    dict[str, Any] | None,
    Field(description="Field values; partial edits keep every omitted field."),
]
Language = Annotated[str, Field(description="Language code: en or de.")]

INSTRUCTIONS = """\
Manage the Space Game website (django CMS 5) with the signed-in administrator's \
own permissions. Everything an admin can edit in the CMS is reachable here.

Start with site_overview: page tree with content ids per language, templates \
with their placeholder slots and rules, aliases (the site footer is the static \
alias "footer"), Stories configs and editable admin models.

Content model:
- Pages, Stories (news/devlog) and Aliases are versioned per language. You edit \
drafts; visitors see the published version. content_versions(action="draft") \
returns (or creates) the draft and its id. Always use the draft's id and the \
plugin IDs listed for that draft; published IDs are rejected.
- Plugins live in placeholder slots. Before adding, call \
plugins_read(action="types", kind, content_id, slot) for what the slot allows \
and plugins_read(action="schema", plugin_type) for its fields. Use \
plugins_write(action="tree") to build nested components (FAQ with items, \
footer slot with links, cards) in one atomic call, and action="copy" to reuse \
plugins, e.g. EN to DE.
- The page frame is fixed by the templates: the hero slot ("hero", on the \
contributor page "contributor_hero") runs full width under the header and is the \
only place for a hero; every other slot sits in one page container. Add no \
container or grid plugins just for width.
- Links in plugin values: {"internal_link": "cms.page:<page_id>"} or \
{"external_link": "https://..."}. Files/images: upload with media_upload, then \
pass the returned {"model","pk"} or pk.
- Check your work with content_preview (rendered text, headings, links, images) \
and content_versions(action="compare") before publishing.
- Live changes need the mcp:publish scope: publishing/unpublishing, page \
settings/move/set_home, deletions and story metadata.
- Other settings (cookie banner config, cookie groups and cookies as inlines, \
categories, sites, users, periodic tasks) use records_read/records_write; \
records_read(action="schema") lists fields and inlines. Translated models take \
a language.
- content_search finds text across pages, stories and aliases. audit_read is \
the site-wide audit trail: every change by anyone (admin, CMS editor, MCP, API, \
shell) with the person's name and field diffs, plus logins and denied MCP \
writes. Use it to answer "who changed X?" or "what did Y do today?".
Errors explain the allowed values; adjust the call instead of guessing.
"""

GUIDE = (
    INSTRUCTIONS
    + """
Typical recipes
1. Edit page text: site_overview -> content_versions(draft, page, id) -> \
plugins_read(list, draft_id) -> plugins_write(update, plugin_id, values) -> \
content_preview -> content_versions(publish).
2. Add a footer link: aliases_read(list) -> content id of alias "footer" in \
the language -> content_versions(draft, alias, id) -> plugins_read(list, \
kind=alias) -> plugins_write(add, kind=alias, slot="footer", \
plugin_type="TextLinkPlugin", parent_id=<footer slot plugin>, values={"name": \
"...", "link": {...}}) -> content_versions(publish, alias).
3. New page: pages_write(create, values={title, slug, template}) -> plugins -> \
pages_write(translate, language="de") -> plugins_write(copy, source={kind: \
"page", content_id: <en draft>, slot}) -> publish each language.
4. Cookie banner: records_read(list, "djangocms_cookie_love.cookieconsentconfig") \
and records_write(update, "djangocms_cookie_love.cookiegroup", id, values=\
{"inlines": {"cookie_items": [{"id": 3, "purpose": "..."}, {"name": "new", ...}]}}).
5. Roadmap (/roadmap/, one SpaceGameRoadmapPlugin per language): \
content_versions(draft, page, <roadmap content id>) -> plugins_read(list) \
shows the tree. Children: SpaceGameRoadmapCrewPlugin (crew card with \
SpaceGameCrewPlugin children: name, task, color), SpaceGameRoadmapTilePlugin \
(eyebrow, title, text, url optional, color, icon crew|board|git, funnel_from_crew, \
funnel_to_step=<step anchor>), SpaceGameRoadmapStepPlugin (phase, title, \
items one per line, state ""|now|done, color, anchor, more_text, more_url; \
numbered by position) and SpaceGameRoadmapInfoPlugin (title, text). Colours \
come from a fixed palette (plugins_read schema lists the choices). Change one \
step with plugins_write(update, plugin_id, values={"items": "a\\nb"}), add \
one with action="add" and parent_id=<roadmap plugin>, reorder with \
action="move". Do the same in the other language, then publish both.
6. Crews on the contributor page: SpaceGameCrewListPlugin with \
SpaceGameCrewPlugin children (same name/task/color as on the roadmap); team \
sections (records "team.section") carry the same colour in "color".
"""
)


def client_name(token):
    if token is None:
        return ""
    name = (
        Application.objects.filter(client_id=token.client_id)
        .values_list("name", flat=True)
        .first()
    )
    return f"MCP client: {name or token.client_id}"


def record_denied(token, function, args):
    user = get_user_model().objects.filter(pk=getattr(token, "subject", None)).first()
    area = function.__module__.rsplit(".", 1)[-1].removesuffix("_services")
    action = args[0] if args and isinstance(args[0], str) else ""
    with audit.scope(source="mcp", user=user, client=client_name(token)):
        audit.record(
            action="denied",
            tool=f"{area}.{function.__name__}.{action}".strip("."),
            target=", ".join(str(arg) for arg in args[1:3] if arg is not None),
        )


async def execute(function, *args, write=False, publish=False, **kwargs):
    token = get_access_token()

    @sync_to_async(thread_sensitive=True)
    @transaction.atomic
    def invoke():
        user = services.actor(
            token,
            "mcp:write" if write else "mcp:read",
        )
        if publish:
            services.actor(token, "mcp:publish")
        with audit.scope(source="mcp", user=user, client=client_name(token)):
            return services.plain(function(user, *args, **kwargs))

    try:
        return await invoke()
    except PermissionDenied as exc:
        if write:
            await sync_to_async(record_denied, thread_sensitive=True)(
                token,
                function,
                args,
            )
        raise ToolError("Permission denied: " + str(exc)) from None
    except ObjectDoesNotExist as exc:
        msg = f"Not found: {exc}. Look the id up with site_overview or a *_read tool."
        raise ToolError(msg) from None
    except (ValidationError, ValueError, KeyError, TypeError) as exc:
        raise ToolError(str(exc)) from None
    except OSError:
        msg = "The storage operation failed. Check the upload and try again."
        raise ToolError(msg) from None


def create_server():
    server = MCPServer(
        "Space Game Management",
        version="2.0.0",
        instructions=INSTRUCTIONS,
        token_verifier=DjangoTokenVerifier(),
        auth=AuthSettings(
            issuer_url=settings.MCP_BASE_URL,
            resource_server_url=settings.MCP_RESOURCE_URL,
            required_scopes=["mcp:read"],
            validate_token_resource=True,
        ),
    )
    read = ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        openWorldHint=False,
    )
    write = ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        openWorldHint=False,
    )

    # -- Orientation ---------------------------------------------------------

    @server.tool(annotations=read)
    async def whoami() -> dict:
        """Return the current Django admin identity and granted OAuth scopes."""
        token = get_access_token()
        if token is None:
            msg = "Authentication required."
            raise ToolError(msg)
        return await execute(
            lambda user: {
                "user_id": str(user.pk),
                "username": user.username,
                "superuser": user.is_superuser,
                "scopes": token.scopes,
            },
        )

    @server.tool(annotations=read)
    async def site_overview() -> dict:
        """Start here. One call returns the site's structure: page tree with the
        content id, title, state and URL of every language version, templates with
        their placeholder slots and plugin rules, aliases (incl. the "footer"
        static alias), Stories configs and latest articles, editable admin
        models and the recommended edit workflow.
        """
        return await execute(insight_services.site_overview)

    @server.tool(annotations=read)
    async def management_catalog() -> list:
        """List manageable Django admin models and their current CRUD permissions."""
        return await execute(services.catalog)

    @server.tool(annotations=read)
    async def content_search(
        query: Annotated[str, Field(description="Text to find, case-insensitive.")],
        kinds: Annotated[
            list[Kind] | None,
            Field(description="Limit to page, story and/or alias."),
        ] = None,
        language: Annotated[str | None, Field(description="en or de")] = None,
    ) -> dict:
        """Find text in page titles/SEO fields, plugin values, story texts and
        aliases (latest version each). Hits name kind, content_id, slot and
        plugin_id, ready for plugins_write.
        """
        return await execute(
            insight_services.search,
            query,
            kinds=kinds,
            language=language,
        )

    @server.tool(annotations=read)
    async def content_preview(
        kind: Kind,
        content_id: ContentId,
        output: Annotated[
            Literal["summary", "html"],
            Field(description="summary: text, headings, links, images per slot."),
        ] = "summary",
    ) -> dict:
        """Render a page, story or alias version (draft or published) server-side
        and return what visitors would see per placeholder, plus the admin
        preview_url for humans. Rendering errors are reported per slot.
        """
        return await execute(insight_services.preview, kind, content_id, output)

    @server.tool(annotations=read)
    async def audit_read(
        who: Annotated[
            str,
            Field(description="Name or username (substring) of the person."),
        ] = "",
        source: Annotated[
            Literal["", "admin", "mcp", "api", "web", "cli", "system"],
            Field(description="admin = Django admin and CMS editor; cli = shell."),
        ] = "",
        action: Annotated[
            Literal[
                "",
                "tool",
                "create",
                "update",
                "delete",
                "login",
                "logout",
                "login_failed",
                "denied",
            ],
            Field(description="tool = an MCP operation such as plugins.add."),
        ] = "",
        model: Annotated[
            str,
            Field(description="Model label or app prefix: 'cms.pagecontent', 'cms.'."),
        ] = "",
        tool: Annotated[str, Field(description="MCP tool prefix: 'plugins.'.")] = "",
        query: Annotated[
            str,
            Field(description="Text in the object name or target, e.g. a title."),
        ] = "",
        since: Annotated[str | None, Field(description="ISO 8601 datetime")] = None,
        until: Annotated[str | None, Field(description="ISO 8601 datetime")] = None,
        mine: bool = False,
        grouped: Annotated[
            bool,
            Field(
                description="True: one entry per request/MCP call with a summary "
                "and its changes. False: one row per event.",
            ),
        ] = True,
        limit: int = 30,
    ) -> list:
        """Site-wide audit trail: who did what, when, from where, newest first.

        Covers every model change by anyone (admin, CMS editor, MCP, REST API,
        shell/commands) with field diffs ([old, new]; secrets masked, long text
        truncated), many-to-many changes, logins, failed logins and denied MCP
        writes. Reads are not logged.
        """
        return await execute(
            insight_services.audit_log,
            who=who,
            source=source,
            action=action,
            model=model,
            tool=tool,
            query=query,
            since=since,
            until=until,
            mine=mine,
            grouped=grouped,
            limit=limit,
        )

    # -- Admin records -------------------------------------------------------

    @server.tool(annotations=read)
    async def records_read(
        model: Annotated[str, Field(description="app_label.model, see catalog.")],
        action: Literal["list", "get", "schema"] = "list",
        object_id: int | None = None,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        language: Annotated[
            str | None,
            Field(description="For translated models (categories): en or de."),
        ] = None,
    ) -> dict | list:
        """Read registered admin records or their form schema (fields and inline
        row schemas). get includes inline rows, e.g. the cookies of a cookie
        group. Sensitive auth models are excluded.
        """
        return await execute(
            services.records,
            action,
            model,
            object_id=object_id,
            search=search,
            limit=limit,
            offset=offset,
            language=language,
        )

    @server.tool(annotations=write)
    async def records_write(
        model: str,
        action: Literal["create", "update", "delete"],
        object_id: int | None = None,
        values: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    "Admin form values; partial updates keep omitted fields. "
                    'Inline rows go in values["inlines"][prefix] as a list: '
                    'rows with "id" edit (add "DELETE": true to remove), rows '
                    "without id are added; unmentioned rows stay."
                ),
            ),
        ] = None,
        language: Annotated[
            str | None,
            Field(description="Translation to write for translated models."),
        ] = None,
    ) -> dict:
        """Create, partially edit or delete an admin record using its native admin
        form, inlines and permissions. Example: records_write(model=
        "djangocms_cookie_love.cookiegroup", action="update", object_id=1,
        values={"inlines": {"cookie_items": [{"id": 4, "duration": "1 year"}]}}).
        """
        return await execute(
            services.records,
            action,
            model,
            object_id=object_id,
            values=values,
            language=language,
            write=True,
        )

    # -- Pages ---------------------------------------------------------------

    @server.tool(annotations=read)
    async def pages_read(
        action: Literal["list", "get"] = "list",
        content_id: ContentId = None,
        language: Language = "en",
    ) -> dict | list:
        """List page contents of one language, or get one with all page settings
        (slug, SEO, menu, redirect, reverse_id, apphook, home, languages).
        """
        return await execute(
            cms_services.pages,
            action,
            content_id=content_id,
            language=language,
        )

    @server.tool(annotations=write)
    async def pages_write(
        action: Literal[
            "create",
            "update",
            "translate",
            "settings",
            "move",
            "set_home",
            "duplicate",
            "delete",
        ],
        content_id: ContentId = None,
        values: Values = None,
        language: Language = "en",
        parent_id: Annotated[
            int | None,
            Field(
                description=(
                    "Page id (not content id) of the parent: for create, move "
                    "(empty = root level) and duplicate."
                ),
            ),
        ] = None,
        position: Annotated[
            int | None,
            Field(description="0-based index among the new siblings (move)."),
        ] = None,
    ) -> dict:
        """Manage pages with the native CMS forms.
        - create: values {title, slug?, template?, in_navigation?, + content fields}.
        - update (draft, per language): title, slug, template, page_title,
          menu_title, meta_description, overwrite_url, redirect, soft_root,
          limit_visibility_in_menu, xframe_options, in_navigation.
        - translate: new language draft (values: title, slug, ...).
        - settings (live, mcp:publish): login_required, reverse_id,
          navigation_extenders, application_urls (apphook), application_namespace,
          application_configs.
        - move (live, mcp:publish): parent_id + position; set_home (live).
        - duplicate: copies the page tree as drafts under parent_id.
        - delete (mcp:publish): removes the page, all languages and descendants.
        """
        return await execute(
            cms_services.pages,
            action,
            content_id=content_id,
            values=values,
            language=language,
            parent_id=parent_id,
            position=position,
            write=True,
            publish=action in {"delete", "settings", "move", "set_home"},
        )

    # -- Aliases -------------------------------------------------------------

    @server.tool(annotations=read)
    async def aliases_read(
        action: Literal["list", "get"] = "list",
        content_id: ContentId = None,
        alias_id: int | None = None,
    ) -> dict | list:
        """List aliases (reusable content and static aliases such as "footer") with
        the content id and state per language, or get one. Edit an alias's
        plugins with plugins_* and kind="alias".
        """
        return await execute(
            cms_services.aliases,
            action,
            content_id=content_id,
            alias_id=alias_id,
        )

    @server.tool(annotations=write)
    async def aliases_write(
        action: Literal["create", "translate", "update", "category", "delete"],
        content_id: ContentId = None,
        alias_id: int | None = None,
        values: Values = None,
        language: Language = "en",
    ) -> dict:
        """Create an alias (values: name, category_id?, static_code?), add a language
        (translate), rename a draft (update: name), change its category
        (category: category_id) or delete it (mcp:publish; only unused aliases
        unless superuser). Publish with content_versions(kind="alias").
        """
        return await execute(
            cms_services.aliases,
            action,
            content_id=content_id,
            alias_id=alias_id,
            values=values,
            language=language,
            write=True,
            publish=action == "delete",
        )

    # -- Plugins -------------------------------------------------------------

    @server.tool(annotations=read)
    async def plugins_read(
        action: Literal["types", "schema", "list"] = "types",
        kind: Kind = "page",
        content_id: ContentId = None,
        slot: Annotated[str | None, Field(description="Placeholder slot.")] = None,
        plugin_type: Annotated[
            str | None,
            Field(description="Plugin class name, e.g. SpaceGameFAQPlugin."),
        ] = None,
    ) -> dict | list:
        """- types: without content_id a compact list of all plugin types; with
          content_id (and slot) the slot rules (allowed root plugins, limits) and
          each allowed type with its child/parent types.
        - schema: form fields (type, required, choices, help) of plugin_type.
        - list: plugins of a content per slot as a nested tree with IDs/values.
        """
        return await execute(
            cms_services.plugins,
            action,
            content_id=content_id,
            slot=slot,
            plugin_type=plugin_type,
            kind=kind,
        )

    @server.tool(annotations=write)
    async def plugins_write(
        action: Literal["add", "update", "delete", "move", "tree", "copy"],
        content_id: ContentId,
        slot: str,
        kind: Kind = "page",
        plugin_type: str | None = None,
        plugin_id: int | None = None,
        parent_id: Annotated[
            int | None,
            Field(description="Parent plugin id (add/tree/copy target, move)."),
        ] = None,
        values: Values = None,
        position: Annotated[
            int | None,
            Field(description="move: 1-based placeholder-wide target position."),
        ] = None,
        tree: Annotated[
            list[dict[str, Any]] | None,
            Field(
                description=(
                    'tree: [{"plugin_type": "...", "values": {...}, "children": '
                    "[...]}] created depth-first under parent_id or at the root."
                ),
            ),
        ] = None,
        source: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    'copy: {"kind": "page", "content_id": 1, "slot": "content", '
                    '"plugin_id": optional} - a plugin with its children or a '
                    "whole slot, from any version/language."
                ),
            ),
        ] = None,
    ) -> dict:
        """Change plugins on a draft (page, story or alias). values follow
        plugins_read(action="schema"); updates are partial. Example tree:
        [{"plugin_type": "SpaceGameFAQPlugin", "values": {"title": "FAQ"},
          "children": [{"plugin_type": "SpaceGameFAQItemPlugin",
                        "values": {"question": "?", "answer": "!"}}]}]
        """
        return await execute(
            cms_services.plugins,
            action,
            content_id=content_id,
            slot=slot,
            plugin_type=plugin_type,
            plugin_id=plugin_id,
            parent_id=parent_id,
            values=values,
            position=position,
            kind=kind,
            tree=tree,
            source=source,
            write=True,
        )

    @server.tool(annotations=write)
    async def content_versions(
        action: Literal[
            "list",
            "draft",
            "compare",
            "publish",
            "unpublish",
            "archive",
            "discard",
            "revert",
        ],
        kind: Kind,
        content_id: ContentId,
        other_id: Annotated[
            int | None,
            Field(description="compare: other content id (default: published)."),
        ] = None,
    ) -> dict | list:
        """Manage versions of a page, story or alias language version.
        draft returns the editable draft (creating it from the published one);
        compare lists changed fields and placeholder outlines; revert makes an
        archived/unpublished version the new draft. publish/unpublish need the
        mcp:publish scope.
        """
        return await execute(
            cms_services.versions,
            action,
            kind,
            content_id,
            other_id=other_id,
            write=action not in {"list", "compare"},
            publish=action in {"publish", "unpublish"},
        )

    @server.tool(annotations=write)
    async def content_transfer(
        action: Literal["export", "import"],
        kind: Kind,
        content_id: ContentId,
        slot: str | None = None,
        plugin_id: int | None = None,
        parent_id: int | None = None,
        data: Annotated[
            dict[str, Any] | None,
            Field(
                description="import: an export result (slot+plugins or placeholders).",
            ),
        ] = None,
    ) -> dict:
        """Export a content's plugins (all slots, one slot or one plugin subtree) as
        djangocms-transfer JSON, or import such JSON into a draft (backups,
        moving content between pages or instances).
        """
        return await execute(
            insight_services.transfer,
            action,
            kind,
            content_id,
            slot=slot,
            plugin_id=plugin_id,
            parent_id=parent_id,
            data=data,
            write=action == "import",
        )

    # -- Stories -------------------------------------------------------------

    @server.tool(annotations=read)
    async def stories_read(
        action: Literal["list", "get"] = "list",
        content_id: ContentId = None,
        language: Language = "en",
        search: str = "",
    ) -> dict | list:
        """Read News/Devlog article content and version states."""
        return await execute(
            cms_services.stories,
            action,
            content_id=content_id,
            language=language,
            search=search,
        )

    @server.tool(annotations=write)
    async def stories_write(
        action: Literal["create", "update", "translate", "delete", "metadata"],
        content_id: ContentId = None,
        values: Values = None,
        language: Language = "en",
    ) -> dict:
        """Manage draft articles. create needs app_config_id and title (slug,
        subtitle, abstract, post_text HTML, meta_description optional). Delete
        removes all translations. metadata (image_id, category_ids, tags,
        author_id, app_config_id, date_published, date_published_end) is shared
        across versions and takes effect immediately; it requires mcp:publish.
        """
        return await execute(
            cms_services.stories,
            action,
            content_id=content_id,
            values=values,
            language=language,
            write=True,
            publish=action in {"delete", "metadata"},
        )

    # -- Media ---------------------------------------------------------------

    @server.tool(annotations=read)
    async def media_read(
        action: Literal["list", "get"] = "list",
        file_id: int | None = None,
        folder_id: int | None = None,
        limit: int = 50,
    ) -> dict | list:
        """Read permitted django-filer files and images."""
        return await execute(
            media_services.media,
            action,
            file_id=file_id,
            folder_id=folder_id,
            limit=limit,
        )

    @server.tool(annotations=write)
    async def media_write(
        action: Literal["update", "delete"],
        file_id: int,
        values: dict | None = None,
    ) -> dict:
        """Edit file metadata or delete a file from django-filer. Deleting can break
        existing page references.
        """
        return await execute(
            media_services.media,
            action,
            file_id=file_id,
            values=values,
            write=True,
        )

    @server.tool(annotations=write)
    async def media_upload(
        action: Literal["begin", "chunk", "finish", "abort", "list", "status"],
        upload_id: str | None = None,
        filename: str | None = None,
        size: int | None = None,
        kind: Literal["file", "image"] = "file",
        chunk: str | None = None,
        offset: int | None = None,
        sha256: str = "",
        folder_id: int | None = None,
    ) -> dict:
        """Upload images/files: begin declares size; send base64 chunks of at most 1
        MiB with exact offset; finish validates and creates a public Filer asset.
        The returned reference attaches to frontend plugin fields such as image or
        launcher_file.
        """
        return await execute(
            media_services.uploads,
            action,
            upload_id=upload_id,
            filename=filename,
            size=size,
            kind=kind,
            chunk=chunk,
            offset=offset,
            sha256=sha256,
            folder_id=folder_id,
            write=action not in {"list", "status"},
        )

    # -- Resources and prompts ----------------------------------------------

    @server.resource(
        "cms://guide",
        name="guide",
        description="How to manage the site through this server, with recipes.",
        mime_type="text/markdown",
    )
    async def guide() -> str:
        return GUIDE

    @server.resource(
        "cms://templates",
        name="templates",
        description="Page templates with their placeholder slots and plugin rules.",
        mime_type="application/json",
    )
    async def templates() -> list:
        return await execute(
            lambda _user: [
                {
                    "template": template,
                    "name": str(name),
                    "slots": insight_services.template_slots(template),
                }
                for template, name in settings.CMS_TEMPLATES
            ],
        )

    @server.prompt(title="Edit a page")
    def edit_page(page: str, change: str) -> str:
        """Change content on a page and verify it before publishing."""
        return (
            f"Change the page '{page}' of the Space Game website: {change}\n"
            "Use site_overview to find the page content ids (EN and DE), create "
            "drafts with content_versions(action='draft'), inspect them with "
            "plugins_read(action='list'), apply the change with plugins_write or "
            "pages_write, keep both languages consistent, check the result with "
            "content_preview and content_versions(action='compare'), then show me "
            "a summary and ask before publishing."
        )

    @server.prompt(title="Change the footer")
    def edit_footer(change: str) -> str:
        """Edit the site footer (static alias "footer") in both languages."""
        return (
            f"Change the website footer: {change}\n"
            "The footer is the static alias 'footer' (aliases_read). For EN and "
            "DE: content_versions(action='draft', kind='alias'), "
            "plugins_read(action='list', kind='alias'), edit the footer slots "
            "(pages, community, legal) and their TextLinkPlugin links with "
            "plugins_write(kind='alias', slot='footer'), preview with "
            "content_preview(kind='alias'), then ask before publishing."
        )

    @server.prompt(title="Update the roadmap")
    def edit_roadmap(change: str) -> str:
        """Change steps, tiles, crews or info cards on /roadmap/ in EN and DE."""
        return (
            f"Update the Space Game roadmap: {change}\n"
            "Read recipe 5 in the cms://guide resource. Find the roadmap page in "
            "site_overview, create drafts for EN and DE, inspect the "
            "SpaceGameRoadmapPlugin tree with plugins_read(action='list'), change "
            "only the affected children with plugins_write (update/add/move/"
            "delete), keep both languages in step (same order, colours and "
            "states), update the footnote date, preview with content_preview, "
            "then show me a summary and ask before publishing."
        )

    @server.prompt(title="Write a story")
    def write_story(topic: str) -> str:
        """Draft a News/Devlog article in English and German."""
        return (
            f"Write a Space Game news/devlog article about: {topic}\n"
            "Get the Stories app_config_id from site_overview, create the English "
            "draft with stories_write(action='create'), add the German translation "
            "with action='translate', set tags/categories/image via "
            "action='metadata' only after I confirm, preview with "
            "content_preview(kind='story') and ask before publishing."
        )

    return server
