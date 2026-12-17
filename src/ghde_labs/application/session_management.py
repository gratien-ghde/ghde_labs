"""Session administration use cases, independent of HTTP and runtime adapters."""
from typing import Protocol


class SessionNotFound(ValueError):
    pass


class SessionConflict(ValueError):
    pass


# Dashboard policy: explicit transitions; the original CLI remains compatible.
ACTIONS = {
    'provision': ('NEW', 'DESTROYED', 'ERROR'),
    'start': ('STOPPED', 'ERROR', 'RUNNING'),
    'stop': ('RUNNING', 'ERROR'),
    'reset': ('RUNNING', 'STOPPED', 'ERROR'),
    'reprovision': ('READY', 'RUNNING', 'STOPPED', 'ERROR', 'DESTROYED', 'EXPIRED'),
    'destroy': ('NEW', 'RUNNING', 'STOPPED', 'ERROR', 'READY', 'EXPIRED', 'PROVISIONING', 'RESETTING', 'DESTROYING'),
}


class SessionManagementPort(Protocol):
    def list_sessions(self) -> list[dict]: ...
    def inspect(self, session_id: str) -> dict: ...
    def diagnostics(self, session_id: str, service: str) -> dict: ...
    def execute(self, action: str, session_id: str, expected_states: tuple[str, ...]) -> dict: ...


class SessionManagement:
    def __init__(self, adapter: SessionManagementPort):
        self.adapter = adapter

    def list(self):
        rows = self.adapter.list_sessions()
        for row in rows:
            row['allowed_actions'] = [a for a, states in ACTIONS.items() if row['state'] in states]
        return {'sessions': rows, 'source': 'PERSISTED'}

    def detail(self, session_id):
        for row in self.list()['sessions']:
            if row['id'] == session_id:
                return row
        raise SessionNotFound('Unknown session: ' + session_id)

    def inspect(self, session_id):
        self.detail(session_id)
        return self.adapter.inspect(session_id)

    def gateway_access(self, session_id):
        return self.adapter.gateway_access(session_id)

    def diagnostics(self, session_id, service):
        self.detail(session_id)
        return self.adapter.diagnostics(session_id, service)

    def access_sheet(self, session_id):
        row = self.detail(session_id)
        live = self.adapter.inspect(session_id)
        if not live.get('access'):
            raise SessionConflict('No live ready access endpoints for this session')
        return {'scope': 'LOCAL_ONLY', 'session_id': session_id,
                'participant_id': row['participant_id'], 'group_id': row['group_id'],
                'lab_id': row['lab_id'], 'access': live['access'],
                'warning': 'Local host only. Not a participant invitation. URLs may change after restart or reset.'}

    def check(self, action, session_id):
        row = self.detail(session_id)
        if action not in ACTIONS or action not in row['allowed_actions']:
            raise SessionConflict(f'{action} not permitted in state {row["state"]}')
        return row

    def execute(self, action, session_id, log):
        self.check(action, session_id)
        log(f'{action.upper()} {session_id}')
        result = self.adapter.execute(action, session_id, ACTIONS[action])
        log(f'{session_id}: {result["state"]}')
        return result

    def group_plan(self, group_id):
        # Only new assignments, never reset/recreate an existing environment.
        rows = [r for r in self.list()['sessions'] if r['group_id'] == group_id and r['state'] == 'NEW']
        if not rows:
            raise SessionConflict('No NEW sessions in this group')
        if len(rows) > 100:
            raise SessionConflict('More than 100 NEW sessions; provision smaller batches individually')
        return tuple(r['id'] for r in rows)

    def provision_group(self, ids, log):
        succeeded, failed = [], []
        for sid in ids:
            try:
                log(f'PROVISION {sid}')
                result = self.adapter.execute('provision', sid, ('NEW',))
                succeeded.append(sid)
                log(f'{sid}: {result["state"]}')
            except Exception as exc:
                failed.append(sid)
                log(f'{sid}: FAILED: {exc}')
                # Stop on first failure to avoid exhausting resources or repeating a runtime error.
                break
        summary = {'succeeded': succeeded, 'failed': failed, 'not_attempted': list(ids[len(succeeded)+len(failed):])}
        log(f'Group summary: {len(succeeded)} succeeded, {len(failed)} failed, {len(summary["not_attempted"])} not attempted')
        if failed:
            raise SessionConflict('Group provisioning stopped after first failure; see operation logs for details')
        return summary
