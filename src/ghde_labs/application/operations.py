"""Bounded local operation executor, independent of HTTP and Docker.

History is deliberately process-local in this increment. A durable job store
and separate worker can implement the same submit/get/list contract later.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4


class OperationBusy(ValueError):
    pass


class OperationNotFound(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


class OperationService:
    def __init__(self, max_history=100, max_log=64_000):
        self._lock = RLock()
        self._rows = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ghde-operation')
        self._max_history = max_history
        self._max_log = max_log
        self._closed = False

    def submit(self, kind, target, action):
        with self._lock:
            if self._closed or any(r['state'] in ('PENDING', 'RUNNING') for r in self._rows.values()):
                raise OperationBusy('Another administration operation is running, or executor is closed')
            while len(self._rows) >= self._max_history:
                self._rows.pop(next(iter(self._rows)))
            oid = str(uuid4())
            row = {'id': oid, 'kind': kind, 'target': target, 'state': 'PENDING',
                   'created_at': now(), 'started_at': None, 'finished_at': None,
                   'result': None, 'error': None, 'logs': ''}
            self._rows[oid] = row
            self._executor.submit(self._run, oid, action)
            return self._public(row)

    def _run(self, oid, action):
        def log(message):
            with self._lock:
                row = self._rows[oid]
                row['logs'] = (row['logs'] + str(message) + '\n')[-self._max_log:]
        with self._lock:
            self._rows[oid].update(state='RUNNING', started_at=now())
        log('Operation started')
        try:
            result = action(log)
        except Exception as exc:
            log(str(exc))
            with self._lock:
                self._rows[oid].update(state='FAILED', error=str(exc)[-4000:], finished_at=now())
        else:
            log('Operation completed')
            with self._lock:
                self._rows[oid].update(state='SUCCEEDED', result=result, finished_at=now())

    @staticmethod
    def _public(row):
        return deepcopy({k: v for k, v in row.items() if k != 'logs'})

    def list(self, target=None):
        with self._lock:
            return [self._public(r) for r in reversed(list(self._rows.values()))
                    if target is None or r['target'] == target]

    def get(self, oid):
        with self._lock:
            if oid not in self._rows:
                raise OperationNotFound('Unknown operation')
            return self._public(self._rows[oid])

    def logs(self, oid):
        with self._lock:
            if oid not in self._rows:
                raise OperationNotFound('Unknown operation')
            return self._rows[oid]['logs']

    def close(self):
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=True)
