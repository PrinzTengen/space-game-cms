"""djangocms-transfer: export a page's plugins as JSON and import them elsewhere."""

import json
from http import HTTPStatus

import pytest
from cms.api import add_plugin
from cms.models import PageContent
from cms.models import Placeholder
from cms.utils.urlutils import admin_reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from space_game.control import cms_services as cms
from space_game.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

SECTION = "SpaceGameTextSectionPlugin"


@pytest.fixture
def manager():
    user = UserFactory(is_superuser=True, is_staff=True)
    call_command("bootstrap_cms", username=user.username)
    return user


def draft_page(user, slug):
    created = cms.pages(
        user,
        "create",
        values={"title": slug, "slug": slug, "template": "cms/default.html"},
    )
    pk = cms.versions(user, "draft", "page", created["id"])["id"]
    return PageContent.admin_manager.get(pk=pk)


def content_slot(page_content):
    return Placeholder.objects.get_for_obj(page_content).get(slot="content")


def test_page_plugins_round_trip_between_pages(manager, client):
    source = draft_page(manager, "transfer-source")
    add_plugin(
        content_slot(source),
        SECTION,
        "en",
        config={
            "title": "TransferMarker",
            "column_1": "Hallo",
            "image_position": "left",
        },
    )
    target = draft_page(manager, "transfer-target")
    client.force_login(manager)

    query = f"?language=en&cms_pagecontent={source.pk}"
    response = client.get(admin_reverse("cms_export_plugins") + query)
    assert response.status_code == HTTPStatus.OK
    assert "attachment" in response["Content-Disposition"]
    exported = response.content
    assert b"TransferMarker" in exported
    json.loads(exported)

    response = client.post(
        admin_reverse("cms_import_plugins")
        + f"?language=en&cms_pagecontent={target.pk}",
        {
            "language": "en",
            "cms_pagecontent": target.pk,
            "import_file": SimpleUploadedFile(
                "page.json",
                exported,
                "application/json",
            ),
        },
    )
    assert response.status_code == HTTPStatus.OK
    plugin = content_slot(target).get_plugins("en").get(plugin_type=SECTION)
    config = plugin.get_plugin_instance()[0].config
    assert config["title"] == "TransferMarker"
    assert config["image_position"] == "left"
