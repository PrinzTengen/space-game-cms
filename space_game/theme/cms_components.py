"""Editorial components backed by django CMS Frontend's JSON configuration."""

from cms.models import PageContent
from cms.utils.plugins import get_plugins
from django import forms
from django.contrib.admin.widgets import AdminTextareaWidget
from django.core.validators import RegexValidator
from django.db.models import ManyToOneRel
from django.utils.translation import gettext_lazy as _
from djangocms_frontend.component_base import CMSFrontendComponent
from djangocms_frontend.component_base import Slot
from djangocms_frontend.component_pool import components
from djangocms_frontend.contrib.image.fields import ImageFormField
from filer.fields.file import AdminFileFormField
from filer.fields.file import FilerFileField
from filer.models import File

from space_game.theme import countdown
from space_game.theme.design import language
from space_game.theme.downloads import LAUNCHER_PLATFORMS
from space_game.theme.downloads import launcher_facts
from space_game.theme.downloads import launcher_file
from space_game.theme.downloads import launcher_url
from space_game.theme.palette import CREW_COLORS
from space_game.theme.palette import DEFAULT_COLOR
from space_game.theme.seo import faq_schema_entry

COUNTDOWN_PLUGIN = countdown.COUNTDOWN_PLUGIN


@components.register
class SpaceGameSupportHeader(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Support Header")
        module = "Space Game"
        render_template = "theme/components/logbook_header.html"
        allow_children = False

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    subtitle = forms.CharField(
        label=_("Subtitle"),
        required=False,
        widget=forms.Textarea,
    )


@components.register
class SpaceGameFAQ(CMSFrontendComponent):
    class Meta:
        name = _("Space Game FAQ")
        module = "Space Game"
        render_template = "theme/components/faq.html"
        child_classes = ["SpaceGameFAQItemPlugin"]
        default_config = {"title": "Frequently asked questions", "single_open": True}

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            context["faq_group"] = instance
            return context

    title = forms.CharField(label=_("Heading"), required=False, max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )
    single_open = forms.BooleanField(
        label=_("Only open one answer at a time"),
        required=False,
        initial=True,
    )


@components.register
class SpaceGameFAQItem(CMSFrontendComponent):
    class Meta:
        name = _("Space Game FAQ Item")
        module = "Space Game"
        render_template = "theme/components/faq_item.html"
        # Links under the answer, e.g. "Download the streamer kit".
        allow_children = True
        child_classes = ["TextLinkPlugin"]
        require_parent = True
        parent_classes = ["SpaceGameFAQPlugin"]

    class PluginMixin:
        def render(self, context, instance, placeholder):
            group = context.get("faq_group")
            if group is None or group.pk != instance.parent_id:
                group = instance.parent.get_plugin_instance()[0]
            context = super().render(context, instance, placeholder)
            context["faq_single_open"] = bool(group.config.get("single_open", True))
            context["faq_schema_entry"] = faq_schema_entry(
                instance.config.get("question"),
                instance.config.get("answer"),
            )
            return context

    question = forms.CharField(label=_("Question"), max_length=400)
    answer = forms.CharField(label=_("Answer"), widget=forms.Textarea)
    initially_open = forms.BooleanField(label=_("Open initially"), required=False)

    def get_short_description(self):
        return self.config.get("question", "")


@components.register
class SpaceGameRequirements(CMSFrontendComponent):
    class Meta:
        name = _("Space Game System Requirements")
        module = "Space Game"
        render_template = "theme/components/requirements.html"
        child_classes = ["SpaceGameRequirementPlugin"]
        default_config = {
            "title": "System requirements",
            "component_label": "Component",
            "minimum_label": "Minimum",
            "recommended_label": "Recommended",
        }

    title = forms.CharField(label=_("Heading"), max_length=250)
    component_label = forms.CharField(label=_("Component column"), max_length=100)
    minimum_label = forms.CharField(label=_("Minimum column"), max_length=100)
    recommended_label = forms.CharField(label=_("Recommended column"), max_length=100)
    note = forms.CharField(label=_("Note"), required=False, widget=forms.Textarea)


@components.register
class SpaceGameRequirement(CMSFrontendComponent):
    class Meta:
        name = _("Space Game System Requirement")
        module = "Space Game"
        render_template = "theme/components/requirement.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameRequirementsPlugin"]

    title = forms.CharField(label=_("Component"), max_length=200)
    minimum = forms.CharField(label=_("Minimum"), widget=forms.Textarea)
    recommended = forms.CharField(label=_("Recommended"), widget=forms.Textarea)


