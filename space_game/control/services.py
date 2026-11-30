# ruff: noqa: C901, PLR0912, PLR0913, PLR0915, PLR0917
"""Permission-checked management primitives shared by the MCP tools and tests."""

import json
from contextlib import nullcontext

from cms.models import CMSPlugin
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Model
from django.db.models import QuerySet
from django.http import QueryDict
from django.test.client import RequestFactory
from django.utils import translation
from django.utils.html import strip_tags

from space_game.control import audit as audit_trail

BLOCKED_APPS = {
    "account",
    "socialaccount",
    "mfa",
    "sessions",
    "authtoken",
    "oauth2_provider",
    "contenttypes",
    "admin",
    "control",
    "cms",
    "djangocms_versioning",
    "filer",
}
SECRET_FIELDS = {"password", "secret", "token", "key", "data", "client_secret", "sha1"}


def actor(token, scope="mcp:read"):
    if token is None or scope not in token.scopes:
        msg = "Missing management scope."
        raise PermissionDenied(msg)
    user = get_user_model().objects.get(pk=token.subject)
    if not user.is_active or not user.is_staff:
        raise PermissionDenied
    return user


def request_for(user, path="/mcp", data=None, method="get"):
    """A request as the admin would see it, for native admin forms and views."""
    factory = RequestFactory()
    if method == "post":
        request = factory.post(path, data or {})
    else:
        request = factory.get(path, data or {})
    request.user = user
    request.session = {}
    request._messages = FallbackStorage(request)  # noqa: SLF001
    return request


def audit(user, tool, target):
    """Record the high-level MCP operation; model changes are logged separately."""
    audit_trail.record(action="tool", user=user, tool=tool, target=target)


def plain(value):
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def schema(form):
    result = {}
    for name, field in form.base_fields.items():
        result[name] = {
            "label": str(field.label or name),
            "required": field.required,
            "type": field.__class__.__name__,
            "help": strip_tags(str(field.help_text)),
            "write_only": isinstance(field.widget, forms.PasswordInput),
        }
        if isinstance(field, forms.ChoiceField) and not isinstance(
            field,
            forms.ModelChoiceField,
        ):
            result[name]["choices"] = [
                (str(key), str(label)) for key, label in list(field.choices)[:100]
            ]
    return result


def form_data(values, form_class=None):
    data = QueryDict(mutable=True)
    for name, raw_value in values.items():
        value = raw_value
        field = form_class.base_fields.get(name) if form_class else None
        if field and isinstance(field.widget, forms.MultiWidget):
            parts = field.prepare_value(value)
            if not isinstance(parts, (list, tuple)):
                parts = field.widget.decompress(parts)
            for index, part in enumerate(parts):
                data[f"{name}_{index}"] = "" if part is None else str(part)
            continue
        if isinstance(value, Model):
            value = value.pk
        if isinstance(value, QuerySet):
            value = list(value.values_list("pk", flat=True))
        if isinstance(value, dict) and set(value) == {"model", "pk"}:
            value = value["pk"]
        if isinstance(value, (list, tuple)):
            data.setlist(
                name,
                [str(item.pk if isinstance(item, Model) else item) for item in value],
            )
        elif isinstance(value, dict):
            data[name] = json.dumps(value)
        elif isinstance(value, bool):
            data[name] = "on" if value else ""
        elif value is not None:
            data[name] = str(value)
    return data


def clean_form(form):
    if not form.is_valid():
        raise ValidationError(form.errors.as_json())
    return form


def translated_fields(obj):
    meta = getattr(obj, "_parler_meta", None)
    return list(meta.get_translated_fields()) if meta else []


def serialize(obj):
    fields = {}
    for field in obj._meta.concrete_fields:  # noqa: SLF001
        if field.name in SECRET_FIELDS or not field.editable:
            continue
        value = getattr(obj, field.attname)
        fields[field.name] = plain(value)
    for field in obj._meta.many_to_many:  # noqa: SLF001
        fields[field.name] = list(getattr(obj, field.name).values_list("pk", flat=True))
    result = {"id": obj.pk, "label": str(obj), "fields": fields}
    if translated := translated_fields(obj):
        for name in translated:
            fields[name] = plain(obj.safe_translation_getter(name))
        result["language"] = obj.get_current_language()
        result["languages"] = list(obj.get_available_languages())
    return result


def current_values(form):
    """The values an unbound form shows, including field-level initials."""
    return {name: form[name].initial for name in form.fields}


def inline_prefixes(modeladmin, request, obj):
    """Yield (prefix, FormSet, inline) like ModelAdmin._create_formsets."""
    counts = {}
    for formset_class, inline in modeladmin.get_formsets_with_inlines(request, obj):
        prefix = formset_class.get_default_prefix()
        counts[prefix] = counts.get(prefix, 0) + 1
        if counts[prefix] != 1 or not prefix:
            prefix = f"{prefix}-{counts[prefix]}"
        yield prefix, formset_class, inline


