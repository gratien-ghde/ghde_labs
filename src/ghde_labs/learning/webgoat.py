"""Authenticated WebGoat observations via the existing instance's read-only menu/overview.
Version-dependent endpoints: v2025.3 family. Do not retain response cookies or credentials.
"""
import json
import re
import time
from html.parser import HTMLParser

import httpx

from ..validation import ValidationError, unique_pairs
from .appsec import KEY

MAX_BYTES=1024*1024
MAX_LESSONS=120
LESSON_LINK=re.compile(r'(?:^|[/#])([A-Za-z0-9][A-Za-z0-9_.-]{0,127})\.lesson(?:$|[/#?])')


def safe_label(value,fallback):
    return value if isinstance(value,str) and 0<len(value)<=200 and all(32<=ord(c)!=127 for c in value) else fallback


def menu_catalogue(menu):
    """Recognize lesson navigation links (not arbitrary URLs or display labels)."""
    if not isinstance(menu,(dict,list)):raise ValidationError('Unsupported WebGoat menu JSON')
    rows={};visited=0
    def visit(value,category='WebGoat',depth=0):
        nonlocal visited
        visited+=1
        if visited>10000 or depth>20:raise ValidationError('WebGoat menu exceeds structure limit')
        if isinstance(value,list):
            for item in value:visit(item,category,depth+1)
        elif isinstance(value,dict):
            name=next((value[k] for k in ('name','title','label','displayName') if isinstance(value.get(k),str)),None)
            found=set()
            for field in ('link','href','url','path','lesson','lessonName','lessonId','id','key'):
                s=value.get(field)
                if isinstance(s,str) and len(s)<=512:
                    m=LESSON_LINK.search(s)
                    if m:found.add(m.group(1))
                    # Some menus use a documented lesson item with an explicit key.
                    elif field in ('lesson','lessonId','lessonName','id','key') and str(value.get('type','')).lower()=='lesson' and KEY.fullmatch(s):
                        found.add(s)
            if len(found)>1:raise ValidationError('Ambiguous WebGoat lesson menu entry')
            if found:
                k=next(iter(found))
                if not KEY.fullmatch(k):raise ValidationError('Invalid lesson key')
                row={'key':k,'name':safe_label(name,k),'category':safe_label(category,'WebGoat')}
                if k not in rows:rows[k]=row
            for field,child in value.items():
                if isinstance(child,(list,dict)):
                    visit(child,safe_label(name,category) if not found else category,depth+1)
    visit(menu)
    if not 1<=len(rows)<=MAX_LESSONS:
        raise ValidationError('No supported WebGoat lesson links found; verify installed version/menu response')
    return rows


def lesson_observation(payload):
    """The per-lesson endpoint returns a list of assignment progress records."""
    if not isinstance(payload,list) or len(payload)>500:
        raise ValidationError('Unsupported WebGoat lesson overview')
    if not payload:
        return {'state':'unknown','solved_assignments':None,'total_assignments':None}
    seen=set(); solved=0
    for item in payload:
        if not isinstance(item,dict) or not isinstance(item.get('assignment'),dict) or type(item.get('solved')) is not bool:
            raise ValidationError('Invalid WebGoat assignment progress record')
        assignment=item['assignment']
        name=assignment.get('name')
        identity=assignment.get('id',name)
        if not isinstance(name,str) or not name or len(name)>200 or type(identity) not in (str,int) or identity in seen:
            raise ValidationError('Invalid or duplicate WebGoat assignment')
        seen.add(identity);solved+=int(item['solved'])
    return {'state':'solved' if solved==len(payload) else 'unsolved','solved_assignments':solved,'total_assignments':len(payload)}


