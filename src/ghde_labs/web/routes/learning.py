"""Private dashboard learning API; no participant routes or client-controlled disk paths."""
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from ...application.operations import OperationBusy
from .catalog_management import operations, require_write
from ...learning.exchange import MAX_WIRE_BYTES, MEDIA_TYPE
from .groups import body

router = APIRouter()
BASE = '/api/v1/learning'


def service(request):
    svc = request.app.state.learning_management
    if svc is None:
        raise HTTPException(503, 'Learning management not configured')
    return svc


def call(fn, *args):
    try:
        return fn(*args)
    except OperationBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


def download(result):
    temp, path, filename = result
    # Always attachment/octet-stream; collected bytes are untrusted, not renderable web pages.
    return FileResponse(path, filename=filename, media_type='application/octet-stream',
                        background=BackgroundTask(temp.cleanup),
                        headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store'})


@router.get('/learning', response_class=HTMLResponse)
def page(request: Request):
    return request.app.state.templates.TemplateResponse(request=request, name='learning.html',
        context={'active_page': 'learning'})


@router.post(BASE + '/juice-catalogue/refresh')
async def refresh_juice_catalogue(request: Request):
    data=await body(request,'learning-juice-catalogue')
    if data:raise HTTPException(422,'No client-supplied catalogue target accepted')
    return await run_in_threadpool(call,service(request).refresh_juice_catalogue)


@router.get(BASE + '/groups/{group_id}/labs/{lab_id}/pedagogical-progress')
def pedagogical_progress(request: Request,group_id:str,lab_id:str):
    return call(service(request).pedagogical_progress,group_id,lab_id)


@router.get(BASE + '/groups/{group_id}/labs/{lab_id}')
def overview(request: Request, group_id: str, lab_id: str):
    return call(service(request).overview, group_id, lab_id)


@router.get(BASE + '/groups/{group_id}/labs/{lab_id}/artifacts')
def artifacts(request: Request, group_id: str, lab_id: str, session_id: str | None = None, page: int = 1):
    return call(service(request).artifacts, group_id, lab_id, session_id, page)


@router.get(BASE + '/groups/{group_id}/labs/{lab_id}/corrections')
def corrections(request: Request, group_id: str, lab_id: str):
    return call(service(request).correction_files, group_id, lab_id)


@router.get(BASE + '/sessions/{session_id}')
def session(request: Request, session_id: str):
    return call(service(request).session, session_id)


@router.get(BASE + '/sessions/{session_id}/activities')
def activities(request: Request, session_id: str):
    return call(service(request).activities.view, session_id)


@router.post(BASE + '/sessions/{session_id}/activities')
async def configure_activities(request: Request, session_id: str):
    from ...application.pedagogy import ActivityConflict
    data = await body(request, 'learning-activities-configure')
    try:
        return await run_in_threadpool(service(request).activities.configure, session_id, data)
    except ActivityConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get(BASE + '/sessions/{session_id}/activities/history')
def activity_history(request: Request, session_id: str):
    return call(service(request).activities.history, session_id)


@router.get(BASE + '/sessions/{session_id}/attempts/{attempt_id}')
def attempt(request: Request, session_id: str, attempt_id: str):
    return call(service(request).attempt, session_id, attempt_id)


@router.get(BASE + '/groups/{group_id}/labs/{lab_id}/progress/{exercise_id}')
def progress(request: Request, group_id: str, lab_id: str, exercise_id: str):
    return call(service(request).progress, group_id, lab_id, exercise_id)


@router.get(BASE + '/sessions/{session_id}/attempts/{attempt_id}/progress')
def progress_detail(request: Request, session_id: str, attempt_id: str):
    return call(service(request).progress_detail, session_id, attempt_id)


@router.post(BASE + '/progress/export')
async def export_progress(request: Request):
    data = await body(request, 'learning-progress-export')
    return download(await run_in_threadpool(call, service(request).progress_export, data))


@router.get(BASE + '/sessions/{session_id}/artifacts/{artifact_id}/download')
def artifact(request: Request, session_id: str, artifact_id: str):
    return download(call(service(request).individual_export, session_id, artifact_id))


@router.post(BASE + '/export')
async def export(request: Request):
    data = await body(request, 'learning-export')
    return download(await run_in_threadpool(call, service(request).bundle_export, data))


@router.post(BASE + '/archive/pedagogical/export')
async def export_pedagogical_archive(request: Request):
    data = await body(request, 'learning-pedagogical-archive-export')
    return download(await run_in_threadpool(call, service(request).pedagogical_archive_export, data))


@router.post(BASE + '/archive/export')
async def export_archive(request: Request):
    data = await body(request, 'learning-archive-export')
    return download(await run_in_threadpool(call, service(request).archive_export, data))


@router.post(BASE + '/archive/evaluations/export')
async def export_evaluation_history(request: Request):
    data = await body(request, 'learning-evaluation-history-export')
    return download(await run_in_threadpool(call, service(request).evaluation_history_export, data))


@router.post(BASE + '/groups/{group_id}/labs/{lab_id}/archive/import')
async def import_archive(request: Request, group_id: str, lab_id: str):
    from ...application.learning_archive import MAX_WIRE
    require_write(request, 'learning-archive-import')
    if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/zip':
        raise HTTPException(415, 'Learning archive ZIP required')
    with TemporaryDirectory(prefix='ghde-archive-upload-') as tmp:
        wire=Path(tmp)/'archive.zip'
        size=0
        with wire.open('xb') as out:
            async for chunk in request.stream():
                size+=len(chunk)
                if size>MAX_WIRE:
                    raise HTTPException(413, 'Archive upload exceeds limit')
                await run_in_threadpool(out.write,chunk)
        return await run_in_threadpool(call, service(request).archive_import, wire, group_id, lab_id)


@router.post(BASE + '/sessions/{session_id}/artifacts/{artifact_id}/delete')
async def delete_artifact(request: Request, session_id: str, artifact_id: str):
    data=await body(request,'learning-artifact-delete')
    if data != {'confirmed': True}:
        raise HTTPException(422,'Confirm artifact deletion')
    return await run_in_threadpool(call,service(request).delete_artifact,session_id,artifact_id)


@router.post(BASE + '/collect', status_code=202)
async def collect(request: Request):
    data = await body(request, 'learning-collect')
    svc = service(request)
    await run_in_threadpool(call, svc.check_collection, data)
    return call(operations(request).submit, 'LEARNING_COLLECT', data['group_id'],lambda log: svc.collect(data,log))


@router.post(BASE + '/workspaces/collect', status_code=202)
async def collect_workspaces(request: Request):
    data = await body(request, 'learning-workspace-collect')
    svc = service(request)
    await run_in_threadpool(call, svc._targets, data, True)
    return call(operations(request).submit, 'LEARNING_WORKSPACE_COLLECT', data['group_id'],
                lambda log: svc.collect_workspaces(data, log))


@router.post(BASE + '/workspaces/export')
async def export_workspaces(request: Request):
    data = await body(request, 'learning-workspace-export')
    return download(await run_in_threadpool(call, service(request).workspace_export, data))


@router.post(BASE + '/corrections/release', status_code=202)
async def release(request: Request):
    data = await body(request, 'learning-release')
    svc = service(request)
    await run_in_threadpool(call, svc.check_corrections, data)
    return call(operations(request).submit, 'LEARNING_RELEASE', data['group_id'],
                lambda log: svc.publish(data, log))


@router.post(BASE + '/documents/send', status_code=202)
async def send_documents(request: Request):
    return await _uploaded_delivery(request, correction=False)


@router.post(BASE + '/corrections/upload', status_code=202)
async def upload_corrections(request: Request):
    return await _uploaded_delivery(request, correction=True)


async def _uploaded_delivery(request: Request, *, correction: bool):
    require_write(request, 'learning-upload-corrections' if correction else 'learning-send-documents')
    if request.headers.get('content-type','').split(';')[0].strip().lower() != MEDIA_TYPE:
        raise HTTPException(415, 'GHDE document upload required')
    svc = service(request)
    temp = TemporaryDirectory(prefix='ghde-document-upload-')
    owned_by_job = False
    try:
        stage = Path(temp.name)
        wire = stage / 'upload'
        size = 0
        with wire.open('xb') as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_WIRE_BYTES:
                    raise HTTPException(413, 'Document upload exceeds 100 MiB plus metadata')
                await run_in_threadpool(out.write, chunk)
        data, files = await run_in_threadpool(call, svc.prepare_documents, wire, stage, correction)
        wire.unlink()

        def run(log):
            try:
                return (svc.publish_uploaded_corrections(data, files, stage, log) if correction
                        else svc.send_documents(data, files, log))
            finally:
                temp.cleanup()

        op = call(operations(request).submit, 'LEARNING_RELEASE' if correction else 'LEARNING_SEND_DOCUMENTS',
                  data['group_id'], run)
        owned_by_job = True
        return op
    finally:
        if not owned_by_job:
            temp.cleanup()
