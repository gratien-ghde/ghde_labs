"""HTTP adapter for the GHDE-Labs application services.

This module is a composition boundary: routes depend on application queries,
not on SQLite, YAML parsing, Docker commands, or session lifecycle classes.
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..application.dashboard_queries import DashboardQueries
from .routes.dashboard import router as dashboard_router
from .routes.labs import router as labs_router


PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"


def create_app(queries: DashboardQueries) -> FastAPI:
    """Create the HTTP adapter around an already-assembled application service.

    Infrastructure selection is deliberately outside this module. Tests and
    future deployments inject their own application service implementation.
    """
    if queries is None:
        raise ValueError("Dashboard application queries must be provided")

    app = FastAPI(
        title="GHDE-Labs Control Plane API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver"],
    )

    app.state.dashboard_queries = queries
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(dashboard_router)
    app.include_router(labs_router)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'self'; form-action 'self'; "
            "frame-ancestors 'none'; object-src 'none'; script-src 'self'; "
            "style-src 'self'; img-src 'self' data:"
        )
        return response

    return app
