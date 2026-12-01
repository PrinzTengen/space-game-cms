"""Coded errors of the team API with German and English messages.

Every error the bot can receive has a stable ``code`` and ready-to-show
``message_de`` / ``message_en``. Link errors come from ``links.MESSAGES``.
"""

from django.core.exceptions import ValidationError

from space_game.team import links

MESSAGES = {
    "required": ("„{field}“ fehlt.", "“{field}” is missing."),
    "too_long": (
        "„{field}“ ist länger als {max} Zeichen.",
        "“{field}” is longer than {max} characters.",
    ),
    "invalid_value": (
        "„{field}“ hat einen ungültigen Wert.",
        "“{field}” has an invalid value.",
    ),
    "invalid_type": (
        "„{field}“ muss {expected} sein.",
        "“{field}” must be {expected}.",
    ),
    "unknown_fields": (
        "Unbekannte Felder: {fields}.",
        "Unknown fields: {fields}.",
    ),
    "not_found": ("{what} wurde nicht gefunden.", "{what} was not found."),
    "profile_not_found": (
        "Du hast noch kein Profil. Lege zuerst eins an.",
        "You have no profile yet. Create one first.",
    ),
    "section_not_found": (
        "Die Sektion „{key}“ gibt es nicht.",
        "There is no section “{key}”.",
    ),
    "role_not_found": (
        "Die Rolle „{key}“ gibt es in „{section}“ nicht.",
        "There is no role “{key}” in “{section}”.",
    ),
    "key_taken": (
        "Der Schlüssel „{key}“ ist schon vergeben.",
        "The key “{key}” is already taken.",
    ),
    "discord_id_taken": (
        "Für diese Discord-ID gibt es schon ein Profil.",
        "There already is a profile for this Discord ID.",
    ),
    "default_section": (
        "Die Standard-Sektion kann nicht gelöscht werden.",
        "The default section cannot be deleted.",
    ),
    "invalid_order": (
        "Die Reihenfolge muss jede Sektion genau einmal enthalten.",
        "The order must contain every section exactly once.",
    ),
    "duplicate_section": (
        "Die Sektion „{key}“ ist doppelt angegeben.",
        "Section “{key}” is listed twice.",
    ),
    "image_missing": (
        "Bitte hänge ein Bild an (Feld „image“).",
        "Please attach an image (field “image”).",
    ),
    "image_too_large": (
        "Das Bild ist größer als {max} MB.",
        "The image is larger than {max} MB.",
    ),
    "image_format": (
        "Erlaubt sind nur {allowed}.",
        "Only {allowed} are allowed.",
    ),
    "image_invalid": (
        "Die Datei ist kein lesbares Bild.",
        "The file is not a readable image.",
    ),
    "image_dimensions": (
        "Das Bild muss zwischen {min} und {max} Pixel groß sein.",
        "The image must be between {min} and {max} pixels.",
    ),
    "image_source": (
        "„source“ muss „upload“ oder „discord“ sein.",
        "“source” must be “upload” or “discord”.",
    ),
    "discord_user_missing": (
        "Der Bot muss X-Discord-User-Id und X-Discord-User-Name senden.",
        "The bot must send X-Discord-User-Id and X-Discord-User-Name.",
    ),
    "discord_user_invalid": (
        "X-Discord-User-Id ist keine gültige Discord-ID.",
        "X-Discord-User-Id is not a valid Discord ID.",
    ),
    "precondition_failed": (
        "Das wurde inzwischen geändert. Bitte neu laden.",
        "This was changed in the meantime. Please reload.",
    ),
    "unauthorized": (
        "Fehlender oder ungültiger API-Key.",
        "Missing or invalid API key.",
    ),
    "forbidden": (
        "Dieser API-Key darf das nicht (Scope {scope}).",
        "This API key may not do that (scope {scope}).",
    ),
    "rate_limited": (
        "Zu viele Anfragen. Bitte in {seconds} Sekunden erneut versuchen.",
        "Too many requests. Please try again in {seconds} seconds.",
    ),
    "bad_request": (
        "Die Anfrage ist fehlerhaft: {detail}",
        "The request is malformed: {detail}",
    ),
    "method_not_allowed": (
        "Diese Methode ist hier nicht erlaubt.",
        "This method is not allowed here.",
    ),
    "unsupported_media_type": (
        "Dieses Format wird nicht unterstützt.",
        "This content type is not supported.",
    ),
    "too_many_responsibilities": (
        "Wähle höchstens {max} Zuständigkeiten.",
        "Choose at most {max} responsibilities.",
    ),
    "responsibility_not_found": (
        "Die Zuständigkeit „{key}“ gibt es nicht.",
        "There is no responsibility “{key}”.",
    ),
    "nothing_to_review": (
        "Für dieses Profil wartet gerade nichts auf Freigabe.",
        "Nothing is waiting for review on this profile.",
    ),
    "https_required": (
        "Die Bot-API ist nur über HTTPS erreichbar.",
        "The bot API only accepts HTTPS.",
    ),
    "too_large": (
        "Die Anfrage ist größer als {max} MB.",
        "The request is larger than {max} MB.",
    ),
    "invalid_status": (
        "Das geht im Status „{status}“ nicht.",
        "Not possible in status “{status}”.",
    ),
}

# German messages for Django's own validation codes (model full_clean).
DJANGO_CODES = {
    "max_length": "Höchstens {limit_value} Zeichen erlaubt.",
    "min_length": "Mindestens {limit_value} Zeichen nötig.",
    "required": "Pflichtfeld.",
    "blank": "Darf nicht leer sein.",
    "null": "Darf nicht leer sein.",
    "invalid": "Ungültiger Wert.",
    "invalid_choice": "Ungültige Auswahl.",
    "unique": "Dieser Wert ist schon vergeben.",
    "max_value": "Höchstens {limit_value}.",
    "min_value": "Mindestens {limit_value}.",
}


def team_error(code, field=None, **params):
    """A ValidationError with code, field and German/English messages."""
    if code in MESSAGES:
        # {field} in a message names the field; field_name overrides the label
        # when the error belongs to a list item such as "memberships[0]".
        params = {"field": params.pop("field_name", None) or field or "", **params}
        de, en = MESSAGES[code]
        error = ValidationError(en.format(**params), code=code, params=params)
        error.message_de = de.format(**params)
        error.message_en = en.format(**params)
    else:
        error = links.link_error(code, **params)
    error.field = field
    return error


def merged(errors):
    """One ValidationError from several, keeping each error's field."""
    by_field = {}
    for error in errors:
        if hasattr(error, "error_dict"):
            for name, items in error.error_dict.items():
                by_field.setdefault(name, []).extend(items)
            continue
        for item in error.error_list:
            by_field.setdefault(getattr(item, "field", None) or "__all__", []).append(
                item,
            )
    return ValidationError(by_field)


def entries(error, field=None):
    """Flatten a Django ValidationError into API error dicts."""
    if hasattr(error, "error_dict"):
        result = []
        for name, items in error.error_dict.items():
            for item in items:
                result.extend(entries(item, None if name == "__all__" else name))
        return result
    result = []
    for item in error.error_list:
        code = item.code or "invalid"
        english = next(iter(item))
        german = getattr(item, "message_de", None)
        if german is None:
            template = DJANGO_CODES.get(code)
            try:
                german = template.format(**(item.params or {})) if template else english
            except KeyError, IndexError:
                german = english
        result.append(
            {
                "code": code,
                "field": getattr(item, "field", None) or field,
                "message_de": german,
                "message_en": getattr(item, "message_en", None) or english,
            },
        )
    return result
