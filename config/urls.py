from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include
from django.urls import path
from django.views import defaults as default_views
from drf_spectacular.views import SpectacularAPIView
from drf_spectacular.views import SpectacularSwaggerView
from oauth2_provider.urls import metadata_urlpatterns

from space_game.control.views import AdminLoginView
from space_game.control.views import continue_after_setup
from space_game.theme.seo import llms_txt
from space_game.theme.seo import robots_txt
from space_game.theme.seo import sitemaps
from space_game.theme.views import launcher_download
from space_game.theme.views import switch_language

urlpatterns = [
    path(
        f"{settings.ADMIN_URL}security/continue/",
        continue_after_setup,
        name="security-continue",
    ),
    *metadata_urlpatterns,
    path("oauth/", include("space_game.control.urls")),
    path(f"{settings.ADMIN_URL}security/", include("space_game.control.staff_urls")),
    path(f"{settings.ADMIN_URL}login/", AdminLoginView.as_view(), name="account_login"),
    # Django Admin, use {% url 'admin:index' %}
    path(settings.ADMIN_URL, admin.site.urls),
    # User management
    path("users/", include("space_game.users.urls", namespace="users")),
    path("cookie-love/", include("djangocms_cookie_love.urls")),
    path("i18n/setlang/", switch_language, name="set_language"),
    path("launcher/<slug:platform>/", launcher_download, name="launcher-download"),
    path(
        "sitemap.xml",
        sitemap,
        {"sitemaps": sitemaps},
        name="django.contrib.sitemaps.views.sitemap",
    ),
    path("robots.txt", robots_txt, name="robots-txt"),
    path("llms.txt", llms_txt, name="llms-txt"),
    # Media files
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
if settings.DEBUG:
    # Static file serving when using Gunicorn + Uvicorn for local web socket development
    urlpatterns += staticfiles_urlpatterns()

# API URLS
urlpatterns += [
    # API base url
    path("api/v1/team/", include("space_game.team.api.urls")),
    path("api/", include("config.api_router")),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema"),
        name="api-docs",
    ),
]

if settings.DEBUG:
    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path(
            "400/",
            default_views.bad_request,
            kwargs={"exception": Exception("Bad Request!")},
        ),
        path(
            "403/",
            default_views.permission_denied,
            kwargs={"exception": Exception("Permission Denied")},
        ),
        path(
            "404/",
            default_views.page_not_found,
            kwargs={"exception": Exception("Page not Found")},
        ),
        path("500/", default_views.server_error),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar

        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]

# CMS resolves page slugs and apphooks, so it must follow every application route.
urlpatterns += [path("", include("cms.urls"))]
