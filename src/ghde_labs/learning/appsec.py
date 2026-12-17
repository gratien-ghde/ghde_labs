"""Versioned pedagogical selection for APPSEC; independent of runtime/grades."""
import json
import re
from datetime import datetime, timezone

from ..validation import ValidationError
from .manifest import canonical_json

LAB = 'GHDE-APPSEC-001'
PROVIDERS = ('juice-shop', 'webgoat')
KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')
ASSIGNED = {'APPSEC-JUICE-ASSIGNED':'juice-shop', 'APPSEC-WEBGOAT-ASSIGNED':'webgoat'}
# These are examples rather than a claimed inventory of the installed images.
STARTER = {'juice-shop':[{'key':'privacyPolicyChallenge','name':'Privacy policy','category':'Example'}],
           'webgoat':[{'key':k,'name':k,'category':'Example'} for k in ('HttpBasics','HttpProxies','CIA','ChromeDevTools','AuthBypass')]}


def default_profile():
    return {p:{'mode':'all','keys':[]} for p in PROVIDERS}


def profile(value):
    if not isinstance(value, dict) or set(value) != set(PROVIDERS):
        raise ValidationError('Configure Juice Shop and WebGoat')
    out = {}
    for p in PROVIDERS:
        s = value[p]
        if not isinstance(s, dict) or set(s) != {'mode','keys'} or s['mode'] not in ('all','selected','none'):
            raise ValidationError('Invalid APPSEC selection')
        keys = s['keys']
        if (not isinstance(keys,list) or len(keys)>500 or any(not isinstance(k,str) or not KEY.fullmatch(k) for k in keys)
                or len(set(keys))!=len(keys) or (s['mode']=='selected') != bool(keys)):
            raise ValidationError('Choose distinct lesson/challenge keys in selected mode')
        out[p] = {'mode':s['mode'],'keys':sorted(keys)}
    return out


def username(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}',value):
        raise ValidationError('WebGoat username must contain 1–128 safe characters')
    return value


def ensure(db):
    db.execute('CREATE TABLE IF NOT EXISTS appsec_group_profiles (group_id TEXT PRIMARY KEY REFERENCES groups(id) ON DELETE CASCADE, profile TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS appsec_session_profiles (session_id TEXT PRIMARY KEY REFERENCES sessions(id), profile TEXT NOT NULL, webgoat_user TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS appsec_catalogues (provider TEXT PRIMARY KEY, observed_at TEXT NOT NULL, items TEXT NOT NULL)')


class AppsecStore:
    def __init__(self, sessions):
        self.sessions=sessions

    @staticmethod
    def group(db,gid):
        ensure(db)
        row=db.execute('SELECT profile FROM appsec_group_profiles WHERE group_id=?',(gid,)).fetchone()
        return json.loads(row[0]) if row else default_profile()

    @staticmethod
    def save_group(db,gid,value):
        value=profile(value)
        ensure(db)
        db.execute('INSERT INTO appsec_group_profiles VALUES (?,?) ON CONFLICT(group_id) DO UPDATE SET profile=excluded.profile',(gid,canonical_json(value)))

    @staticmethod
    def session(db,sid,participant_id):
        ensure(db)
        row=db.execute('SELECT profile,webgoat_user FROM appsec_session_profiles WHERE session_id=?',(sid,)).fetchone()
        return {'profile':json.loads(row[0]),'webgoat_user':row[1]} if row else {'profile':default_profile(),'webgoat_user':username(participant_id)}

    @staticmethod
    def save_session(db,sid,value,user):
        value=profile(value); user=username(user)
        ensure(db)
        db.execute('INSERT INTO appsec_session_profiles VALUES (?,?,?) ON CONFLICT(session_id) DO UPDATE SET profile=excluded.profile,webgoat_user=excluded.webgoat_user',(sid,canonical_json(value),user))

    def get(self,sid,participant_id):
        with self.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            return self.session(db,sid,participant_id)

    @staticmethod
    def session_map(db,rows):
        ensure(db)
        result={r['id']:{'profile':default_profile(),'webgoat_user':username(r['participant_id'])} for r in rows}
        ids=list(result)
        for offset in range(0,len(ids),500):
            batch=ids[offset:offset+500]
            for r in db.execute('SELECT session_id,profile,webgoat_user FROM appsec_session_profiles WHERE session_id IN ('+','.join('?' for _ in batch)+')',batch):
                result[r['session_id']]={'profile':json.loads(r['profile']),'webgoat_user':r['webgoat_user']}
        return result

    def get_many(self,rows):
        with self.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            return self.session_map(db,rows)

    def catalogue(self):
        with self.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE');ensure(db)
            rows={r['provider']:r for r in db.execute('SELECT * FROM appsec_catalogues')}
            return {p:({'source':'runtime_catalogue','observed_at':rows[p]['observed_at'],'items':json.loads(rows[p]['items'])}
                    if p in rows else {'source':'starter_examples','observed_at':None,'items':STARTER[p]}) for p in PROVIDERS}

    def remember_catalogue(self,document):
        p=document['provider']
        if p not in PROVIDERS or document['summary']['mode']!='catalogue':return
        items=[{**{k:r[k] for k in ('key','name','category','difficulty') if k in r},
                **({'availability':'disabled'} if r.get('state')=='disabled' else {})} for r in document['challenges']]
        if not items:return
        with self.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE');ensure(db)
            db.execute('INSERT INTO appsec_catalogues VALUES (?,?,?) ON CONFLICT(provider) DO UPDATE SET observed_at=excluded.observed_at,items=excluded.items',
                       (p,datetime.now(timezone.utc).isoformat(),canonical_json(items)))


def effective_exercise(exercise,configuration):
    """Pin only the selected objective set and WebGoat account, never credentials."""
    from copy import deepcopy
    ex=deepcopy(exercise)
    for c in ex.get('collectors',[]):
        if c.get('provider')=='webgoat':
            c['webgoat_user']=configuration['webgoat_user']
    p=ASSIGNED.get(ex['id'])
    if p:
        s=configuration['profile'][p]
        ex['assignment_selection']=s
        c=next(c for c in ex['collectors'] if c.get('provider')==p)
        c.pop('challenges',None)
        if s['mode']=='selected':c['challenges']=s['keys']
        if s['mode']=='none':c['not_assigned']=True
    return ex
