"""Private dashboard messaging API, separate from the participant transport."""
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from .groups import body
from ...application.messaging import ChatNotFound, ChatUnavailable, ChatRateLimit
from ...application.participant_access import AccessDenied

router = APIRouter()
PREFIX = '/api/v1/messages'


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except AccessDenied as exc:
        raise HTTPException(401, 'Invitation or valid access required') from exc
    except ChatNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ChatUnavailable as exc:
        raise HTTPException(403, str(exc)) from exc
    except ChatRateLimit as exc:
        raise HTTPException(429, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def service(request):
    svc = request.app.state.messaging
    if svc is None:
        raise HTTPException(503, 'Messaging not configured')
    return svc


@router.get('/messages')
def page(request: Request):
    return request.app.state.templates.TemplateResponse(request=request, name='messages.html',
                                                         context={'active_page':'messages'})


@router.get(PREFIX+'/summary')
def summary(request: Request):
    return call(service(request).summary)


@router.get(PREFIX+'/groups/{group_id}')
def conversations(request: Request, group_id: str):
    return call(service(request).trainer, group_id, 'conversations')


@router.get(PREFIX+'/groups/{group_id}/history')
def history(request: Request, group_id: str, channel: str, participant_id: str|None=None, before: int|None=None):
    return call(service(request).trainer, group_id, 'history', channel=channel, participant_id=participant_id, before=before)


@router.get(PREFIX+'/groups/{group_id}/settings')
def get_settings(request: Request, group_id: str):
    return call(service(request).get_settings, group_id)


@router.post(PREFIX+'/groups/{group_id}/settings')
async def configure(request: Request, group_id: str):
    data = await body(request,'chat-settings')
    return await run_in_threadpool(call, service(request).configure, group_id, data)


@router.post(PREFIX+'/groups/{group_id}/send', status_code=201)
async def send(request: Request, group_id: str, channel: str, participant_id: str|None=None):
    data = await body(request,'chat-send')
    return await run_in_threadpool(call, service(request).trainer, group_id, 'send',
                                    channel=channel, participant_id=participant_id, value=data)


@router.post(PREFIX+'/groups/{group_id}/read')
async def read(request: Request, group_id: str, channel: str, participant_id: str|None=None):
    data = await body(request,'chat-read')
    return await run_in_threadpool(call, service(request).trainer, group_id, 'read',
                                    channel=channel, participant_id=participant_id, value=data)
