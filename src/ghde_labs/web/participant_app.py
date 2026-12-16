"""Separate local participant transport; no admin router or runtime controls."""
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from .app import STATIC_DIR, TEMPLATES_DIR
from .routes.groups import body
from ..application.participant_access import AccessDenied

COOKIE = 'ghde_participant_v1'
PREFIX = '/participant'


def create_participant_app(access):
    deployment = access.deployment
    app = FastAPI(title='GHDE-Labs Participant Portal (local demo)', docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[deployment.hostname])
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    # Mount dedicated static files only, not admin scripts.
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

    @app.post(PREFIX + '/api/activate')
    async def activate(request: Request):
        data = await body(request, 'participant-activate')
        try: token, ttl = await run_in_threadpool(access.activate, data.get('token'))
        except AccessDenied as exc: raise HTTPException(401, 'Invalid or expired invitation') from exc
        response = JSONResponse({'activated':True})
        # HTTP loopback demo only; Secure cookie mandatory in the future HTTPS deployment.
        response.set_cookie(COOKIE, token, max_age=ttl, httponly=True, samesite='strict', path=PREFIX, secure=deployment.secure)
        return response

    @app.get(PREFIX + '/api/session')
    def session(request: Request):
        try: return access.portal(request.cookies.get(COOKIE))
        except AccessDenied as exc: raise HTTPException(401, 'Invitation or valid access required') from exc

    @app.post(PREFIX + '/api/logout')
    async def logout(request: Request):
        await body(request, 'participant-logout')
        await run_in_threadpool(access.logout, request.cookies.get(COOKIE))
        response = JSONResponse({'signed_out':True})
        response.delete_cookie(COOKIE, path=PREFIX, httponly=True, samesite='strict')
        return response

    if deployment.gateway:
        from .gateway import GatewayRouter
        router = GatewayRouter(app, access, deployment)

        @app.post(PREFIX + '/api/launch')
        async def launch(request: Request):
            data = await body(request, 'gateway-launch')
            try:
                url = await run_in_threadpool(router.gateway.launch, request.cookies.get(COOKIE), data.get('endpoint'))
            except (ValueError, OSError) as exc:
                raise HTTPException(403, 'Application unavailable or access denied') from exc
            return {'url': url}

        return router
    return app
