"""Local-only Debug Toolbar middleware for the Uvicorn (ASGI) dev server."""

from debug_toolbar.middleware import DebugToolbarMiddleware


class SyncDebugToolbarMiddleware(DebugToolbarMiddleware):
    """Run the toolbar in Django's sync thread instead of the event loop.

    Rendering the toolbar reverses URLs. The first reverse after a (re)start
    builds django CMS's apphook URL patterns, which query the database and
    raise SynchronousOnlyOperation in async mode, so every first request
    returned a 500.
    """

    async_capable = False
