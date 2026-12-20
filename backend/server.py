"""Container entrypoint (Dockerfile CMD: uvicorn server:app).

Vercel Services rewrites /api/* to this backend service. LIFEOS FastAPI
routes live at /auth, /tasks, ... (no /api prefix), so strip the prefix
here — same trick the old Vercel serverless wrapper used. Local dev
(localhost:8000/auth/...) is unaffected: no prefix, no strip.
"""
from app.main import app as _fastapi_app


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
