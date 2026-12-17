"""HTTP/WS transport for application origins. No public Docker ports or user-supplied upstreams."""
import asyncio
import time
from urllib.parse import urlsplit, urljoin
from fastapi import FastAPI, Request, WebSocket, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketDisconnect
from starlette.background import BackgroundTask
from ..application.gateway import GatewayAccess, parse_label, endpoint_id, safe_endpoint
from ..application.participant_access import AccessDenied

COOKIE = 'ghde_gateway_v1'
HOP = {'connection','keep-alive','proxy-authenticate','proxy-authorization','te','trailer','transfer-encoding','upgrade','host','content-length','forwarded','x-real-ip'}
ACTIVATE = '/_ghde/activate'
SCRIPT = """'use strict';(async()=>{const t=location.hash.slice(1);history.replaceState(null,'',location.pathname);try{const r=await fetch('/_ghde/activate',{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':'gateway-activate'},body:JSON.stringify({token:t})});if(!r.ok)throw Error();const d=await r.json();location.replace(d.path);}catch(e){document.getElementById('status').textContent='Access expired. Open the application again from your participant portal.';}})();"""
SEC_HEADERS = {'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY', 'Content-Security-Policy':"default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}


def application_cookie(raw):
    # Strip the gateway credential (and any portal credential) before forwarding.
    return '; '.join(p.strip() for p in raw.split(';') if '=' in p and p.split('=',1)[0].strip().lower() not in (COOKIE,'ghde_participant_v1','ghde_participant_v2'))


def request_headers(headers):
    excluded = HOP | {p.strip().lower() for p in headers.get('connection','').split(',')}
    out = [(k,v) for k,v in headers.items() if k.lower() not in excluded and not k.lower().startswith(('x-forwarded-','sec-websocket-')) and k.lower() not in ('cookie','accept-encoding')]
    cookie = application_cookie(headers.get('cookie',''))
    if cookie: out.append(('cookie',cookie))
    out.append(('accept-encoding','identity'))
    return out


def response_headers(headers, target, origin):
    excluded = HOP | {p.strip().lower() for p in headers.get('connection','').split(',')}
    for k,v in headers.multi_items():
        key = k.lower()
        if key in excluded or key.startswith('access-control-') or key in ('cache-control','clear-site-data','service-worker-allowed','alt-svc'):
            continue
        if key == 'set-cookie':
            # Prevent an upstream from setting domain-wide or reserved authentication cookies.
            parts = v.split(';')
            name = parts[0].split('=',1)[0].strip().lower()
            if name in (COOKIE,'ghde_participant_v1','ghde_participant_v2') or name.startswith('__host-ghde'): continue
            v = ';'.join(p for p in parts if not p.strip().lower().startswith('domain='))
        elif key == 'location':
            resolved = urlsplit(urljoin(target,v))
            if resolved.netloc == urlsplit(target).netloc and resolved.scheme == 'http':
                v = origin + (resolved.path or '/') + (('?' + resolved.query) if resolved.query else '') + (('#'+resolved.fragment) if resolved.fragment else '')
            elif resolved.netloc != urlsplit(origin).netloc or resolved.scheme != urlsplit(origin).scheme:
                # Avoid exposing private upstreams or following arbitrary redirects.
                continue
        yield k,v
    yield 'cache-control','no-store'


def public_origin(scope, deployment):
    host = dict(scope['headers']).get(b'host',b'').decode('latin1')
    suffix = '.' + deployment.app_domain
    port = urlsplit(deployment.public_base_url).port
    expected_suffix = suffix + (f':{port}' if port is not None else '')
    if not host.endswith(expected_suffix): raise AccessDenied('Unknown application host')
    label = host[:-len(expected_suffix)]
    sid, endpoint = parse_label(label)
    return sid, endpoint, deployment.app_origin(label)


def target_url(request, target):
    import httpx
    # raw_path begins with /; fixed authority prevents absolute-form and SSRF.
    raw = request.scope.get('raw_path',b'/')
    query = request.scope.get('query_string',b'')
    if not raw.startswith(b'/') or raw.startswith(b'//') or b'\\' in raw:
        raise HTTPException(400,'Invalid application path')
    u = urlsplit(target)
    return httpx.URL(f'http://127.0.0.1:{u.port}').copy_with(raw_path=raw + (b'?'+query if query else b''))


class GatewayRouter:
    def __init__(self, portal, access, deployment):
        self.portal, self.deployment = portal, deployment
        self.gateway = GatewayAccess(access, deployment)
        self.cache = {}  # short live verification cache; every request still checks persistent grant/state
        self.locks = [asyncio.Lock() for _ in range(64)]
        self.app = self.make_app()

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan': return await self.portal(scope,receive,send)
        client = scope.get('client')
        if not self.deployment.permits_peer(client[0] if client else None):
            if scope['type'] == 'websocket': return await send({'type':'websocket.close','code':1008})
            return await Response('Outside training network',status_code=403)(scope,receive,send)
        hosts = [v.decode('latin1') for k,v in scope.get('headers',[]) if k == b'host']
        if len(hosts) == 1 and hosts[0] == self.deployment.authority:
            return await self.portal(scope,receive,send)
        try:
            if len(hosts) != 1: raise AccessDenied('Invalid host')
            public_origin(scope,self.deployment)
        except AccessDenied:
            if scope['type'] == 'websocket': return await send({'type':'websocket.close','code':1008})
            return await Response('Unknown host',status_code=400)(scope,receive,send)
        return await self.app(scope,receive,send)

    async def authorised(self, request):
        sid, endpoint, origin = public_origin(request.scope,self.deployment)
        cookie = request.cookies.get(COOKIE)
        target = await run_in_threadpool(self.gateway.target,sid,endpoint,cookie)
        # Verify the whole deployed endpoint set once per session, rather than
        # serializing unrelated sessions and issuing many Docker CLI processes.
        # Persistent grants/state are still checked on every request.
        key = (sid,endpoint,target)
        if self.cache.get(key,0) <= time.monotonic():
            async with self.locks[hash(sid) % len(self.locks)]:
                if self.cache.get(key,0) <= time.monotonic():
                    sessions = self.gateway.access.sessions
                    if hasattr(sessions, 'gateway_access'):
                        live = await run_in_threadpool(sessions.gateway_access,sid)
                    else:
                        live = (await run_in_threadpool(sessions.inspect,sid)).get('access',[])
                    verified = {(sid,endpoint_id(a),a['url']) for a in live if safe_endpoint(a)}
                    if key not in verified:
                        raise AccessDenied('Environment unavailable')
                    if len(self.cache)>2048: self.cache.clear()
                    # Evict other targets for this session after a live observation.
                    self.cache = {k:v for k,v in self.cache.items() if k[0]!=sid}
                    until = time.monotonic()+2
                    self.cache.update({k:until for k in verified})
            # Re-check after waiting for live inspection even if another
            # request populated the cache while we waited.
            if await run_in_threadpool(self.gateway.target,sid,endpoint,cookie) != target:
                raise AccessDenied('Environment changed')
        return target,origin

    @staticmethod
    def same_origin(request, origin, strict=False):
        actual = request.headers.get('origin')
        if actual and actual != origin: return False
        if strict and actual != origin: return False
        if request.headers.get('sec-fetch-site') in ('cross-site','same-site'): return False
        return True

    def make_app(self):
        app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)

        @app.get(ACTIVATE)
        async def page():
            return HTMLResponse('<!doctype html><html lang="en"><meta charset="utf-8"><title>GHDE Labs</title><p id="status">Opening your lab…</p><script src="/_ghde/activate.js" defer></script></html>',headers=SEC_HEADERS)

        @app.get(ACTIVATE+'.js')
        async def script(): return Response(SCRIPT,media_type='application/javascript',headers=SEC_HEADERS)

        @app.post(ACTIVATE)
        async def activate(request: Request):
            sid,endpoint,origin = public_origin(request.scope,self.deployment)
            if not self.same_origin(request,origin,True) or request.headers.get('x-ghde-action')!='gateway-activate' or request.headers.get('content-type','').split(';')[0]!='application/json':
                raise HTTPException(403,'Same-origin activation required')
            try:
                raw = bytearray()
                async for part in request.stream():
                    raw.extend(part)
                    if len(raw)>1024: raise ValueError('Large activation')
                import json
                data=json.loads(raw)
                token,ttl,path=await run_in_threadpool(self.gateway.activate,sid,endpoint,data['token'])
            except (ValueError,KeyError,TypeError): raise HTTPException(401,'Invalid or expired launch')
            response=JSONResponse({'path':path},headers=SEC_HEADERS)
            response.set_cookie(COOKIE,token,max_age=ttl,httponly=True,samesite='strict',secure=self.deployment.secure,path='/')
            return response

        @app.api_route('/{path:path}',methods=['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS'])
        async def proxy(request: Request,path: str):
            import httpx
            if path.startswith('_ghde/'): raise HTTPException(404,'Unknown gateway route')
            if request.headers.get('service-worker') or request.headers.get('sec-fetch-dest') == 'serviceworker':
                raise HTTPException(403,'Service workers are not enabled for lab origins')
            try: target,origin = await self.authorised(request)
            except (ValueError,OSError): raise HTTPException(401,'Open this application from your participant portal')
            if not self.same_origin(request,origin,request.method not in ('GET','HEAD','OPTIONS')):
                raise HTTPException(403,'Cross-origin request denied')
            url=target_url(request,target)
            raw=bytearray()
            async for part in request.stream():
                raw.extend(part)
                if len(raw)>16*1024*1024: raise HTTPException(413,'Request exceeds 16 MiB')
            client=httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(30,connect=5))
            try:
                upstream=await client.send(client.build_request(request.method,url,headers=request_headers(request.headers),content=bytes(raw)),stream=True)
            except httpx.HTTPError:
                await client.aclose();raise HTTPException(502,'Application unavailable')
            async def cleanup():
                await upstream.aclose();await client.aclose()
            async def stream():
                try:
                    async for chunk in upstream.aiter_raw(): yield chunk
                finally: await cleanup()
            response=StreamingResponse(stream(),status_code=upstream.status_code,background=BackgroundTask(cleanup))
            response.raw_headers=[(k.encode('latin1'),v.encode('latin1')) for k,v in response_headers(upstream.headers,str(url),origin)]
            return response

        @app.websocket('/{path:path}')
        async def websocket(ws: WebSocket,path: str):
            from websockets.asyncio.client import connect
            from websockets.exceptions import WebSocketException
            if path.startswith('_ghde/'): return await ws.close(code=1008)
            try:
                target,origin=await self.authorised(ws)
                if not self.same_origin(ws,origin,True): return await ws.close(code=1008)
                url=str(target_url(ws,target)).replace('http://','ws://',1)
                headers=[(k,v) for k,v in request_headers(ws.headers) if k.lower() not in ('origin','accept-encoding')]
                async with connect(url,additional_headers=headers,origin=origin,subprotocols=ws.scope.get('subprotocols') or None,proxy=None,open_timeout=5,max_size=16*1024*1024) as upstream:
                    await ws.accept(subprotocol=upstream.subprotocol)
                    async def to_upstream():
                        while True:
                            m=await ws.receive()
                            if m['type']=='websocket.disconnect': return
                            await upstream.send(m['bytes'] if m.get('bytes') is not None else m['text'])
                    async def to_browser():
                        async for m in upstream:
                            if isinstance(m,bytes): await ws.send_bytes(m)
                            else: await ws.send_text(m)
                    async def monitor():
                        while True:
                            await asyncio.sleep(2)
                            if (await self.authorised(ws))[0]!=target: return
                    tasks=[asyncio.create_task(f()) for f in (to_upstream,to_browser,monitor)]
                    try: await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                    finally:
                        for t in tasks: t.cancel()
                        await asyncio.gather(*tasks,return_exceptions=True)
            except (ValueError,OSError,WebSocketException,WebSocketDisconnect,HTTPException): pass
            try: await ws.close(code=1008)
            except RuntimeError: pass
        return app
