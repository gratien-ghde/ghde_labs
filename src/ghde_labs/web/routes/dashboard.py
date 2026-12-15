"""HTTP presentation routes for dashboard queries."""
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()


def overview_data(request: Request) -> dict:
    return request.app.state.dashboard_queries.overview()


@router.get("/", response_class=HTMLResponse, name="dashboard")
def dashboard(request: Request):
    data = overview_data(request)
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"active_page": "overview", **data},
    )


@router.get("/api/v1/overview", name="api_v1_overview")
@router.get("/api/overview", name="api_overview", include_in_schema=False)
def api_overview(request: Request):
    return overview_data(request)


@router.get("/api/v1/health", name="api_v1_health")
@router.get("/health", name="health", include_in_schema=False)
def health(request: Request):
    return request.app.state.dashboard_queries.health()
