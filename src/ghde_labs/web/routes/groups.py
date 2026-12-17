"""Same-origin JSON API; no access to storage or Docker."""
import json
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.concurrency import run_in_threadpool
from ...application.group_management import GroupConflict, GroupNotFound
from .catalog_management import require_write
from ...learning.assignments import AssignmentConflict

router = APIRouter()
MAX_BODY = 2 * 1024 * 1024


def service(request):
    svc = request.app.state.group_management
    if svc is None:
        raise HTTPException(503, 'Group management not configured')
    return svc


def call(fn, *args):
    try:
        return fn(*args)
    except GroupNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except (GroupConflict, AssignmentConflict) as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f'Invalid JSON constant: {value}')


async def body(request, action):
    require_write(request, action)
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise HTTPException(415, 'application/json required')
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BODY:
            raise HTTPException(413, 'JSON exceeds 2 MiB')
    try:
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(422, 'Invalid JSON: ' + str(exc)) from exc
    if not isinstance(data, dict):
        raise HTTPException(422, 'JSON object required')
    return data


@router.get('/groups', response_class=HTMLResponse)
def page(request: Request):
    return request.app.state.templates.TemplateResponse(request=request, name='groups.html', context={'active_page': 'groups'})


@router.get('/api/v1/groups')
def list_groups(request: Request, include_archived: bool=False):
    return call(service(request).list, include_archived)


@router.post('/api/v1/groups', status_code=201)
async def create_group(request: Request):
    data = await body(request, 'group-create')
    return await run_in_threadpool(call, service(request).create, data)


@router.post('/api/v1/groups/import/preview')
async def preview(request: Request):
    data = await body(request, 'group-preview')
    return await run_in_threadpool(call, service(request).import_group, data, True)


@router.post('/api/v1/groups/import')
async def import_group(request: Request):
    data = await body(request, 'group-import')
    return await run_in_threadpool(call, service(request).import_group, data, False)


@router.get('/api/v1/groups/appsec/catalogue')
def appsec_catalogue(request: Request):
    return call(service(request).appsec_catalogue)


@router.post('/api/v1/groups/{group_id}/appsec/preset')
async def appsec_preset(request: Request,group_id: str):
    data=await body(request,'appsec-preset')
    return await run_in_threadpool(call,service(request).save_appsec_group,group_id,data)


@router.post('/api/v1/groups/{group_id}/appsec/assign')
async def appsec_assign_group(request: Request,group_id: str):
    data=await body(request,'appsec-assign-group')
    if data != {'confirmed':True}:raise HTTPException(422,'Confirm group assignment')
    return await run_in_threadpool(call,service(request).assign_appsec_group,group_id)


@router.post('/api/v1/groups/{group_id}/participants/{participant_id}/appsec')
async def appsec_session(request: Request,group_id: str,participant_id: str):
    data=await body(request,'appsec-session')
    return await run_in_threadpool(call,service(request).save_appsec_session,group_id,participant_id,data)


@router.get('/api/v1/groups/{group_id}')
def detail(request: Request, group_id: str, include_archived: bool=False):
    return call(service(request).detail, group_id, include_archived)


@router.patch('/api/v1/groups/{group_id}')
async def rename_group(request: Request, group_id: str):
    data = await body(request, 'group-rename')
    return await run_in_threadpool(call, service(request).rename, group_id, data)


@router.delete('/api/v1/groups/{group_id}')
def delete_group(request: Request, group_id: str):
    require_write(request, 'group-delete')
    return call(service(request).delete, group_id)


@router.post('/api/v1/groups/{group_id}/participants', status_code=201)
async def add_participant(request: Request, group_id: str):
    data = await body(request, 'participant-add')
    return await run_in_threadpool(call, service(request).add_participant, group_id, data)


@router.patch('/api/v1/groups/{group_id}/participants/{participant_id}')
async def rename_participant(request: Request, group_id: str, participant_id: str):
    data = await body(request, 'participant-rename')
    return await run_in_threadpool(call, service(request).rename_participant, group_id, participant_id, data)


@router.delete('/api/v1/groups/{group_id}/participants/{participant_id}')
def remove_participant(request: Request, group_id: str, participant_id: str):
    require_write(request, 'participant-remove')
    return call(service(request).remove_participant, group_id, participant_id)


@router.post('/api/v1/groups/{group_id}/participants/{participant_id}/labs')
async def assign(request: Request, group_id: str, participant_id: str):
    data = await body(request, 'participant-assign')
    return await run_in_threadpool(call, service(request).assign, group_id, participant_id, data)


@router.get('/api/v1/labs/{lab_id}/learning-options')
def learning_options(request: Request,lab_id:str):
    return call(service(request).learning_options,lab_id)


@router.get('/api/v1/groups/{group_id}/assignments/{session_id}/history')
def assignment_history(request: Request,group_id:str,session_id:str):
    return call(service(request).learning_history,group_id,session_id)


@router.post('/api/v1/groups/{group_id}/learning-configurations')
async def configure_learning(request: Request,group_id:str):
    data=await body(request,'learning-configure')
    return await run_in_threadpool(call,service(request).configure_learning,group_id,data)


@router.post('/api/v1/groups/{group_id}/learning-assignments')
async def assign_learning(request: Request,group_id:str):
    data=await body(request,'learning-assign')
    return await run_in_threadpool(call,service(request).assign_learning_batch,group_id,data)


@router.post('/api/v1/groups/{group_id}/assignments/{session_id}/withdraw')
async def withdraw(request: Request,group_id:str,session_id:str):
    data=await body(request,'lab-withdraw')
    return await run_in_threadpool(call,service(request).withdraw_lab,group_id,session_id,data)


@router.post('/api/v1/groups/{group_id}/assignments/{session_id}/restore')
async def restore(request: Request,group_id:str,session_id:str):
    data=await body(request,'lab-restore')
    return await run_in_threadpool(call,service(request).withdraw_lab,group_id,session_id,data,True)
