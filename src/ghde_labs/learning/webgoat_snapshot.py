"""Read-only, offline WebGoat progress from a clean HSQLDB text checkpoint.

No SQL is executed, no user/password table is read into the progress model.
Only recognized MEMORY table schemas are accepted: unknown storage/layouts are
explicit failures, not zero progress. The scope is *tracked* lessons, not the
full WebGoat lesson menu. Never union assignments across participant accounts.
"""
import re
from collections import defaultdict
from pathlib import Path

from ..validation import ValidationError

MAX_SCRIPT = 16 * 1024 * 1024
MAX_ROWS = 100_000
MAX_ACCOUNTS = 100
MAX_LESSONS = 4000

# Relational tracker layout documented in WebGoat's database schema. Validate
# names and columns against the actual checkpoint before accepting data.
REQUIRED = {
    'USER_TRACKER': ('ID', 'USERNAME'),
    'LESSON_TRACKER': ('ID', 'LESSON_NAME', 'NUMBER_OF_ATTEMPTS'),
    'ASSIGNMENT': ('ID',),
    'USER_TRACKER_LESSON_TRACKERS': ('USER_TRACKER_ID', 'LESSON_TRACKERS_ID'),
    'LESSON_TRACKER_ALL_ASSIGNMENTS': ('LESSON_TRACKER_ID', 'ALL_ASSIGNMENTS_ID'),
    'LESSON_TRACKER_SOLVED_ASSIGNMENTS': ('LESSON_TRACKER_ID', 'SOLVED_ASSIGNMENTS_ID'),
}
IDENT = r'(?:[A-Za-z_][A-Za-z0-9_]*|"[A-Za-z_][A-Za-z0-9_]*")'
QNAME = rf'{IDENT}(?:\.{IDENT})?'
CREATE = re.compile(rf'^CREATE\s+(MEMORY|CACHED|TEXT)\s+TABLE\s+({QNAME})\s*\((.*)\)\s*;?$', re.I)
INSERT = re.compile(rf'^INSERT\s+INTO\s+({QNAME})\s+VALUES\s*\((.*)\)\s*;?$', re.I)
SCHEMA = re.compile(rf'^SET\s+SCHEMA\s+({IDENT})\s*;?$', re.I)


def clean_checkpoint(properties: Path):
    """HSQLDB documents modified=no after a proper shutdown."""
    if properties.stat().st_size > 65536:
        raise ValidationError('WebGoat database properties exceed limit')
    text = properties.read_text(encoding='ascii', errors='strict')
    settings = {}
    for line in text.splitlines():
        if line.startswith(('#', '!')) or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if key.strip() in settings:
            raise ValidationError('Duplicate WebGoat database property')
        settings[key.strip()] = value.strip()
    if settings.get('modified') != 'no':
        raise ValidationError('WebGoat database was not closed cleanly. Start and stop normally before collecting.')
    if settings.get('hsqldb.script_format', '0') != '0':
        raise ValidationError('Unsupported WebGoat checkpoint format; expected HSQLDB text script')


def _ident(value):
    return value.strip('"').upper()


def _qname(value, current_schema):
    parts = value.split('.')
    return (_ident(parts[0]), _ident(parts[1])) if len(parts) == 2 else (current_schema, _ident(parts[0]))


def _split_fields(value):
    """Split a SQL tuple/DDL list without evaluating SQL or accepting nesting in values."""
    out, start, depth, quote, i = [], 0, 0, None, 0
    while i < len(value):
        ch = value[i]
        if quote:
            if ch == quote:
                if i + 1 < len(value) and value[i+1] == quote:
                    i += 2
                    continue
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth < 0:
                raise ValidationError('Invalid WebGoat checkpoint tuple')
        elif ch == ',' and depth == 0:
            out.append(value[start:i].strip())
            start = i+1
        i += 1
    if quote or depth or len(out) > 200:
        raise ValidationError('Invalid WebGoat checkpoint tuple')
    out.append(value[start:].strip())
    return out


