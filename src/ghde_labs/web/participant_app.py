"""Participant transport with a distinct path-scoped credential for every session."""
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from .app import STATIC_DIR, TEMPLATES_DIR
from .i18n import participant_context, catalog_script
from .routes.groups import body
from .routes.messaging import call as chat_call
from ..application.participant_access import AccessDenied, session_scope

LEGACY_COOKIE = 'ghde_participant_v1'
COOKIE = 'ghde_participant_v2'
PREFIX = '/participant'
SCOPED = PREFIX + '/s/{session_id}'


def checked_scope(session_id):
    try:
        return session_scope(session_id)
    except AccessDenied as exc:
        raise HTTPException(404, 'Unknown participant session') from exc


def create_participant_app(access):
    deployment = access.deployment
    app = FastAPI(title='GHDE-Labs Participant Portal', docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[deployment.hostname])
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR), context_processors=[participant_context])
    app.add_api_route(PREFIX + '/i18n/messages.js', catalog_script, methods=['GET'], include_in_schema=False)
    app.mount(PREFIX + '/i18n-static', StaticFiles(directory=str(STATIC_DIR / 'i18n')), name='participant_i18n')
    app.mount(PREFIX + '/static', StaticFiles(directory=str(STATIC_DIR / 'participant')), name='participant_static')

    @app.middleware('http')
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
            'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
            'Content-Security-Policy':"default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'self'; script-src 'self'; style-src 'self'"})
        return response

    @app.get('/_ghde/health')
    def health():
        return {'service': 'ghde-participant', 'mode': deployment.mode}

    @app.get('/')
    def root(): return RedirectResponse(PREFIX + '/')

    @app.get(PREFIX + '/')
    def page(request: Request):
        return templates.TemplateResponse(request=request, name='participant_portal.html', context={'gateway_enabled':deployment.gateway})

    @app.get(SCOPED + '/')
    def session_page(request: Request, session_id: str):
        checked_scope(session_id)
        return page(request)

    async def activate_invitation(request, expected_session_id=None):
        data = await body(request, 'participant-activate')
        try:
            token, ttl, sid = await run_in_threadpool(access.activate_scoped, data.get('token'), expected_session_id)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invalid or expired invitation') from exc
        path = session_scope(sid) + '/'
        response = JSONResponse({'activated':True,'session_id':sid,'path':path})
        # Same host, different URL path and no unscoped fallback.
        response.set_cookie(COOKIE, token, max_age=ttl, httponly=True, samesite='strict', path=path, secure=deployment.secure)
        response.delete_cookie(LEGACY_COOKIE,path=PREFIX,httponly=True,samesite='strict',secure=deployment.secure)
        return response

    @app.post(PREFIX + '/api/activate')
    async def legacy_activate(request: Request):
        # An unused invitation issued by an older version can still be activated;
        # the resulting credential is only valid on the scoped portal.
        return await activate_invitation(request)

    @app.post(SCOPED + '/api/activate')
    async def scoped_activate(request: Request, session_id: str):
        checked_scope(session_id)
        return await activate_invitation(request, session_id)

    @app.get(PREFIX + '/api/session')
    def legacy_session():
        raise HTTPException(401, 'Open the individual invitation again; renew if already used')

    @app.post(PREFIX + '/api/launch')
    async def legacy_launch(request: Request):
        await body(request,'gateway-launch')
        raise HTTPException(410,'Legacy portal tab: reopen the individual invitation')

    @app.post(PREFIX + '/api/logout')
    async def legacy_logout(request: Request):
        await body(request,'participant-logout')
        raise HTTPException(410,'Legacy portal tab: close and reopen the individual invitation')

    @app.get(SCOPED + '/api/session')
    def session(request: Request, session_id: str):
        checked_scope(session_id)
        try:
            return access.portal(request.cookies.get(COOKIE), session_id)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.get(SCOPED + '/api/progress')
    def progress(request: Request, session_id: str):
        checked_scope(session_id)
        try:
            return access.progress(request.cookies.get(COOKIE), session_id)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.post(SCOPED + '/api/progress/refresh')
    async def refresh_progress(request: Request, session_id: str):
        checked_scope(session_id)
        data = await body(request, 'participant-progress-refresh')
        if data:
            raise HTTPException(422, 'Progress refresh accepts no parameters')
        try:
            return await run_in_threadpool(access.progress, request.cookies.get(COOKIE), session_id, refresh=True)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.get(SCOPED + '/api/composite-progress')
    def composite_progress(request: Request, session_id: str):
        checked_scope(session_id)
        try:
            return access.composite_progress(request.cookies.get(COOKIE), session_id)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.post(SCOPED + '/api/composite-progress/refresh')
    async def refresh_composite_progress(request: Request, session_id: str):
        checked_scope(session_id)
        data=await body(request, 'participant-composite-progress-refresh')
        if data:raise HTTPException(422, 'Progress refresh accepts no parameters')
        try:
            return await run_in_threadpool(access.composite_progress,request.cookies.get(COOKIE),session_id,refresh=True)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.get(SCOPED + '/api/activities')
    def activities(request: Request, session_id: str):
        checked_scope(session_id)
        try:
            return access.activities(request.cookies.get(COOKIE), session_id)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    @app.get(SCOPED + '/api/evaluation')
    def evaluation(request: Request, session_id: str, offset: int = 0):
        checked_scope(session_id)
        if not 0 <= offset <= 1000000:
            raise HTTPException(422, 'Invalid history offset')
        try:
            return access.evaluation(request.cookies.get(COOKIE), session_id, offset)
        except AccessDenied as exc:
            raise HTTPException(401, 'Invitation or valid access required for this session') from exc

    from .routes.participant_transfer import install_transfer_routes
    install_transfer_routes(app,access,SCOPED,COOKIE,checked_scope)

    def review_request_call(request,session_id,operation='list',data=None,request_id=None):
        checked_scope(session_id)
        try:
            return access.review_requests(request.cookies.get(COOKIE),session_id,operation,data,request_id)
        except AccessDenied as exc:
            raise HTTPException(401,'Invitation or valid access required for this session') from exc
        except (ValueError,OSError) as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get(SCOPED+'/api/evaluation-requests')
    def review_requests(request:Request,session_id:str):
        return review_request_call(request,session_id)

    @app.post(SCOPED+'/api/evaluation-requests',status_code=201)
    async def submit_review_request(request:Request,session_id:str):
        data=await body(request,'participant-evaluation-request')
        return await run_in_threadpool(review_request_call,request,session_id,'submit',data)

    @app.post(SCOPED+'/api/evaluation-requests/{request_id}/cancel')
    async def cancel_review_request(request:Request,session_id:str,request_id:str):
        data=await body(request,'participant-evaluation-request-cancel')
        return await run_in_threadpool(review_request_call,request,session_id,'cancel',data,request_id)

    def chat(request, session_id, operation, **kwargs):
        checked_scope(session_id)
        if access.messaging is None:
            raise HTTPException(503, 'Messaging not configured')
        return chat_call(access.messaging.participant, request.cookies.get(COOKIE), session_id, operation, **kwargs)

    @app.get(SCOPED + '/api/chat')
    def chat_conversations(request: Request, session_id: str):
        return chat(request, session_id, 'conversations')

    @app.get(SCOPED + '/api/chat/history')
    def chat_history(request: Request, session_id: str, channel: str, before: int|None=None):
        return chat(request, session_id, 'history', channel=channel, before=before)

    @app.post(SCOPED + '/api/chat/send', status_code=201)
    async def chat_send(request: Request, session_id: str, channel: str):
        data = await body(request,'chat-send')
        return await run_in_threadpool(chat, request, session_id, 'send', channel=channel, value=data)

    @app.post(SCOPED + '/api/chat/read')
    async def chat_read(request: Request, session_id: str, channel: str):
        data = await body(request,'chat-read')
        return await run_in_threadpool(chat, request, session_id, 'read', channel=channel, value=data)

    @app.post(SCOPED + '/api/logout')
    async def logout(request: Request, session_id: str):
        path = checked_scope(session_id) + '/'
        await body(request, 'participant-logout')
        await run_in_threadpool(access.logout, request.cookies.get(COOKIE), session_id)
        response = JSONResponse({'signed_out':True})
        response.delete_cookie(COOKIE, path=path, httponly=True, samesite='strict', secure=deployment.secure)
        return response

    if deployment.gateway:
        from .gateway import GatewayRouter
        router = GatewayRouter(app, access, deployment)

        @app.post(SCOPED + '/api/launch')
        async def launch(request: Request, session_id: str):
            checked_scope(session_id)
            data = await body(request, 'gateway-launch')
            try:
                url = await run_in_threadpool(router.gateway.launch, request.cookies.get(COOKIE), data.get('endpoint'), session_id)
            except (ValueError, OSError) as exc:
                raise HTTPException(403, 'Application unavailable or access denied for this session') from exc
            return {'url': url}

        return router
    return app
