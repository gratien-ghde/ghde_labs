"""HTTP adapter for the GHDE-Labs application services.

This module is a composition boundary: routes depend on application queries,
not on SQLite, YAML parsing, Docker commands, or session lifecycle classes.
"""
from pathlib import Path
from contextlib import asynccontextmanager
from starlette.concurrency import run_in_threadpool

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..application.dashboard_queries import DashboardQueries
from .i18n import dashboard_context, catalog_script
from .routes.dashboard import router as dashboard_router
from .routes.labs import router as labs_router
from .routes.catalog_management import router as management_router


from .routes.groups import router as groups_router
from .routes.sessions import router as sessions_router
from .routes.participant_access import router as participant_access_router
from .routes.learning import router as learning_router
from .routes.messaging import router as messaging_router
from .routes.evaluation import router as evaluation_router

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"


def create_app(queries: DashboardQueries, management=None, operations=None, groups=None, sessions=None, participant_access=None, learning=None, messaging=None) -> FastAPI:
    """Create the HTTP adapter around an already-assembled application service.

    Infrastructure selection is deliberately outside this module. Tests and
    future deployments inject their own application service implementation.
    """
    if queries is None:
        raise ValueError("Dashboard application queries must be provided")

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if operations is not None:
                await run_in_threadpool(operations.close)

    app = FastAPI(
        lifespan=lifespan,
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
    app.state.catalog_management = management
    app.state.operations = operations
    app.state.group_management = groups
    app.state.session_management = sessions
    app.state.participant_access = participant_access
    app.state.learning_management = learning
    app.state.messaging = messaging if messaging is not None else getattr(participant_access, "messaging", None)
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR), context_processors=[dashboard_context])

    app.add_api_route("/i18n/messages.js", catalog_script, methods=["GET"], include_in_schema=False)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(dashboard_router)
    app.include_router(labs_router)
    app.include_router(management_router)
    app.include_router(groups_router)
    app.include_router(sessions_router)
    app.include_router(participant_access_router)
    app.include_router(learning_router)
    app.include_router(evaluation_router)
    app.include_router(messaging_router)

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
