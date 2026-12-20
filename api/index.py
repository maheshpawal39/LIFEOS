"""Vercel serverless entrypoint for the LIFEOS FastAPI backend.

Vercel rewrites /api/* to this function (see vercel.json). The backend's own
routes live at /auth, /tasks, ... so we strip the /api prefix from the ASGI
scope before handing off to FastAPI.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.main import app as _fastapi_app  # noqa: E402


class _StripApiPrefix:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            path = scope.get("path", "")
            if path == "/api" or path.startswith("/api/"):
                scope = dict(scope)
                scope["path"] = path[4:] or "/"
                raw = scope.get("raw_path", b"")
                if raw.startswith(b"/api"):
                    scope["raw_path"] = raw[4:] or b"/"
        await self.inner(scope, receive, send)


app = _StripApiPrefix(_fastapi_app)
