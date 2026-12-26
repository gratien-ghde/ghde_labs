"""Private, same-origin evaluation API. Participant transport is separate."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
import json
from starlette.concurrency import run_in_threadpool
from .learning import service, call
from .catalog_management import operations
from .groups import body

router=APIRouter()
BASE='/api/v1/evaluation'


def engine(request):
    return service(request).evaluation


@router.get(BASE+'/labs/{lab_id}')
def lab(request:Request,lab_id:str,evaluation_id:str|None=None):
    return call(engine(request).lab,lab_id,evaluation_id)


@router.post(BASE+'/labs/{lab_id}')
async def configure_lab(request:Request,lab_id:str,evaluation_id:str|None=None):
    data=await body(request,'evaluation-configure')
    return await run_in_threadpool(call,engine(request).configure_lab,lab_id,data,evaluation_id)


@router.get(BASE+'/sessions/{session_id}/configuration')
def session_rule(request:Request,session_id:str,evaluation_id:str|None=None):
    return call(engine(request).session_rule,session_id,evaluation_id)


@router.post(BASE+'/sessions/{session_id}/configuration')
async def configure_session(request:Request,session_id:str,evaluation_id:str|None=None):
    data=await body(request,'evaluation-configure')
    return await run_in_threadpool(call,engine(request).configure_session,session_id,data,evaluation_id)


@router.get(BASE+'/groups/{group_id}/labs/{lab_id}')
def scope(request:Request,group_id:str,lab_id:str,evaluation_id:str|None=None):
    return call(engine(request).scope,group_id,lab_id,evaluation_id)


@router.get(BASE+'/sessions/{session_id}/workspace/{evaluation_id}')
def participant_workspace(request:Request,session_id:str,evaluation_id:str):
    return call(engine(request).participant_workspace,session_id,evaluation_id)


@router.get(BASE+'/sessions/{session_id}/workspace/{evaluation_id}/catalogue')
def configuration_catalogue(request:Request,session_id:str,evaluation_id:str):
    return call(engine(request).configuration_catalogue,session_id,evaluation_id)


@router.get(BASE+'/sessions/{session_id}/workspace/{evaluation_id}/observation')
def last_observation(request:Request,session_id:str,evaluation_id:str):
    return call(engine(request).last_observation,session_id,evaluation_id)


@router.post(BASE+'/sessions/{session_id}/workspace/{evaluation_id}/data')
async def collect_data(request:Request,session_id:str,evaluation_id:str):
    data=await body(request,'evaluation-collect-data')
    fmt,payload=await run_in_threadpool(call,engine(request).collect_data,session_id,evaluation_id,data)
    if fmt=='zip':
        from ...application.deliverable_export import export_deliverables
        from .learning import download
        return download(await run_in_threadpool(call,export_deliverables,engine(request).learning,payload))
    elif fmt=='json':
        content=json.dumps(payload,ensure_ascii=False,indent=2)
    else:
        raise HTTPException(422,'Unsupported evaluation data format')
    # Only validated server-side identifiers enter the attachment name.
    from ...learning.evaluation.models import identifier
    filename='evaluation-'+identifier(evaluation_id)+'-'+identifier(session_id)+'.'+fmt
    return Response(content=content,media_type='application/octet-stream',
                    headers={'Content-Disposition':f'attachment; filename="{filename}"',
                             'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})


@router.get(BASE+'/sessions/{session_id}/results')
def history(request:Request,session_id:str,offset:int=0):
    return call(engine(request).history,session_id,offset)


@router.get(BASE+'/sessions/{session_id}/results/{result_id}')
def detail(request:Request,session_id:str,result_id:str):
    return call(engine(request).detail,session_id,result_id)


@router.post(BASE+'/evaluate',status_code=202)
async def evaluate(request:Request):
    data=await body(request,'evaluation-run')
    svc=engine(request)
    await run_in_threadpool(call,svc.check_targets,data)
    return call(operations(request).submit,'LEARNING_EVALUATE',data['group_id'],lambda log:svc.evaluate(data,log))


@router.post(BASE+'/sessions/{session_id}/results/{result_id}/{action}')
async def transition(request:Request,session_id:str,result_id:str,action:str):
    state={'validate':'validated','publish':'published','publish-partial':'partial_published'}.get(action)
    if state is None:raise HTTPException(404,'Unknown evaluation action')
    data=await body(request,'evaluation-'+action)
    return await run_in_threadpool(call,engine(request).transition,session_id,result_id,state,data)


@router.get(BASE+'/sessions/{session_id}/manual-results')
def manual_form(request:Request,session_id:str,evaluation_id:str|None=None,request_id:str|None=None):
    return call(engine(request).manual_form,session_id,evaluation_id,request_id)


@router.post(BASE+'/sessions/{session_id}/manual-results')
async def save_manual(request:Request,session_id:str,evaluation_id:str|None=None):
    data=await body(request,'evaluation-manual-save')
    return await run_in_threadpool(call,engine(request).save_manual,session_id,data,evaluation_id)

@router.get(BASE+'/labs/{lab_id}/instances')
def lab_instances(request:Request,lab_id:str):
    return call(engine(request).lab_instances,lab_id)


@router.get(BASE+'/sessions/{session_id}/policies/{evaluation_id}')
def workflow_policy(request:Request,session_id:str,evaluation_id:str):
    return call(service(request).policies.view,session_id,evaluation_id)


@router.post(BASE+'/sessions/{session_id}/policies/{evaluation_id}')
async def configure_workflow_policy(request:Request,session_id:str,evaluation_id:str):
    from ...application.evaluation_policy import PolicyConflict
    data=await body(request,'evaluation-policy-configure')
    try:
        return await run_in_threadpool(service(request).policies.configure,session_id,evaluation_id,data)
    except PolicyConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    except (ValueError,OSError) as exc:
        raise HTTPException(422,str(exc)) from exc


@router.get(BASE+'/sessions/{session_id}/policies/{evaluation_id}/history')
def workflow_policy_history(request:Request,session_id:str,evaluation_id:str):
    return call(service(request).policies.history,session_id,evaluation_id)


@router.get(BASE+'/sessions/{session_id}/selection')
def selection(request:Request,session_id:str):
    return call(engine(request).session_selection,session_id)


@router.post(BASE+'/sessions/{session_id}/selection')
async def configure_selection(request:Request,session_id:str):
    data=await body(request,'evaluation-selection')
    return await run_in_threadpool(call,engine(request).configure_selection,session_id,data)


@router.get(BASE+'/groups/{group_id}/labs/{lab_id}/composite-progress')
def composite_scope(request:Request,group_id:str,lab_id:str):
    return call(service(request).composite_progress,group_id,lab_id)


@router.get(BASE+'/sessions/{session_id}/progress-weights')
def progress_weights(request:Request,session_id:str):
    return call(service(request).composite.configuration,session_id)


@router.post(BASE+'/sessions/{session_id}/progress-weights')
async def configure_progress_weights(request:Request,session_id:str):
    data=await body(request,'progress-weights-configure')
    return await run_in_threadpool(call,service(request).composite.configure,session_id,data)


@router.get(BASE+'/groups/{group_id}/labs/{lab_id}/composite-grades')
def composite_grades(request:Request,group_id:str,lab_id:str):
    return call(service(request).composite_grades,group_id,lab_id)


@router.get(BASE+'/sessions/{session_id}/grade-weights')
def grade_weights(request:Request,session_id:str):
    return call(service(request).grading.configuration,session_id)


@router.post(BASE+'/sessions/{session_id}/grade-weights')
async def configure_grade_weights(request:Request,session_id:str):
    data=await body(request,'grade-weights-configure')
    return await run_in_threadpool(call,service(request).grading.configure,session_id,data)


@router.get(BASE+'/requests/summary')
def requests_summary(request:Request):
    svc=service(request).evaluation_requests
    return svc.queue(summary=True)


@router.get(BASE+'/requests')
def requests_queue(request:Request,session_id:str|None=None):
    return service(request).evaluation_requests.queue(session_id=session_id)


@router.post(BASE+'/requests/{session_id}/{request_id}/{action}')
async def request_transition(request:Request,session_id:str,request_id:str,action:str):
    if action not in ('review','complete','cancel'):
        raise HTTPException(404,'Unknown request action')
    data=await body(request,'evaluation-request-'+action)
    return await run_in_threadpool(call,service(request).evaluation_requests.transition,session_id,request_id,action,data)
