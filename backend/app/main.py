"""Application FastAPI Illico-Sim."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.app.core.config import get_settings
from backend.app.core.tokens import validate_jwt_configuration
from backend.app.routers.auth import limiter, router as auth_router


def create_app(db_path: Path | str | None = None) -> FastAPI:
    """Construit une application avec une base injectable pour les tests."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings = get_settings()
        if settings.app_env.strip().lower() == "production":
            raise RuntimeError(
                "Le limiteur de débit mémoire est réservé au MVP local; "
                "configurez un stockage partagé avant un déploiement production."
            )
        validate_jwt_configuration()
        yield

    app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
    app.state.db_path = db_path
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/auth/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.include_router(auth_router)
    return app


app = create_app()