def inline_schema(modeladmin, request, obj):
    return {
        prefix: {
            "model": formset_class.model._meta.label_lower,  # noqa: SLF001
            "fields": schema(formset_class.form),
            "can_delete": formset_class.can_delete,
            "editable": inline.has_change_permission(request, obj)
            or inline.has_add_permission(request, obj),
        }
        for prefix, formset_class, inline in inline_prefixes(modeladmin, request, obj)
    }


def inline_rows(modeladmin, request, obj):
    rows = {}
    for prefix, formset_class, inline in inline_prefixes(modeladmin, request, obj):
        formset = formset_class(
            instance=obj,
            prefix=prefix,
            queryset=inline.get_queryset(request),
        )
        rows[prefix] = [serialize(item) for item in formset.get_queryset()]
    return rows


def _inline_entries(prefix, current, rows):
    by_id = {str(row["id"]): row for row in rows if row.get("id") is not None}
    existing = {str(form.instance.pk): form for form in current.initial_forms}
    if unknown := set(by_id) - set(existing):
        msg = f"Unknown {prefix} row ids: {', '.join(sorted(unknown))}"
        raise ValidationError(msg)
    allowed = set(current.form.base_fields) | {"id", "DELETE"}
    for row in rows:
        if extra := set(row) - allowed:
            msg = (
                f"Unknown {prefix} fields: {', '.join(sorted(extra))}. "
                f"Allowed: {', '.join(sorted(allowed))}"
            )
            raise ValidationError(msg)
    entries = []
    for pk, form in existing.items():
        row = by_id.get(pk, {})
        values = {k: v for k, v in current_values(form).items() if k != "DELETE"}
        values.update({k: v for k, v in row.items() if k not in {"id", "DELETE"}})
        values["id"] = form.instance.pk
        if row.get("DELETE"):
            values["DELETE"] = True
        entries.append(values)
    entries.extend(
        {k: v for k, v in row.items() if k != "DELETE"}
        for row in rows
        if row.get("id") is None
    )
    return entries, len(existing)


def build_formsets(modeladmin, request, instance, obj, inline_values):
    """Bound inline formsets for a partial edit.

    ``inline_values`` maps an inline prefix to rows. A row with ``id`` edits that
    row (``"DELETE": true`` removes it), a row without ``id`` adds one. Existing
    rows that are not mentioned stay unchanged.
    """
    if not isinstance(inline_values, dict):
        msg = "inlines must map an inline prefix to a list of rows."
        raise ValidationError(msg)
    formsets = []
    known = set()
    for prefix, formset_class, inline in inline_prefixes(modeladmin, request, obj):
        known.add(prefix)
        rows = inline_values.get(prefix)
        if rows is None:
            continue
        if not (
            inline.has_change_permission(request, obj)
            or inline.has_add_permission(request, obj)
        ):
            msg = f"No permission to edit the {prefix} inline."
            raise PermissionDenied(msg)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            msg = f"inlines.{prefix} must be a list of row objects."
            raise ValidationError(msg)
        queryset = inline.get_queryset(request)
        current = formset_class(instance=instance, prefix=prefix, queryset=queryset)
        entries, initial_count = _inline_entries(prefix, current, rows)
        data = QueryDict(mutable=True)
        for index, values in enumerate(entries):
            for key, items in form_data(values, current.form).lists():
                data.setlist(f"{prefix}-{index}-{key}", items)
        data[f"{prefix}-TOTAL_FORMS"] = str(len(entries))
        data[f"{prefix}-INITIAL_FORMS"] = str(initial_count)
        data[f"{prefix}-MIN_NUM_FORMS"] = "0"
        data[f"{prefix}-MAX_NUM_FORMS"] = "1000"
        formsets.append(
            formset_class(
                data=data,
                files={},
                instance=instance,
                prefix=prefix,
                queryset=queryset,
            ),
        )
    if unknown := set(inline_values) - known:
        msg = (
            f"Unknown inlines: {', '.join(sorted(unknown))}. "
            f"Available: {', '.join(sorted(known)) or 'none'}."
        )
        raise ValidationError(msg)
    errors = {}
    for formset in formsets:
        if not formset.is_valid():
            errors[formset.prefix] = {
                "rows": [dict(form.errors) for form in formset.forms],
                "non_form": list(formset.non_form_errors()),
            }
    if errors:
        raise ValidationError(json.dumps(errors, cls=DjangoJSONEncoder))
    return formsets


def model_admin(label):
    for model, modeladmin in admin.site._registry.items():  # noqa: SLF001
        if model._meta.label_lower == label.lower():  # noqa: SLF001
            if (
                (
                    model._meta.app_label in BLOCKED_APPS  # noqa: SLF001
                    and label.lower() != "filer.folder"
                )
                or issubclass(model, CMSPlugin)
                or label.lower()
                in {"djangocms_stories.post", "djangocms_stories.postcontent"}
            ):
                break
            return model, modeladmin
    msg = "Use the dedicated CMS, Stories, media or version tools for this model."
    raise PermissionDenied(msg)


