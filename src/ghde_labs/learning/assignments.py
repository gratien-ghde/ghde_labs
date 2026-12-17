"""Lab assignment configuration and immutable per-session revision history.

Storage and execution policy are provider-independent. The schema registry contains
APPSEC only for now; new labs must register their own validated configuration.
The APPSEC projection remains compatible with existing collectors and portals.
"""
import json
from datetime import datetime, timezone
from uuid import UUID

from ..validation import ValidationError
from .appsec import AppsecStore, LAB, profile, username, default_profile, ensure as ensure_appsec
from .manifest import canonical_json

class AppsecAssignmentSchema:
    """APPSEC adapter: objectives, account metadata and collector projection."""
    validate = staticmethod(profile)
    defaults = staticmethod(default_profile)

    @staticmethod
    def fallback(db,row):
        cfg=AppsecStore.session(db,row['id'],row['participant_id'])
        return cfg['profile'],{'webgoat_user':cfg['webgoat_user']}

    @staticmethod
    def fallback_map(db,rows):
        return {sid:(cfg['profile'],{'webgoat_user':cfg['webgoat_user']})
                for sid,cfg in AppsecStore.session_map(db,rows).items()}

    @staticmethod
    def account(row,data=None):
        value={'webgoat_user':row['participant_id']} if data is None else data
        exact(value,('webgoat_user',))
        return {'webgoat_user':username(value['webgoat_user'])}

    @staticmethod
    def autonomous(configuration):
        if any(s['mode']=='all' for s in configuration.values()) or not any(s['mode']=='selected' for s in configuration.values()):
            raise ValidationError('Autonomous assignments require explicit selected objectives (not All/empty)')

    @staticmethod
    def project(db,row,snapshot):
        AppsecStore.save_session(db,row['id'],snapshot['configuration'],snapshot['account']['webgoat_user'])


# New labs register a schema adapter with these operations. Assignment revision storage,
# assignment history, optimistic concurrency and mode locking do not depend on
# the objective format or the application-specific collection protocol.
SCHEMAS = {LAB: AppsecAssignmentSchema()}
MODES = ('instructor_led', 'autonomous')


class AssignmentConflict(ValueError):
    """Stale revision or locked assignment."""


def now():
    return datetime.now(timezone.utc).isoformat()


