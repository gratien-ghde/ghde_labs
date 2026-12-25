"""Session-scoped file transfer API. No paths, runtime targets or evaluator rules from clients."""
import re
import asyncio
import time
import logging
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from fastapi import Request, HTTPException
from starlette.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from .catalog_management import require_write
from .groups import body
from ...application.workspace_transfer import MAX_ARCHIVE, TransferRejected
from ...application.participant_access import AccessDenied

logger=logging.getLogger(__name__)


def install_transfer_routes(app, access, scoped, cookie, checked_scope):
    slots=BoundedSemaphore(2)

    def authorize(request,sid):
        checked_scope(sid)
        try:access.transfer_authorize(request.cookies.get(cookie),sid)
        except AccessDenied as exc:raise HTTPException(401,'Invitation valide requise') from exc

    def execute(request,sid,operation,**kwargs):
        try:
            return access.transfer(request.cookies.get(cookie),sid,operation,**kwargs)
        except AccessDenied as exc:
            raise HTTPException(401,'Invitation valide requise') from exc
        except TransferRejected as exc:
            raise HTTPException(422,str(exc)) from exc
        except (ValueError,OSError,sqlite3.Error) as exc:
            # Do not reveal server paths or runtime errors to participants or logs.
            logger.warning('Participant transfer %s failed (%s)',operation,type(exc).__name__)
            raise HTTPException(422,'Transfert impossible côté serveur. Consultez le journal du portail (opération '+operation+').') from exc

    class TransferFileResponse(FileResponse):
        def __init__(self,result):
            self.temp,path,filename=result
            super().__init__(path,filename=filename,media_type='application/json' if filename.endswith('.json') else 'application/zip',
                             headers={'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
        async def __call__(self,scope,receive,send):
            try:await super().__call__(scope,receive,send)
            finally:
                try:self.temp.cleanup()
                finally:slots.release()

    def attach(result):
        try:return TransferFileResponse(result)
        except BaseException:
            result[0].cleanup()
            raise

    @app.post(scoped+'/api/files/export/{kind}')
    async def export_files(request:Request,session_id:str,kind:str):
        authorize(request,session_id)
        if kind not in ('workspace','resources','corrections','all'):raise HTTPException(404,'Export inconnu')
        if await body(request,'participant-files-export'):raise HTTPException(422,'Aucun paramètre attendu')
        if not slots.acquire(blocking=False):raise HTTPException(429,'Transfert occupé ; réessayez')
        try:return attach(await run_in_threadpool(execute,request,session_id,kind))
        except BaseException:slots.release();raise

    @app.post(scoped+'/api/evaluation/{evaluation_id}/deliverables')
    async def export_deliverables(request:Request,session_id:str,evaluation_id:str):
        authorize(request,session_id)
        if await body(request,'participant-deliverables-export'):raise HTTPException(422,'Aucun paramètre attendu')
        if not slots.acquire(blocking=False):raise HTTPException(429,'Transfert occupé ; réessayez')
        try:return attach(await run_in_threadpool(execute,request,session_id,'deliverables',evaluation_id=evaluation_id))
        except BaseException:slots.release();raise

    @app.post(scoped+'/api/evaluation/{evaluation_id}/data')
    async def export_evaluation_data(request:Request,session_id:str,evaluation_id:str):
        authorize(request,session_id)
        if await body(request,'participant-evaluation-data-export'):raise HTTPException(422,'Aucun paramètre attendu')
        if not slots.acquire(blocking=False):raise HTTPException(429,'Transfert occupé ; réessayez')
        try:return attach(await run_in_threadpool(execute,request,session_id,'evaluation-data',evaluation_id=evaluation_id))
        except BaseException:slots.release();raise

    @app.post(scoped+'/api/files/import/{operation}')
    async def import_archive(request:Request,session_id:str,operation:str):
        authorize(request,session_id)
        if operation not in ('preview','restore'):raise HTTPException(404,'Opération inconnue')
        require_write(request,'participant-files-'+operation)
        if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/zip':
            raise HTTPException(415,'Archive ZIP requise')
        if request.headers.get('content-encoding','identity').lower()!='identity':
            raise HTTPException(415,'Transport compressé non accepté')
        size=request.headers.get('content-length')
        if not size or not size.isascii() or not size.isdigit() or len(size)>12:
            raise HTTPException(411,'Taille de l’archive requise')
        size=int(size)
        if not 0<size<=MAX_ARCHIVE:raise HTTPException(413,'Archive supérieure à 116 Mio ou vide')
        confirmation=None
        if operation=='restore':
            confirmation=(request.headers.get('x-ghde-archive-sha256',''),request.headers.get('x-ghde-workspace-revision',''))
            if not all(re.fullmatch('[a-f0-9]{64}',v) for v in confirmation):
                raise HTTPException(422,'Prévisualisation requise')
        if not slots.acquire(blocking=False):raise HTTPException(429,'Transfert occupé ; réessayez')
        try:
            with TemporaryDirectory(prefix='ghde-participant-upload-') as temp:
                path=Path(temp)/'workspace.zip';received=0;deadline=time.monotonic()+180
                with path.open('xb') as output:
                    chunks=request.stream().__aiter__()
                    while True:
                        try:chunk=await asyncio.wait_for(chunks.__anext__(),timeout=max(.01,deadline-time.monotonic()))
                        except StopAsyncIteration:break
                        except asyncio.TimeoutError as exc:raise HTTPException(408,'Durée de transfert dépassée') from exc
                        received+=len(chunk)
                        if received>size or time.monotonic()>deadline:
                            raise HTTPException(413,'Taille ou durée de transfert dépassée')
                        output.write(chunk)
                if received!=size:raise HTTPException(400,'Archive incomplète')
                authorize(request,session_id)
                return await run_in_threadpool(execute,request,session_id,operation,source=path,confirmation=confirmation)
        finally:slots.release()