@components.register
class SpaceGameDownloadHeader(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Download Header")
        module = "Space Game"
        render_template = "theme/components/download_header.html"
        # An image next to the heading, e.g. the age rating.
        allow_children = True
        child_classes = ["ImagePlugin"]

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    subtitle = forms.CharField(
        label=_("Subtitle"),
        required=False,
        widget=forms.Textarea,
    )


@components.register
class SpaceGameDownloadSteps(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Download Steps")
        module = "Space Game"
        render_template = "theme/components/download_steps.html"
        child_classes = ["SpaceGameDownloadStepPlugin"]

    title = forms.CharField(label=_("Accessible label"), max_length=250)


@components.register
class SpaceGameDownloadStep(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Download Step")
        module = "Space Game"
        render_template = "theme/components/download_step.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameDownloadStepsPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        max_length=250,
    )


@components.register
class SpaceGameLauncher(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Launcher Downloads")
        module = "Space Game"
        render_template = "theme/components/launcher.html"
        child_classes = ["SpaceGameLauncherPlatformPlugin"]
        default_config = {
            "title": "Choose your platform",
            "platform_label": "Operating system",
            "file_label": "File",
            "size_label": "Size",
            "version_label": "Version",
            "checksum_label": "SHA-256",
            "download_label": "Download",
            "install_label": "Installation",
            "unavailable_text": (
                "The launcher will appear here once the file is available."
            ),
        }

    title = forms.CharField(label=_("Heading"), max_length=250)
    platform_label = forms.CharField(
        label=_("Platform selection label"),
        max_length=150,
    )
    file_label = forms.CharField(label=_("File label"), max_length=100)
    size_label = forms.CharField(label=_("File size label"), max_length=100)
    version_label = forms.CharField(label=_("Version label"), max_length=100)
    checksum_label = forms.CharField(label=_("Checksum label"), max_length=100)
    download_label = forms.CharField(label=_("Download button text"), max_length=100)
    install_label = forms.CharField(label=_("Installation label"), max_length=100)
    unavailable_text = forms.CharField(
        label=_("Unavailable message"),
        widget=forms.Textarea,
    )


@components.register
class SpaceGameLauncherPlatform(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Launcher Platform")
        module = "Space Game"
        render_template = "theme/components/launcher_platform.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]
        require_parent = True
        parent_classes = ["SpaceGameLauncherPlugin"]

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            context["launcher"] = instance.parent.get_plugin_instance()[0]
            attached = launcher_file(instance.config)
            context["launcher_file"] = attached
            context["launcher_filename"] = (
                attached.original_filename or attached.file.name.rsplit("/", 1)[-1]
                if attached
                else instance.config.get("filename", "")
            )
            context["launcher_facts"] = launcher_facts(instance.config, attached)
            lines = (instance.config.get("instructions") or "").splitlines()
            steps = [line.strip() for line in lines if line.strip()]
            context["launcher_steps"] = steps if len(steps) > 1 else []
            context["launcher_available"] = (
                bool(attached)
                if instance.config.get("launcher_file")
                else bool(launcher_url(instance.config))
            )
            return context

    platform = forms.ChoiceField(
        label=_("Platform"),
        choices=LAUNCHER_PLATFORMS,
    )
    title = forms.CharField(label=_("Platform name"), max_length=100)
    description = forms.CharField(
        label=_("System / architecture"),
        required=False,
        max_length=250,
    )
    launcher_file = AdminFileFormField(
        label=_("Launcher file"),
        rel=ManyToOneRel(FilerFileField, File, "id"),
        queryset=File.objects.all(),
        to_field_name="id",
        required=False,
        help_text=_(
            "Select or upload a public launcher file. Takes priority over the URL.",
        ),
    )
    download_url = forms.URLField(
        label=_("Launcher download URL"),
        required=False,
        help_text=_(
            "HTTPS URL. Leave empty to use the environment URL for this platform.",
        ),
    )
    filename = forms.CharField(
        label=_("File name"),
        required=False,
        max_length=250,
        help_text=_("For external URLs. Uploaded files use their original filename."),
    )
    size = forms.CharField(
        label=_("File size"),
        required=False,
        max_length=100,
        help_text=_(
            "Only for files on other servers. Measured automatically for uploads "
            "and for files on our download server.",
        ),
    )
    version = forms.CharField(label=_("Version"), required=False, max_length=100)
    checksum = forms.RegexField(
        label=_("SHA-256 checksum"),
        regex=r"\A[0-9a-fA-F]{64}\Z",
        required=False,
        help_text=_(
            "Only for uploads and files on other servers: full 64-character "
            "SHA-256 checksum. Measured automatically for files on our download "
            "server.",
        ),
    )
    instructions = forms.CharField(
        label=_("Installation instructions"),
        required=False,
        widget=forms.Textarea,
    )

    def clean_download_url(self):
        value = self.cleaned_data["download_url"]
        if value and not value.startswith("https://"):
            raise forms.ValidationError(_("Use an HTTPS download URL."))
        return value

    def clean_launcher_file(self):
        attached = self.cleaned_data["launcher_file"]
        if attached and not attached.is_public:
            raise forms.ValidationError(
                _("Choose a public file for launcher downloads."),
            )
        return attached


@components.register
class SpaceGameDownloadInfo(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Download Info")
        module = "Space Game"
        render_template = "theme/components/download_info.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )
    items = forms.CharField(
        label=_("List items"),
        required=False,
        widget=forms.Textarea,
        help_text=_("One item per line."),
    )


@components.register
class SpaceGameLogbookHeader(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Logbook Header")
        module = "Space Game"
        render_template = "theme/components/logbook_header.html"
        allow_children = False
        default_config = {
            "eyebrow": "News & Devlogs",
            "title": "Logbook",
            "subtitle": "Announcements, patch notes and a look behind the scenes.",
        }

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    subtitle = forms.CharField(
        label=_("Subtitle"),
        required=False,
        widget=forms.Textarea,
    )


@components.register
class SpaceGameHero(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Hero")
        module = "Space Game"
        render_template = "theme/components/hero.html"
        allow_children = True
        child_classes = ["TextLinkPlugin", COUNTDOWN_PLUGIN]
        default_config = {
            "eyebrow": "Space MMO · Free to play · Open Alpha",
            "title": "The players call the shots.",
            "description": (
                "A free-to-play space MMO for Windows, Linux and Mac. It's built "
                "as a community project, and anyone who wants to can help build it."
            ),
            "image_alt": (
                "The ring station Scirocco, tiny in front of a vast red and gold "
                "nebula with a bright star at its heart."
            ),
            "note": "Open Alpha since 12 November 2026 · Discord is optional",
            "image_shade": True,
        }

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            # Countdowns sit above the heading, links stay in the button row.
            children = instance.child_plugin_instances or []
            context["hero_countdowns"] = [
                child for child in children if child.plugin_type == COUNTDOWN_PLUGIN
            ]
            context["hero_links"] = [
                child for child in children if child.plugin_type != COUNTDOWN_PLUGIN
            ]
            return context

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )
    note = forms.CharField(
        label=_("Note below buttons"),
        required=False,
        max_length=250,
    )
    layout = forms.ChoiceField(
        label=_("Hero layout"),
        required=False,
        choices=[("", _("Full height")), ("compact", _("Compact"))],
    )
    image = ImageFormField(
        label=_("Background image"),
        required=False,
        help_text=_(
            "Uses the Scirocco screenshot (full height) or the station art "
            "(compact) if no image is selected.",
        ),
    )
    image_alt = forms.CharField(
        label=_("Image description"),
        required=False,
        max_length=250,
    )
    image_shade = forms.BooleanField(
        label=_("Darken background image"),
        required=False,
        initial=True,
        help_text=_(
            "Dark gradient over the image so the text stays readable. "
            "Switch it off for dark images that should show at full brightness.",
        ),
    )


@components.register
class SpaceGameCards(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Cards")
        module = "Space Game"
        render_template = "theme/components/cards.html"
        allow_children = True
        child_classes = ["SpaceGameCardPlugin"]
        default_config = {
            "eyebrow": "The game in three parts",
            "title": "Explore. Mine. Trade.",
        }

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), required=False, max_length=250)


@components.register
class SpaceGameCard(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Card")
        module = "Space Game"
        render_template = "theme/components/card.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]
        require_parent = True
        parent_classes = ["SpaceGameCardsPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=250)
    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )
    image = ImageFormField(label=_("Image"), required=False)
    image_alt = forms.CharField(
        label=_("Image description"),
        required=False,
        max_length=250,
    )
    default_image = forms.ChoiceField(
        label=_("Default image"),
        required=False,
        choices=[
            ("", _("No image")),
            ("resources", _("Asteroid belt")),
            ("trade", _("Levante station")),
            ("exploration", _("Sky City")),
        ],
        help_text=_("Used when no image is selected from the media library."),
    )


class ContributorBioWidget(AdminTextareaWidget):
    template_name = "theme/widgets/contributor_bio.html"

    class Media:
        js = ("js/contributor-bio.js",)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        widget = context["widget"]
        counter_id = f"{widget['attrs'].get('id', name)}-count"
        described_by = widget["attrs"].get("aria-describedby", "")
        widget["attrs"]["aria-describedby"] = f"{described_by} {counter_id}".strip()
        widget["attrs"]["data-contributor-counter"] = counter_id
        widget["counter_id"] = counter_id
        return context


CONTRIBUTOR_ROLES = {
    "moderation": {"de": "Moderation", "en": "Moderation"},
    "web": {"de": "Webentwicklung", "en": "Web Development"},
    "game": {"de": "Spielentwicklung", "en": "Game Development"},
    "design": {"de": "Game Design", "en": "Game Design"},
    "community": {"de": "Community", "en": "Community"},
    "accessibility": {"de": "Barrierefreiheit", "en": "Accessibility"},
}


def _shared_contributor_cards(request, instance, source_language):
    slot = instance.placeholder
    page_content = slot.source
    if not isinstance(page_content, PageContent):
        return []
    source = PageContent.objects.filter(
        page_id=page_content.page_id,
        language=source_language,
    ).first()
    if source is None:
        return []
    source_slot = source.placeholders.filter(slot=slot.slot).first()
    for group in get_plugins(
        request,
        source_slot,
        source.template,
        lang=source_language,
    ):
        if group.plugin_type == instance.plugin_type:
            return group.child_plugin_instances or []
    return []


@components.register
class SpaceGameContributors(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Contributors")
        module = "Space Game"
        render_template = "theme/components/contributors.html"
        allow_children = True
        child_classes = ["SpaceGameContributorPlugin"]

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            source_language = instance.config.get("source_language")
            shared = bool(source_language and source_language != instance.language)
            context["shared_contributors"] = shared
            context["contributor_cards"] = (
                _shared_contributor_cards(context["request"], instance, source_language)
                if shared
                else instance.child_plugin_instances
            )
            return context

    title = forms.CharField(label=_("Heading"), max_length=250)
    empty_label = forms.CharField(
        label=_("Empty directory message"),
        required=False,
        max_length=250,
    )
    source_language = forms.ChoiceField(
        label=_("Profile source"),
        required=False,
        choices=[
            ("", _("Cards in this plugin")),
            ("de", _("German page")),
            ("en", _("English page")),
        ],
        help_text=_(
            "Reuse published cards from the other language of this page. "
            "Edit the cards on the source page.",
        ),
    )


@components.register
class SpaceGameContributor(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Contributor Card")
        module = "Space Game"
        render_template = "theme/components/contributor.html"
        require_parent = True
        parent_classes = ["SpaceGameContributorsPlugin"]
        allow_children = True
        child_classes = ["SpaceGameContributorRolePlugin"]

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            lang = language()
            name = instance.config.get("name", "")
            context["contributor_bio"] = instance.config.get(f"bio_{lang}", "")
            context["contributor_initials"] = "".join(
                word[0] for word in name.split()[:2]
            )
            links = (
                ("Instagram", "instagram_url"),
                ("LinkedIn", "linkedin_url"),
                ("GitHub", "github_url"),
                ("Webseite" if lang == "de" else "Website", "website_url"),
            )
            context["contributor_links"] = [
                (label, instance.config[field])
                for label, field in links
                if instance.config.get(field)
            ]
            return context

    name = forms.CharField(label=_("Name"), max_length=150)
    image = ImageFormField(label=_("Portrait"), required=False)
    bio_de = forms.CharField(
        label="Kurzprofil (Deutsch)",
        required=False,
        max_length=500,
        widget=ContributorBioWidget,
    )
    bio_en = forms.CharField(
        label="Bio (English)",
        required=False,
        max_length=500,
        widget=ContributorBioWidget,
    )
    instagram_url = forms.URLField(
        label="Instagram",
        required=False,
        assume_scheme="https",
    )
    linkedin_url = forms.URLField(
        label="LinkedIn",
        required=False,
        assume_scheme="https",
    )
    github_url = forms.URLField(label="GitHub", required=False, assume_scheme="https")
    website_url = forms.URLField(
        label=_("Website"),
        required=False,
        assume_scheme="https",
    )

    def get_short_description(self):
        return self.config.get("name", "")


@components.register
class SpaceGameContributorRole(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Contributor Role")
        module = "Space Game"
        render_template = "theme/components/contributor_role.html"
        require_parent = True
        parent_classes = ["SpaceGameContributorPlugin"]
        allow_children = False

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            lang = language()
            preset = CONTRIBUTOR_ROLES.get(instance.config.get("preset"), {})
            context["contributor_role"] = instance.config.get(
                f"label_{lang}",
            ) or preset.get(lang, "")
            return context

    preset = forms.ChoiceField(
        label=_("Role preset"),
        required=False,
        choices=[
            ("", _("Custom role")),
            *[(key, role["en"]) for key, role in CONTRIBUTOR_ROLES.items()],
        ],
    )
    label_de = forms.CharField(label="Rolle (Deutsch)", required=False, max_length=60)
    label_en = forms.CharField(label="Role (English)", required=False, max_length=60)

    def clean(self):
        data = super().clean()
        if not data.get("preset"):
            for field in ("label_de", "label_en"):
                if not data.get(field) and field not in self.errors:
                    self.add_error(field, _("Enter a label or choose a role preset."))
        return data

    def get_short_description(self):
        return (
            self.config.get("label_en")
            or self.config.get("label_de")
            or CONTRIBUTOR_ROLES.get(self.config.get("preset"), {}).get("en", "")
        )


@components.register
class SpaceGameCTA(CMSFrontendComponent):
    class Meta:
        name = _("Space Game CTA")
        module = "Space Game"
        render_template = "theme/components/cta.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]
        default_config = {
            "eyebrow": "",
            "title": "Ready for lift-off?",
            "description": (
                "Get the launcher, create an account, take off. The launcher "
                "installs the game for you and keeps it up to date."
            ),
        }

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )
    image = ImageFormField(label=_("Background image"), required=False)
    anchor = forms.SlugField(
        label=_("Anchor"),
        required=False,
        max_length=50,
        help_text=_('Jump target without "#", e.g. mitmachen for /about/#mitmachen.'),
    )


@components.register
class SpaceGameGallery(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Gallery")
        module = "Space Game"
        render_template = "theme/components/gallery.html"
        allow_children = True
        child_classes = ["SpaceGameGalleryImagePlugin"]
        default_config = {
            "eyebrow": "From the universe",
            "title": "A glimpse beyond the horizon.",
        }

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    description = forms.CharField(
        label=_("Description"),
        required=False,
        widget=forms.Textarea,
    )


@components.register
class SpaceGameGalleryImage(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Gallery Image")
        module = "Space Game"
        render_template = "theme/components/gallery_image.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameGalleryPlugin"]
        default_config = {
            "default_image": "meridian",
            "image_alt": "Meridian station near a planet",
        }

    image = ImageFormField(label=_("Image"), required=False)
    default_image = forms.ChoiceField(
        label=_("Default image"),
        required=False,
        choices=[
            ("", _("No default image")),
            ("meridian", _("Meridian station")),
            ("maerzbach", _("Märzbach in a sunlit nebula")),
        ],
        help_text=_("Used when no image is selected from the media library."),
    )
    image_alt = forms.CharField(label=_("Image description"), max_length=250)
    title = forms.CharField(label=_("Caption"), required=False, max_length=250)

    def clean(self):
        data = super().clean()
        if not data.get("image") and not data.get("default_image"):
            self.add_error("image", _("Select an image or a default image."))
        return data


@components.register
class SpaceGameFooter(CMSFrontendComponent):
    """Site footer rendered through the static alias ``footer`` in base.html."""

    # Wraps every link of a slot in <li> so each group renders as a real list.
    slot_template = "theme/components/footer_slot.html"

    class Meta:
        name = _("Space Game Footer")
        module = "Space Game"
        render_template = "theme/components/footer.html"
        slots = (
            Slot("pages", _("Pages"), child_classes=["TextLinkPlugin"]),
            Slot("community", _("Community"), child_classes=["TextLinkPlugin"]),
            Slot("legal", _("Legal"), child_classes=["TextLinkPlugin"]),
        )
        default_config = {
            "tagline": (
                "A free-to-play space MMO made by its community. A project by "
                "Monkey Cab Studio; public-benefit status is our aim and has not "
                "been granted yet."
            ),
            "pages_label": "Pages",
            "community_label": "Community",
            "legal_label": "Legal",
            "rights": "© 2026 Monkey Cab Studio · Open Alpha",
            "show_cookie_settings": True,
        }

    tagline = forms.CharField(label=_("Tagline"), required=False, max_length=250)
    pages_label = forms.CharField(label=_("Pages heading"), max_length=100)
    community_label = forms.CharField(label=_("Community heading"), max_length=100)
    legal_label = forms.CharField(
        label=_("Legal navigation label"),
        max_length=100,
        help_text=_("Read out by screen readers for the legal links."),
    )
    rights = forms.CharField(label=_("Copyright line"), required=False, max_length=250)
    show_cookie_settings = forms.BooleanField(
        label=_("Show cookie settings button"),
        required=False,
        initial=True,
    )

    def get_short_description(self):
        return self.config.get("tagline", "")


# -- Roadmap and crews --------------------------------------------------------
# The roadmap is a tree of small components so editors (and MCP clients via
# plugins_write action="tree") change one step, tile or crew at a time.

link_target = RegexValidator(
    r"^(https://|/|#)\S*$",
    _("Use https://…, a site path like /download/ or an anchor like #crews."),
)


def link_field(label, *, required=False):
    return forms.CharField(
        label=label,
        required=required,
        max_length=500,
        validators=[link_target],
        help_text=_("https://…, /path/ or #anchor."),
    )


def color_field(label=None, initial=DEFAULT_COLOR):
    return forms.ChoiceField(
        label=label or _("Colour"),
        choices=CREW_COLORS,
        initial=initial,
        required=False,
    )


@components.register
class SpaceGameRoadmap(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Roadmap")
        module = "Space Game"
        render_template = "theme/components/roadmap.html"
        allow_children = True
        child_classes = [
            "SpaceGameRoadmapCrewPlugin",
            "SpaceGameRoadmapTilePlugin",
            "SpaceGameRoadmapStepPlugin",
            "SpaceGameRoadmapInfoPlugin",
        ]
        default_config = {
            "overview_label": "At a glance",
            "steps_label": "The course in eight steps",
        }

    overview_label = forms.CharField(
        label=_("Label above crew and tiles"),
        required=False,
        max_length=120,
    )
    steps_label = forms.CharField(
        label=_("Label above the steps"),
        required=False,
        max_length=120,
    )
    band_image = ImageFormField(
        label=_("Image between steps and info cards"),
        required=False,
    )
    band_alt = forms.CharField(
        label=_("Image description"),
        required=False,
        max_length=250,
    )
    footnote = forms.CharField(
        label=_("Footnote"),
        required=False,
        max_length=400,
        help_text=_("E.g. “Work in progress, may change. As of …”"),
    )
    footnote_link_text = forms.CharField(
        label=_("Footnote link text"),
        required=False,
        max_length=100,
    )
    footnote_url = link_field(_("Footnote link"))


@components.register
class SpaceGameRoadmapCrew(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Roadmap Crew Card")
        module = "Space Game"
        render_template = "theme/components/roadmap_crew.html"
        allow_children = True
        child_classes = ["SpaceGameCrewPlugin"]
        require_parent = True
        parent_classes = ["SpaceGameRoadmapPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=120)
    text = forms.CharField(label=_("Text"), required=False, widget=forms.Textarea)
    color = color_field(_("Accent colour"), initial="#62f568")


@components.register
class SpaceGameRoadmapTile(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Roadmap Tile")
        module = "Space Game"
        render_template = "theme/components/roadmap_tile.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameRoadmapPlugin"]

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=120)
    title = forms.CharField(label=_("Heading"), max_length=120)
    text = forms.CharField(label=_("Text"), required=False, widget=forms.Textarea)
    url = link_field(_("Link"))
    color = color_field()
    icon = forms.ChoiceField(
        label=_("Icon"),
        required=False,
        choices=[
            ("", _("None")),
            ("crew", _("Crew")),
            ("board", _("Board")),
            ("git", _("Git")),
        ],
    )
    funnel_from_crew = forms.BooleanField(
        label=_("Connect to the crew card above"),
        required=False,
        help_text=_("Draws a dashed funnel from the crew card down to this tile."),
    )
    funnel_to_step = forms.SlugField(
        label=_("Connect to step"),
        required=False,
        max_length=50,
        help_text=_("Anchor of a step below; draws a funnel from this tile to it."),
    )


@components.register
class SpaceGameRoadmapStep(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Roadmap Step")
        module = "Space Game"
        render_template = "theme/components/roadmap_step.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameRoadmapPlugin"]

    phase = forms.CharField(
        label=_("Phase"),
        max_length=120,
        help_text=_("Small label above the heading, e.g. “Now” or “Version 1.0”."),
    )
    title = forms.CharField(label=_("Heading"), max_length=120)
    items = forms.CharField(
        label=_("Points"),
        required=False,
        widget=forms.Textarea,
        help_text=_("One point per line."),
    )
    state = forms.ChoiceField(
        label=_("State"),
        required=False,
        choices=[
            ("", _("Planned")),
            ("now", _("In progress (framed)")),
            ("done", _("Done")),
        ],
    )
    color = color_field()
    anchor = forms.SlugField(
        label=_("Anchor"),
        required=False,
        max_length=50,
        help_text=_("Optional jump target; tiles can connect to it."),
    )
    more_text = forms.CharField(label=_("Link text"), required=False, max_length=150)
    more_url = link_field(_("Link"))

    def get_short_description(self):
        return f"{self.config.get('phase', '')} · {self.config.get('title', '')}"


@components.register
class SpaceGameRoadmapInfo(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Roadmap Info Card")
        module = "Space Game"
        render_template = "theme/components/roadmap_info.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameRoadmapPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=120)
    text = forms.CharField(label=_("Text"), widget=forms.Textarea)


@components.register
class SpaceGameCrewList(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Crew List")
        module = "Space Game"
        render_template = "theme/components/crew_list.html"
        allow_children = True
        child_classes = ["SpaceGameCrewPlugin"]
        default_config = {"anchor": "crews"}

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=120)
    title = forms.CharField(label=_("Heading"), max_length=200)
    intro = forms.CharField(label=_("Intro"), required=False, widget=forms.Textarea)
    anchor = forms.SlugField(
        label=_("Anchor"),
        required=False,
        max_length=50,
        help_text=_('Jump target without "#", e.g. crews.'),
    )


@components.register
class SpaceGameCrew(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Crew")
        module = "Space Game"
        render_template = "theme/components/crew.html"
        allow_children = False
        require_parent = True
        parent_classes = ["SpaceGameCrewListPlugin", "SpaceGameRoadmapCrewPlugin"]

    name = forms.CharField(label=_("Name"), max_length=80)
    task = forms.CharField(label=_("Task"), required=False, max_length=150)
    color = color_field()

    def get_short_description(self):
        return self.config.get("name", "")


@components.register
class SpaceGameTextSection(CMSFrontendComponent):
    """A section with eyebrow, heading, two text columns and optional buttons.

    With an image the text moves into one column and the image sits beside it.
    """

    class Meta:
        name = _("Space Game Text Section")
        module = "Space Game"
        render_template = "theme/components/text_section.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]

    eyebrow = forms.CharField(label=_("Eyebrow"), required=False, max_length=200)
    title = forms.CharField(label=_("Heading"), max_length=250)
    column_1 = forms.CharField(label=_("Left column"), widget=forms.Textarea)
    column_2 = forms.CharField(
        label=_("Right column"),
        required=False,
        widget=forms.Textarea,
        help_text=_("With an image, it follows the left column as a new paragraph."),
    )
    image = ImageFormField(label=_("Image"), required=False)
    image_alt = forms.CharField(
        label=_("Image description"),
        required=False,
        max_length=250,
    )
    image_position = forms.ChoiceField(
        label=_("Image position"),
        required=False,
        choices=[("", _("Right of the text")), ("left", _("Left of the text"))],
    )
    anchor = forms.SlugField(
        label=_("Anchor"),
        required=False,
        max_length=50,
        help_text=_('Jump target without "#".'),
    )

    def get_short_description(self):
        return self.config.get("title", "")


@components.register
class SpaceGameWindows(CMSFrontendComponent):
    """A grid of info windows, two per row on wider screens."""

    class Meta:
        name = _("Space Game Windows")
        module = "Space Game"
        render_template = "theme/components/windows.html"
        allow_children = True
        child_classes = ["SpaceGameWindowPlugin"]

    anchor = forms.SlugField(
        label=_("Anchor"),
        required=False,
        max_length=50,
        help_text=_('Jump target without "#".'),
    )


@components.register
class SpaceGameWindow(CMSFrontendComponent):
    class Meta:
        name = _("Space Game Window")
        module = "Space Game"
        render_template = "theme/components/window.html"
        allow_children = True
        child_classes = ["TextLinkPlugin"]
        require_parent = True
        parent_classes = ["SpaceGameWindowsPlugin"]

    title = forms.CharField(label=_("Heading"), max_length=250)
    text = forms.CharField(
        label=_("Text"),
        required=False,
        widget=forms.Textarea,
        help_text=_("An empty line starts a new paragraph."),
    )
    items = forms.CharField(
        label=_("List items"),
        required=False,
        widget=forms.Textarea,
        help_text=_("One item per line."),
    )

    def get_short_description(self):
        return self.config.get("title", "")


# -- Event countdown ----------------------------------------------------------


@components.register
class SpaceGameCountdown(CMSFrontendComponent):
    """A countdown to an event, e.g. the next PvE event or a season start.

    In the hero it sits above the heading and can add a bar at the top of the
    page; elsewhere it renders the timer box only. Before the start it counts
    down, then shows the "open" text until ``open_until`` and the "live" text
    until ``hide_at``. From ``hide_at`` on visitors no longer see it.
    """

    class Meta:
        name = _("Space Game Countdown")
        module = "Space Game"
        render_template = "theme/components/countdown.html"
        allow_children = False
        default_config = {
            "eyebrow": "Event",
            "open_label": "Open now",
            "live_label": "Live now",
            "show_bar": True,
        }

    class PluginMixin:
        def render(self, context, instance, placeholder):
            context = super().render(context, instance, placeholder)
            request = context.get("request")
            toolbar = getattr(request, "toolbar", None)
            context["countdown"] = countdown.render_data(
                instance,
                edit_mode=bool(toolbar and toolbar.edit_mode_active),
            )
            return context

        def get_cache_expiration(self, request, instance, placeholder):
            # Re-render when the next phase starts, so cached pages switch on time.
            schedule = countdown.Schedule.from_config(instance.config)
            return schedule.seconds_until_change() if schedule else None

    eyebrow = forms.CharField(
        label=_("Eyebrow"),
        required=False,
        max_length=80,
        help_text=_("Small line above the timer, e.g. PvE event."),
    )
    title = forms.CharField(label=_("Event name"), max_length=120)
    link = link_field(_("Link"))
    starts_at = countdown.LocalDateTimeField(label=_("Starts at"))
    open_until = countdown.LocalDateTimeField(
        label=_("Open until"),
        required=False,
        help_text=_(
            "Optional. Between the start and this time the timer shows the "
            '"open" text, e.g. while the warp gate is open. Time in Germany.',
        ),
    )
    hide_at = countdown.LocalDateTimeField(
        label=_("Hide at"),
        required=False,
        help_text=_(
            "Optional. From this time on visitors no longer see the timer. "
            "Without it the live text stays. Time in Germany.",
        ),
    )
    details = forms.CharField(
        label=_("Details"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text=_(
            "One line each below the clock, e.g. Thu 17 Dec · warp open "
            "7:45-8:30 pm CET. The first line also appears in the bar.",
        ),
    )
    open_label = forms.CharField(
        label=_("Open: big text"),
        required=False,
        max_length=60,
    )
    open_text = forms.CharField(
        label=_("Open: bar text"),
        required=False,
        max_length=150,
        help_text=_("e.g. open until 8:30 pm"),
    )
    live_label = forms.CharField(
        label=_("Live: big text"),
        required=False,
        max_length=60,
    )
    live_text = forms.CharField(
        label=_("Live: bar text"),
        required=False,
        max_length=150,
        help_text=_("e.g. fresh start into the Christmas update"),
    )
    show_bar = forms.BooleanField(
        label=_("Bar at the top of the hero"),
        required=False,
        initial=True,
        help_text=_("Only inside the Space Game Hero."),
    )

    def clean(self):
        cleaned = super().clean()
        starts_at = countdown.parse(cleaned.get("starts_at"))
        open_until = countdown.parse(cleaned.get("open_until"))
        hide_at = countdown.parse(cleaned.get("hide_at"))
        if starts_at and open_until and open_until <= starts_at:
            self.add_error("open_until", _("Must be after the start."))
        last = open_until or starts_at
        if last and hide_at and hide_at < last:
            self.add_error(
                "hide_at",
                _("Must not be before the start or the end of the open phase."),
            )
        return cleaned

    def get_short_description(self):
        title = self.config.get("title", "")
        start = (self.config.get("starts_at") or "").replace("T", " ")
        return f"{title} · {start}" if start else title