def _text(value):
    # HSQLDB text script strings are quoted with doubled single quotes.
    if not re.fullmatch(r"'(?:[^']|'')*'", value):
        raise ValidationError('Unsupported WebGoat checkpoint text value')
    value = value[1:-1].replace("''", "'")
    # HSQLDB script escaping may represent non-ASCII/newlines using \\uXXXX.
    # Reject escapes not understood by this version instead of misattributing.
    if not value or len(value) > 255 or '\\' in value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValidationError('Unsupported WebGoat tracker label')
    return value


def _int(value):
    if not re.fullmatch(r'[0-9]{1,19}', value):
        raise ValidationError('Unsupported WebGoat tracker ID/count')
    n = int(value)
    if n > 2**63-1:
        raise ValidationError('WebGoat tracker ID/count exceeds limit')
    return n


def _read_tracker(script):
    """Read only allowlisted tracker tuples, never execute a script or parse user credentials."""
    if script.stat().st_size > MAX_SCRIPT:
        raise ValidationError('WebGoat database script exceeds limit')
    columns, rows, current_schema = {}, defaultdict(list), 'PUBLIC'
    count = 0
    try:
        with script.open(encoding='utf-8', errors='strict') as source:
            for raw in source:
                line = raw.strip()
                if not line:
                    continue
                match = SCHEMA.fullmatch(line)
                if match:
                    current_schema = _ident(match[1])
                    continue
                match = CREATE.fullmatch(line)
                if match:
                    table = _qname(match[2], current_schema)
                    if table[1] not in REQUIRED:
                        continue
                    if match[1].upper() != 'MEMORY' or table in columns:
                        raise ValidationError('Unsupported WebGoat tracker storage/schema')
                    names = []
                    for item in _split_fields(match[3]):
                        if re.match(r'^(CONSTRAINT|PRIMARY|FOREIGN|UNIQUE|CHECK)\b', item, re.I):
                            continue
                        col = re.match(rf'^({IDENT})\s+', item)
                        if not col:
                            raise ValidationError('Unsupported WebGoat tracker column definition')
                        names.append(_ident(col[1]))
                    if not set(REQUIRED[table[1]]) <= set(names) or len(set(names)) != len(names):
                        raise ValidationError('Unsupported WebGoat tracker columns in '+table[1])
                    columns[table] = names
                    continue
                # See the table name first; ignore unrelated INSERTs without parsing
                # their values (e.g. password hashes, mail, exercise data).
                if not re.match(r'^INSERT\s+INTO\s+', line, re.I):
                    continue
                prefix = re.match(rf'^INSERT\s+INTO\s+({QNAME})\s', line, re.I)
                if not prefix:
                    raise ValidationError('Unsupported WebGoat checkpoint INSERT')
                table = _qname(prefix[1], current_schema)
                if table[1] not in REQUIRED:
                    continue
                count += 1
                if count > MAX_ROWS:
                    raise ValidationError('WebGoat tracker row limit exceeded')
                match = INSERT.fullmatch(line)
                if not match or table not in columns:
                    raise ValidationError('Unsupported WebGoat tracker INSERT format')
                values = _split_fields(match[2])
                if len(values) != len(columns[table]):
                    raise ValidationError('WebGoat tracker row/column mismatch')
                cols = dict(zip(columns[table], values))
                rows[table].append(tuple(_text(cols[k]) if k in ('USERNAME','LESSON_NAME') else _int(cols[k])
                                         for k in REQUIRED[table[1]]))
    except UnicodeError as exc:
        raise ValidationError('Unsupported WebGoat checkpoint encoding') from exc
    schemas = {schema for schema, name in columns if name == 'USER_TRACKER'}
    if len(schemas) != 1:
        raise ValidationError('Unsupported WebGoat progress schema: unique USER_TRACKER required')
    schema = schemas.pop()
    if set(columns) != {(schema, name) for name in REQUIRED}:
        raise ValidationError('Unsupported WebGoat progress schema: tracker tables differ from the supported layout')
    return {name: rows[schema, name] for name in REQUIRED}


