"""Image uploads of the team API: checked, cleaned and stored as WebP.

The server never downloads images from URLs. The bot sends the bytes, also
for Discord avatars. Pillow decodes every upload; the stored copy is a fresh
WebP without metadata (EXIF, GPS), so nothing of the original file survives.
"""

# ruff: noqa: EM101 - team_error() takes a message code, not a message

import io
import uuid

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify
from filer.models import Folder
from filer.models import Image
from PIL import Image as PILImage
from PIL import ImageOps
from PIL import UnidentifiedImageError

from space_game.team.errors import team_error

MAX_BYTES = 5 * 1024 * 1024
FORMATS = {"PNG": "PNG", "JPEG": "JPEG", "WEBP": "WebP"}
MIN_SIDE = 64
MAX_SIDE = 6000
PORTRAIT_SIZE = 512
HERO_MAX = 1920
QUALITY = 85
FOLDER = "Team"


def limits():
    return {
        "max_bytes": MAX_BYTES,
        "formats": sorted(FORMATS),
        "content_types": ["image/png", "image/jpeg", "image/webp"],
        "min_side": MIN_SIDE,
        "max_side": MAX_SIDE,
        "portrait_size": PORTRAIT_SIZE,
        "hero_max_side": HERO_MAX,
    }


def _open(upload):
    if upload is None:
        raise team_error("image_missing", field="image")
    if upload.size > MAX_BYTES:
        raise team_error("image_too_large", field="image", max=MAX_BYTES // 2**20)
    data = upload.read()
    try:
        with PILImage.open(io.BytesIO(data)) as probe:
            kind = probe.format
            width, height = probe.size
            probe.verify()
    except UnidentifiedImageError, OSError, SyntaxError, ValueError:
        raise team_error("image_invalid", field="image") from None
    except PILImage.DecompressionBombError:
        raise team_error(
            "image_dimensions",
            field="image",
            min=MIN_SIDE,
            max=MAX_SIDE,
        ) from None
    if kind not in FORMATS:
        raise team_error(
            "image_format",
            field="image",
            allowed=", ".join(FORMATS.values()),
        )
    if min(width, height) < MIN_SIDE or max(width, height) > MAX_SIDE:
        raise team_error("image_dimensions", field="image", min=MIN_SIDE, max=MAX_SIDE)
    try:
        image = PILImage.open(io.BytesIO(data))
        image.load()
    except OSError, ValueError:
        raise team_error("image_invalid", field="image") from None
    image = ImageOps.exif_transpose(image)
    has_alpha = image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info
    return image.convert("RGBA" if has_alpha else "RGB")


def portrait(upload):
    """Square, centred, PORTRAIT_SIZE px."""
    return ImageOps.fit(
        _open(upload),
        (PORTRAIT_SIZE, PORTRAIT_SIZE),
        method=PILImage.Resampling.LANCZOS,
    )


def hero(upload):
    image = _open(upload)
    image.thumbnail((HERO_MAX, HERO_MAX), PILImage.Resampling.LANCZOS)
    return image


def team_folder():
    folder = Folder.objects.filter(name=FOLDER, parent=None).first()
    return folder or Folder.objects.create(name=FOLDER)


def store(image, name, alt=""):
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=QUALITY, method=6)
    filename = f"{slugify(name)[:60] or 'team'}-{uuid.uuid4().hex[:8]}.webp"
    return Image.objects.create(
        file=ContentFile(buffer.getvalue(), name=filename),
        folder=team_folder(),
        original_filename=filename,
        name=name[:255],
        default_alt_text=alt[:255],
    )


def discard(image):
    """Delete an image the team API created, once nothing uses it any more.

    Runs after the transaction commits, so a rollback never leaves a row
    without its file. Images outside the root "Team" folder stay.
    """
    if image is None or not image.folder_id:
        return
    folder = image.folder
    if folder.name != FOLDER or folder.parent_id is not None:
        return
    image_id = image.pk
    transaction.on_commit(lambda: _delete_if_unused(image_id))


def _delete_if_unused(image_id):
    from space_game.team.models import Person  # noqa: PLC0415
    from space_game.team.models import TeamPage  # noqa: PLC0415

    in_use = (
        Person.objects.filter(image_id=image_id).exists()
        or Person.objects.filter(pending_image_id=image_id).exists()
        or TeamPage.objects.filter(hero_image_id=image_id).exists()
    )
    if not in_use:
        Image.objects.filter(pk=image_id).delete()
