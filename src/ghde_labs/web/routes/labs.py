"""HTTP presentation routes for the lab catalogue."""
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()


def lab_rows(request: Request) -> list[dict]:
    return request.app.state.dashboard_queries.list_labs()


@router.get("/labs", response_class=HTMLResponse, name="labs_page")
def labs_page(request: Request):
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="labs.html",
        context={"active_page": "labs", "labs": lab_rows(request)},
    )


@router.get("/api/v1/labs", name="api_v1_labs")
@router.get("/api/labs", name="api_labs", include_in_schema=False)
def api_labs(request: Request):
    return {"labs": lab_rows(request)}
