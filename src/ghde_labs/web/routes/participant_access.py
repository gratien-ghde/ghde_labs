"""Private administration API for participant invitations."""
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from ...application.participant_access import AccessConflict, AccessNotFound
from .groups import body

router = APIRouter()


def service(request):
    svc = request.app.state.participant_access
    if svc is None: raise HTTPException(503, 'Participant access not configured')
    return svc


def call(fn, *args):
    try: return fn(*args)
    except AccessNotFound as exc: raise HTTPException(404, str(exc)) from exc
    except AccessConflict as exc: raise HTTPException(409, str(exc)) from exc
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc


@router.get('/participant-access')
def page(request: Request):
    return request.app.state.templates.TemplateResponse(request=request, name='participant_access.html', context={'active_page':'participant-access'})


@router.get('/api/v1/participant-access')
def list_access(request: Request):
    return call(service(request).list)


@router.post('/api/v1/participant-access/{session_id}/issue', status_code=201)
async def issue(request: Request, session_id: str):
    data = await body(request, 'access-issue')
    return await run_in_threadpool(call, service(request).issue, session_id, data.get('hours'), data.get('replace', False))


@router.post('/api/v1/participant-access/{session_id}/revoke')
async def revoke(request: Request, session_id: str):
    data = await body(request, 'access-revoke')
    if data.get('confirm_session_id') != session_id: raise HTTPException(422, 'Explicit session confirmation required')
    return await run_in_threadpool(call, service(request).revoke, session_id)