def exact(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= set(value) <= set(required) | set(optional):
        raise ValidationError('Invalid learning assignment fields')


def positive(value, minimum=1):
    if type(value) is not int or not minimum <= value <= 2147483647:
        raise ValidationError('Invalid version/revision')
    return value


def uid(value):
    if not isinstance(value, str):
        raise ValidationError('Invalid ID')
    try:
        if str(UUID(value)) != value:
            raise ValueError()
    except ValueError as exc:
        raise ValidationError('Invalid ID') from exc
    return value


def validate_config(lab_id, value):
    if lab_id not in SCHEMAS:
        raise ValidationError('No learning configuration schema registered for this lab')
    return SCHEMAS[lab_id].validate(value)


def ensure(db):
    ensure_appsec(db)
    db.execute("""CREATE TABLE IF NOT EXISTS teaching_assignment_revisions (
      session_id TEXT NOT NULL REFERENCES sessions(id), revision INTEGER NOT NULL,
      snapshot TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY(session_id,revision))""")


def options(lab_id):
    schema=SCHEMAS.get(lab_id)
    return {'supported':schema is not None, 'defaults':schema.defaults() if schema else None,
            'modes':list(MODES) if schema else []}


def _snapshot(row, configuration, account, mode='instructor_led'):
    return {'lab_id':row['lab_id'],'lab_version':row['lab_version'],
            'mode':mode,'configuration':configuration,'account':account}


def _with_state(snapshot, row):
    return {**snapshot,'locked':snapshot['mode']=='autonomous' and row['state']!='NEW',
            'editable':row['state'] not in ('DESTROYING','EXPIRED') and
                (snapshot['mode']=='instructor_led' or row['state']=='NEW')}


def _legacy_snapshot(db,row):
    config,account=SCHEMAS[row['lab_id']].fallback(db,row)
    return _snapshot(row,config,account)


def current(db,row):
    ensure(db)
    latest=db.execute('SELECT * FROM teaching_assignment_revisions WHERE session_id=? ORDER BY revision DESC LIMIT 1',(row['id'],)).fetchone()
    if latest:
        return _with_state({**json.loads(latest['snapshot']),'revision':latest['revision'],'created_at':latest['created_at']},row)
    return _with_state({**_legacy_snapshot(db,row),'revision':0,'created_at':None},row)


def current_map(db,rows):
    ensure(db)
    scopes={}
    for lab_id in {r['lab_id'] for r in rows}:
        scopes.update(SCHEMAS[lab_id].fallback_map(db,[r for r in rows if r['lab_id']==lab_id]))
    result={r['id']:{**_snapshot(r,*scopes[r['id']]),'revision':0,'created_at':None} for r in rows}
    ids=list(result)
    for i in range(0,len(ids),500):
        batch=ids[i:i+500]
        placeholders=','.join('?'*len(batch))
        for r in db.execute(f"""SELECT a.* FROM teaching_assignment_revisions a
            JOIN (SELECT session_id,max(revision) AS revision FROM teaching_assignment_revisions
              WHERE session_id IN ({placeholders}) GROUP BY session_id) b
            ON a.session_id=b.session_id AND a.revision=b.revision""",batch):
            result[r['session_id']]={**json.loads(r['snapshot']),'revision':r['revision'],'created_at':r['created_at']}
    return {row['id']:_with_state(result[row['id']],row) for row in rows}


def _record(db,sid,rev,snapshot,reason):
    db.execute('INSERT INTO teaching_assignment_revisions VALUES (?,?,?,?,?)',(sid,rev,canonical_json(snapshot),reason,now()))


def _clean(snapshot):
    return {k:v for k,v in snapshot.items() if k not in ('revision','created_at','locked','editable')}


def _resolve(db,row,data,old=None):
    exact(data,('mode','configuration'),('account',))
    mode=data['mode']
    if mode not in MODES:raise ValidationError('Invalid learning execution mode')
    config=validate_config(row['lab_id'], data['configuration'])
    if mode=='autonomous':
        # Explicit objectives prevent a wildcard selection changing with an image update.
        SCHEMAS[row['lab_id']].autonomous(config)
    if 'account' in data and data['account'] is None:
        raise ValidationError('Invalid assignment account')
    account=SCHEMAS[row['lab_id']].account(row,data.get('account',old['account'] if old else None))
    return _snapshot(row,config,account,mode)


def initial(db,row,data=None,legacy=None):
    ensure(db)
    if db.execute('SELECT 1 FROM teaching_assignment_revisions WHERE session_id=?',(row['id'],)).fetchone():
        raise AssignmentConflict('Assignment already configured')
    if data is not None:
        snap=_resolve(db,row,data)
    elif legacy:
        snap=_snapshot(row,legacy['profile'],{'webgoat_user':username(legacy['webgoat_user'])})
    else:
        schema=SCHEMAS[row['lab_id']]
        snap=_snapshot(row,schema.defaults(),schema.account(row))
    _record(db,row['id'],1,snap,'assigned')
    SCHEMAS[row['lab_id']].project(db,row,snap)


def change(db,row,data,expected=None,reason='trainer_update',legacy=False):
    old=current(db,row)
    if old['locked']:
        raise AssignmentConflict('Autonomous assignment is locked after provisioning')
    if row['state'] in ('DESTROYING','EXPIRED'):
        raise AssignmentConflict('Cannot edit an expiring or destroying assignment')
    if expected is not None and positive(expected,0)!=old['revision']:
        raise AssignmentConflict('Assignment changed; refresh and retry')
    if legacy:
        data={'mode':old['mode'],
              'configuration':data['profile'],'account':{'webgoat_user':data['webgoat_user']}}
    snap=_resolve(db,row,data,old)
    if snap['mode']=='autonomous' and row['state']!='NEW':
        raise AssignmentConflict('Choose autonomous mode before provisioning')
    if _clean(old)==snap:
        return old
    if old['revision']==0:
        _record(db,row['id'],0,_clean(old),'legacy_baseline')
    revision=old['revision']+1
    _record(db,row['id'],revision,snap,reason)
    SCHEMAS[row['lab_id']].project(db,row,snap)
    return _with_state({**snap,'revision':revision},row)


def history(db,row):
    cur=current(db,row)
    records=[{**json.loads(r['snapshot']),'revision':r['revision'],'reason':r['reason'],'created_at':r['created_at']}
             for r in db.execute('SELECT * FROM teaching_assignment_revisions WHERE session_id=? ORDER BY revision DESC',(row['id'],))]
    return records or [{**cur,'reason':'legacy_baseline'}]