def catalog(user):
    request = request_for(user)
    result = []
    for model, modeladmin in admin.site._registry.items():  # noqa: SLF001
        label = model._meta.label_lower  # noqa: SLF001
        try:
            model_admin(label)
        except PermissionDenied:
            continue
        if any(modeladmin.get_model_perms(request).values()):
            result.append(
                {
                    "model": label,
                    "name": str(model._meta.verbose_name_plural),  # noqa: SLF001
                    "add": modeladmin.has_add_permission(request),
                    "change": modeladmin.has_change_permission(request),
                    "delete": modeladmin.has_delete_permission(request),
                },
            )
    return result


def records(
    user,
    action,
    model,
    object_id=None,
    values=None,
    search="",
    limit=50,
    offset=0,
    language=None,
):
    model_class, modeladmin = model_admin(model)
    if language and language not in dict(settings.LANGUAGES):
        msg = f"Unknown language: {language}"
        raise ValidationError(msg)
    with translation.override(language) if language else nullcontext():
        return _records(
            user,
            action,
            model,
            model_class,
            modeladmin,
            object_id,
            values,
            search,
            limit,
            offset,
            language,
        )


def _records(
    user,
    action,
    model,
    model_class,
    modeladmin,
    object_id,
    values,
    search,
    limit,
    offset,
    language,
):
    request = request_for(user, data={"language": language} if language else None)
    queryset = modeladmin.get_queryset(request)
    obj = queryset.get(pk=object_id) if object_id is not None else None
    if obj is not None and language and translated_fields(obj):
        obj.set_current_language(language)
    if (
        model_class is get_user_model()
        and action not in {"list", "get", "schema"}
        and not user.is_superuser
    ):
        msg = "User management requires a superuser."
        raise PermissionDenied(msg)
    if action in {"list", "get", "schema"}:
        if not modeladmin.has_view_permission(request, obj):
            raise PermissionDenied
        if action == "schema":
            form_class = modeladmin.get_form(request, obj, change=obj is not None)
            result = {
                "fields": schema(form_class),
                "inlines": inline_schema(modeladmin, request, obj),
            }
            if translated := translated_fields(model_class()):
                result["translated_fields"] = translated
                result["languages"] = [code for code, _ in settings.LANGUAGES]
            return result
        if action == "get":
            if obj is None:
                msg = "object_id is required for get."
                raise ValidationError(msg)
            return {**serialize(obj), "inlines": inline_rows(modeladmin, request, obj)}
        queryset, _ = modeladmin.get_search_results(request, queryset, search)
        return {
            "count": queryset.count(),
            "results": [
                serialize(item)
                for item in queryset.order_by("pk")[
                    max(0, offset) : max(0, offset) + min(max(limit, 1), 100)
                ]
            ],
        }
    if action == "delete":
        if obj is None or not modeladmin.has_delete_permission(request, obj):
            raise PermissionDenied
        _, _, required, protected = modeladmin.get_deleted_objects([obj], request)
        if required or protected:
            msg = "Related objects prevent deletion."
            raise PermissionDenied(msg)
        target = f"{model}:{obj.pk}"
        modeladmin.log_deletions(request, [obj])
        modeladmin.delete_model(request, obj)
        audit(user, "records.delete", target)
        return {"deleted": target}
    if action not in {"create", "update"}:
        msg = "Unsupported operation."
        raise ValidationError(msg)
    if action == "create" and not modeladmin.has_add_permission(request):
        raise PermissionDenied
    if action == "update" and (
        obj is None or not modeladmin.has_change_permission(request, obj)
    ):
        raise PermissionDenied
    values = dict(values or {})
    inline_values = values.pop("inlines", None)
    form_class = modeladmin.get_form(request, obj, change=obj is not None)
    # Preserve fields omitted by a partial edit, including many-to-many choices.
    initial = current_values(form_class(instance=obj)) if obj is not None else {}
    data = {**initial, **values}
    for name in values:
        if name not in form_class.base_fields:
            msg = (
                f"Field is not editable: {name}. Editable fields: "
                f"{', '.join(form_class.base_fields)}"
            )
            raise ValidationError(msg)
    form = clean_form(form_class(data=form_data(data, form_class), instance=obj))
    saved = modeladmin.save_form(request, form, change=obj is not None)
    formsets = (
        build_formsets(modeladmin, request, saved, obj, inline_values)
        if inline_values is not None
        else []
    )
    modeladmin.save_model(request, saved, form, change=obj is not None)
    modeladmin.save_related(request, form, formsets, change=obj is not None)
    if obj is None:
        modeladmin.log_addition(request, saved, "Created via MCP")
    else:
        modeladmin.log_change(request, saved, "Updated via MCP")
    audit(user, f"records.{action}", f"{model}:{saved.pk}")
    return {**serialize(saved), "inlines": inline_rows(modeladmin, request, saved)}
