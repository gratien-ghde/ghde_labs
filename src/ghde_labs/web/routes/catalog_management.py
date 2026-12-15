"""Versioned HTTP transport for catalogue use cases; no infrastructure access."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from ...application.catalog_management import LabNotFound, BuildUnavailable
from ...application.operations import OperationBusy, OperationNotFound

router = APIRouter()


def service(request):
    value = request.app.state.catalog_management
    if value is None:
        raise HTTPException(503, 'Catalogue management not configured')
    return value


def operations(request):
    value = request.app.state.operations
    if value is None:
        raise HTTPException(503, 'Operation service not configured')
    return value


def call(fn, *args):
    try:
        return fn(*args)
    except (LabNotFound, OperationNotFound) as exc:
        raise HTTPException(404, str(exc)) from exc
    except (BuildUnavailable, OperationBusy) as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/labs/{lab_id}', response_class=HTMLResponse)
def lab_page(request: Request, lab_id: str):
    # Browser loads the data exclusively through the versioned API.
    return request.app.state.templates.TemplateResponse(request=request, name='lab_detail.html',
        context={'active_page': 'labs', 'lab_id': lab_id})


@router.get('/api/v1/labs/{lab_id}')
def detail(request: Request, lab_id: str):
    return call(service(request).detail, lab_id)


@router.get('/api/v1/labs/{lab_id}/manifest')
def manifest(request: Request, lab_id: str):
    return call(service(request).manifest, lab_id)


@router.get('/api/v1/labs/{lab_id}/images')
def images(request: Request, lab_id: str):
    return call(service(request).images, lab_id)


def require_write(request, action):
    expected = f'{request.url.scheme}://{request.headers.get("host", "")}'
    if request.headers.get('origin') != expected or request.headers.get('x-ghde-action') != action:
        raise HTTPException(403, 'Same-origin administration request required')


def submit_action(request, lab_id, action, service_name=None):
    require_write(request, action)
    svc = service(request)
    call(svc.check_action, lab_id, action, service_name)
    return call(operations(request).submit, 'LAB_' + action.upper(), lab_id,
                lambda log: svc.execute(lab_id, action, log, service_name))


@router.post('/api/v1/labs/{lab_id}/prepare', status_code=202)
def prepare(request: Request, lab_id: str):
    return submit_action(request, lab_id, 'prepare')


@router.post('/api/v1/labs/{lab_id}/pull', status_code=202)
def pull_missing(request: Request, lab_id: str):
    return submit_action(request, lab_id, 'pull_missing')


@router.post('/api/v1/labs/{lab_id}/images/{service_name}/pull', status_code=202)
def pull_image(request: Request, lab_id: str, service_name: str):
    return submit_action(request, lab_id, 'pull', service_name)


@router.post('/api/v1/labs/{lab_id}/images/{service_name}/rebuild', status_code=202)
def rebuild_image(request: Request, lab_id: str, service_name: str):
    return submit_action(request, lab_id, 'rebuild', service_name)


@router.post('/api/v1/labs/{lab_id}/build', status_code=202)
def build(request: Request, lab_id: str):
    # Local-only browser write boundary; no CORS, no cross-origin or simple form writes.
    require_write(request, 'build')
    svc = service(request)
    ops = operations(request)
    call(svc.check_build, lab_id)
    return call(ops.submit, 'LAB_BUILD', lab_id, lambda log: svc.build(lab_id, log))


@router.get('/api/v1/operations')
def list_operations(request: Request, target: str | None = None):
    return {'operations': operations(request).list(target), 'retention': 'PROCESS_LOCAL'}


@router.get('/api/v1/operations/{operation_id}')
def get_operation(request: Request, operation_id: str):
    return call(operations(request).get, operation_id)


@router.get('/api/v1/operations/{operation_id}/logs')
def logs(request: Request, operation_id: str):
    return {'id': operation_id, 'logs': call(operations(request).logs, operation_id)}