def normalize_webgoat(menu,overviews,spec):
    rows=menu_catalogue(menu)
    keys=spec.get('challenges')
    mode='selected' if keys is not None else 'catalogue'
    keys=sorted(rows) if keys is None else keys
    items=[]
    for k in keys:
        if k not in rows:
            items.append({'key':k,'name':k,'category':None,'difficulty':None,'state':'missing','solved_assignments':None,'total_assignments':None})
        else:
            obs=lesson_observation(overviews[k]) if k in overviews and overviews[k] is not None else {'state':'unknown','solved_assignments':None,'total_assignments':None}
            items.append({**rows[k],'difficulty':None,**obs})
    counts={state:sum(r['state']==state for r in items) for state in ('solved','unsolved','missing','disabled','unknown')}
    summary={'mode':mode,'catalogue_count':len(rows),'requested_count':len(keys),'available_count':counts['solved']+counts['unsolved'],**counts,
             'solved_assignments':sum(r['solved_assignments'] or 0 for r in items),
             'total_assignments':sum(r['total_assignments'] or 0 for r in items)}
    return {'schema_version':1,'provider':'webgoat','trust':'unverified_runtime','summary':summary,'challenges':items}


class LoginForm(HTMLParser):
    def __init__(self):
        super().__init__();self.current=None;self.tokens=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form':
            action=a.get('action') or ''
            self.current=a.get('method','').lower()=='post' and action in ('','login','/WebGoat/login')
        elif tag=='input' and self.current and a.get('name')=='_csrf':
            self.tokens.append(a.get('value',''))
    def handle_endtag(self,tag):
        if tag=='form':self.current=None


def collect_webgoat(client,base,spec,password):
    """Login only to the verified loopback instance, never follow redirects."""
    if not isinstance(password,str) or not 1<=len(password)<=256:
        raise ValidationError('Enter the dedicated WebGoat password in Learning')
    user=spec.get('webgoat_user')
    if not isinstance(user,str) or not KEY.fullmatch(user.replace('@','_')):
        raise ValidationError('Configure the participant WebGoat account in Groups')
    deadline=time.monotonic()+max(30,min(spec.get('timeout_seconds',90),120))
    base=base.rstrip('/')+'/WebGoat'
    def request(method,path,**kwargs):
        if time.monotonic()>deadline:raise ValidationError('WebGoat collection timed out')
        with client.stream(method,base+path,headers={'Accept-Encoding':'identity'},**kwargs) as r:
            if r.headers.get('content-encoding','identity').lower()!='identity':
                raise ValidationError('Compressed WebGoat response is unsupported')
            chunks=bytearray()
            for chunk in r.iter_raw():
                chunks.extend(chunk)
                if len(chunks)>MAX_BYTES or time.monotonic()>deadline:
                    raise ValidationError('WebGoat response exceeds size/time limit')
            return r.status_code,r.headers.get('content-type',''),bytes(chunks)
    def get_json(path,*,absent_ok=False):
        status,ctype,raw=request('GET',path)
        if absent_ok and status==404:return None
        if status in (401,403) or 300<=status<400 or 'html' in ctype.lower():
            raise ValidationError('WebGoat authentication failed or expired; verify the participant account')
        if status!=200:raise ValidationError('WebGoat progress endpoint returned HTTP '+str(status))
        try:return json.loads(raw,object_pairs_hook=unique_pairs)
        except (ValueError,RecursionError) as exc:raise ValidationError('WebGoat progress endpoint did not return valid JSON') from exc
    try:
        status,_,html=request('GET','/login')
        if status!=200:raise ValidationError('WebGoat login page unavailable')
        parser=LoginForm();parser.feed(html.decode('utf-8',errors='replace'))
        data={'username':user,'password':password}
        if len(parser.tokens)>1:raise ValidationError('Unexpected WebGoat login form')
        if parser.tokens:data['_csrf']=parser.tokens[0]
        status,_,_=request('POST','/login',data=data)
        if status not in (200,302,303):raise ValidationError('WebGoat login rejected')
        menu=get_json('/service/lessonmenu.mvc')
        rows=menu_catalogue(menu)
        overviews={}
        # Catalogue discovery is a separate trainer action: only authenticate and
        # read the menu; never request progress or manufacture an observation.
        if spec.get('catalogue_only') is True:
            return normalize_webgoat(menu,{},spec)
        for k in spec.get('challenges',sorted(rows)):
            if k not in rows:continue
            # Fixed API path; menu keys parsed from known lesson links only.
            overview=get_json('/service/lessonoverview.mvc/'+k+'.lesson',absent_ok=True)
            overviews[k]=overview
        return normalize_webgoat(menu,overviews,spec)
    except httpx.HTTPError as exc:
        # Never include URL, request, response, or credentials in logs.
        raise ValidationError('WebGoat HTTP collection failed') from exc
