from __future__ import annotations

import copy

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class ApiV1MirrorMiddleware(BaseHTTPMiddleware):
    """Serve the same handlers under ``/api/v1/*`` as ``/api/*`` (M1 contract)."""

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path == "/api/v1":
            request.scope["path"] = "/api"
        elif path.startswith("/api/v1/"):
            request.scope["path"] = "/api/" + path[len("/api/v1/") :]
        return await call_next(request)


def attach_openapi_v1_aliases(app) -> None:
    """Duplicate ``/api/*`` paths as ``/api/v1/*`` in the exported OpenAPI schema."""

    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        from fastapi.openapi.utils import get_openapi

        from apiripple import __version__

        schema = get_openapi(
            title=app.title,
            version=__version__,
            openapi_version=app.openapi_version,
            description=app.description,
            routes=app.routes,
        )
        extra: dict = {}
        for path, operations in schema.get("paths", {}).items():
            if not path.startswith("/api/") or path.startswith("/api/v1"):
                continue
            aliased = copy.deepcopy(operations)
            for op in aliased.values():
                if isinstance(op, dict) and "operationId" in op:
                    op["operationId"] += "_v1"
            extra["/api/v1" + path[len("/api") :]] = aliased
        schema["paths"] = {**schema.get("paths", {}), **extra}
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
