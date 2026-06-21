"""FastAPI app factory.

Middleware, static mount, exception handler ve router include burada toplanir.
Router'lar ince; is mantigi controller'larda (CLAUDE.md Bolum 3).
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware import ContextMiddleware
from app.core.rate_limit import limiter
from app.core.templating import templates
from app.routes import register_routes

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(
        title="E-Ticaret Platformu",
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    # --- Rate limiting (slowapi) ---
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)

    # --- Istek baglami (current_user + csrf) ---
    app.add_middleware(ContextMiddleware)

    # --- Statik dosyalar ---
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # --- Hata yoneticileri ---
    register_exception_handlers(app, templates)

    # --- Router'lar ---
    register_routes(app)

    return app


app = create_app()
