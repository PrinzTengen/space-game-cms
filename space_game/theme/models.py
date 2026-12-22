"""Measured facts about files the site links to but does not host."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class LauncherArtifact(models.Model):
    """Size and SHA-256 of one external launcher file, kept by the sync task.

    An empty checksum means the file changed and has not been hashed yet.
    """

    url = models.URLField(_("URL"), max_length=500, unique=True)
    sha256 = models.CharField(_("SHA-256 checksum"), max_length=64, blank=True)
    size = models.PositiveBigIntegerField(_("File size"), null=True, blank=True)
    etag = models.CharField(max_length=255, blank=True)
    last_modified = models.CharField(max_length=100, blank=True)
    checked_at = models.DateTimeField(_("Checked at"), null=True, blank=True)

    class Meta:
        verbose_name = _("launcher file")
        verbose_name_plural = _("launcher files")

    def __str__(self):
        return self.url