def _unique_pairs(rows, label):
    values = {}
    for row in rows:
        key, rest = row[0], row[1:]
        if key in values:
            raise ValidationError('Duplicate WebGoat '+label)
        values[key] = rest
    return values


def normalize_checkpoint(script, properties):
    """Return stored progress only, with account identity and no full-catalogue denominator."""
    clean_checkpoint(properties)
    rows = _read_tracker(script)
    users = _unique_pairs(rows['USER_TRACKER'], 'user tracker')
    lessons = _unique_pairs(rows['LESSON_TRACKER'], 'lesson tracker')
    assignments = _unique_pairs(rows['ASSIGNMENT'], 'assignment')
    if len(users)>MAX_ACCOUNTS or len(lessons)>MAX_LESSONS:
        raise ValidationError('WebGoat tracker exceeds account/lesson limits')
    if len({v[0] for v in users.values()})!=len(users):
        raise ValidationError('Ambiguous WebGoat tracker accounts')
    links, owners = set(), {}
    for uid,lid in rows['USER_TRACKER_LESSON_TRACKERS']:
        if uid not in users or lid not in lessons or (uid,lid) in links or lid in owners:
            raise ValidationError('Invalid WebGoat user/lesson relationship')
        links.add((uid,lid));owners[lid]=uid
    if set(owners)!=set(lessons):
        raise ValidationError('Unowned WebGoat lesson tracker')
    def sets(name):
        out=defaultdict(set)
        for lid,aid in rows[name]:
            if lid not in lessons or aid not in assignments or aid in out[lid]:
                raise ValidationError('Invalid WebGoat lesson/assignment relationship')
            out[lid].add(aid)
        return out
    all_tasks=sets('LESSON_TRACKER_ALL_ASSIGNMENTS')
    solved_tasks=sets('LESSON_TRACKER_SOLVED_ASSIGNMENTS')
    seen=set();items=[];accounts=defaultdict(lambda:{'lessons':0,'solved_lessons':0,'solved_assignments':0,'total_assignments':0})
    for uid,(account,) in users.items():
        accounts[account]  # include existing tracker accounts with no recorded lessons
    for uid,lid in sorted(links):
        account=users[uid][0];lesson,attempts=lessons[lid]
        if (account,lesson) in seen or not solved_tasks[lid]<=all_tasks[lid]:
            raise ValidationError('Inconsistent WebGoat tracked lesson')
        seen.add((account,lesson))
        total=len(all_tasks[lid]);solved=len(solved_tasks[lid])
        state='unknown' if not total else 'solved' if solved==total else 'unsolved'
        items.append({'key':lesson,'name':lesson,'category':None,'difficulty':None,
                      'state':state,'account':account,'attempts':attempts,
                      'solved_assignments':solved,'total_assignments':total})
        a=accounts[account];a['lessons']+=1;a['solved_lessons']+=int(state=='solved')
        a['solved_assignments']+=solved;a['total_assignments']+=total
    counts={state:sum(r['state']==state for r in items) for state in ('solved','unsolved','missing','disabled','unknown')}
    summary={'mode':'observed','catalogue_count':None,'requested_count':len(items),
             'available_count':counts['solved']+counts['unsolved'],**counts,
             'started':sum(r['attempts']>0 or r['solved_assignments']>0 for r in items),
             'account_count':len(users),'solved_assignments':sum(r['solved_assignments'] for r in items),
             'total_assignments':sum(r['total_assignments'] for r in items)}
    return {'schema_version':1,'provider':'webgoat','trust':'unverified_runtime',
            'source':'stopped_hsqldb_checkpoint','summary':summary,
            'accounts':[{'username':k,**v} for k,v in sorted(accounts.items())],
            'challenges':sorted(items,key=lambda r:(r['account'],r['key']))}
