"""Versioned session HTTP adapter; all lifecycle actions delegated."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool
from ...application.session_management import SessionNotFound, SessionConflict
from ...application.operations import OperationBusy
from .catalog_management import operations, require_write
from .groups import body

router = APIRouter()


def service(request):
    svc = request.app.state.session_management
    if svc is None:
        raise HTTPException(503, 'Session management not configured')
    return svc


def call(fn, *args):
    try:
        return fn(*args)
    except SessionNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except (SessionConflict, OperationBusy) as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/sessions', response_class=HTMLResponse)
def page(request: Request):
    return request.app.state.templates.TemplateResponse(request=request, name='sessions.html', context={'active_page': 'sessions'})


@router.get('/api/v1/sessions')
def list_sessions(request: Request):
    return call(service(request).list)


@router.get('/api/v1/sessions/{session_id}')
def detail(request: Request, session_id: str):
    return call(service(request).detail, session_id)


@router.get('/api/v1/sessions/{session_id}/inspect')
def inspect(request: Request, session_id: str):
    return call(service(request).inspect, session_id)


@router.get('/api/v1/sessions/{session_id}/diagnostics/{service_name}')
def diagnostics(request: Request, session_id: str, service_name: str):
    return call(service(request).diagnostics, session_id, service_name)


@router.get('/api/v1/sessions/{session_id}/access-sheet')
def access_sheet(request: Request, session_id: str):
    return call(service(request).access_sheet, session_id)


@router.post('/api/v1/sessions/{session_id}/actions/{action}', status_code=202)
async def execute(request: Request, session_id: str, action: str):
    data = await body(request, 'session-' + action)
    if action in ('reset', 'destroy', 'reprovision') and data.get('confirm_session_id') != session_id:
        raise HTTPException(422, 'Explicit session ID confirmation required for destructive actions')
    svc = service(request)
    await run_in_threadpool(call, svc.check, action, session_id)
    return call(operations(request).submit, 'SESSION_' + action.upper(), session_id,
                lambda log: svc.execute(action, session_id, log))


@router.post('/api/v1/groups/{group_id}/provision', status_code=202)
async def provision_group(request: Request, group_id: str):
    data = await body(request, 'group-provision')
    if data.get('confirm_group_id') != group_id:
        raise HTTPException(422, 'Explicit group confirmation required')
    svc = service(request)
    ids = await run_in_threadpool(call, svc.group_plan, group_id)
    # Require the exact previewed set, so a newly assigned participant cannot be started unexpectedly.
    if data.get('session_ids') != list(ids):
        raise HTTPException(409, 'Group NEW sessions changed; refresh and confirm again')
    return call(operations(request).submit, 'GROUP_PROVISION', group_id,
                lambda log: svc.provision_group(ids, log))
