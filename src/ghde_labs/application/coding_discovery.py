"""Explicit local administrative diagnostic. Never creates an evaluation."""
from datetime import datetime, timezone
from typing import Protocol

from ..learning.appsec import LAB
from ..learning.juice_shop_coding import CONTAINER_ID, IMAGE_ID, normalize_catalogue
from ..models import Session, SessionState
from ..validation import ValidationError


class CodingDiscoveryRuntime(Protocol):
    def juice_coding_catalogue(self, session: Session) -> dict: ...


class CodingDiscovery:
    def __init__(self, sessions, runtime: CodingDiscoveryRuntime):
        self.sessions, self.runtime = sessions, runtime

    def discover(self, session_id):
        # Same cross-process lifecycle lock as existing evidence collection.
        with self.sessions.operation_lock():
            session = self.sessions.get_session(session_id)
            if (session.lab_id != LAB or session.backend != 'docker'
                    or session.state != SessionState.RUNNING
                    or session.id in self.sessions.withdrawn_ids()):
                raise ValidationError('Coding discovery requires an active RUNNING APPSEC Docker session')
            raw = self.runtime.juice_coding_catalogue(session)
            if not isinstance(raw, dict):
                raise ValidationError('Invalid coding discovery runtime response')
            cid, iid = raw.get('container_id'), raw.get('image_id')
            if (not isinstance(cid, str) or not CONTAINER_ID.fullmatch(cid)
                    or not isinstance(iid, str) or not IMAGE_ID.fullmatch(iid)):
                raise ValidationError('Coding discovery requires a verified runtime identity')
            result = normalize_catalogue(raw.get('version'), raw.get('classic'))
            return {**result, 'session_id': session.id, 'lab_id': session.lab_id,
                    'lab_version': session.lab_version, 'container_id': cid, 'image_id': iid,
                    'observed_at': datetime.now(timezone.utc).isoformat()}
