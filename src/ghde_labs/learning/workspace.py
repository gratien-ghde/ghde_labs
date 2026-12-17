"""Standard workspace snapshots, independent from lab-authored exercises.

Both paths are part of the workstation contract, not arbitrary client inputs.
No unreleased reference corrections are copied.
"""
import hashlib
from .manifest import canonical_json

EXERCISE_ID = 'GHDE-SYSTEM-WORKSPACE-SNAPSHOT'
VERSION = 'workspace-snapshot-v1'
ROOTS = {'workspace': '/home/student/workspace', 'ressources': '/opt/ressources'}


def definition(session):
    exercise = {
        'id': EXERCISE_ID,
        'title': 'Participant workspace and resources',
        'description': 'Unscored standard workstation snapshot.',
        'collectors': [{'id': name, 'type': 'directory', 'service': 'workstation', 'path': path}
                       for name, path in ROOTS.items()],
    }
    manifest = {'lab_id': session.lab_id, 'lab_version': session.lab_version,
                'learning_version': VERSION, 'exercises': [exercise]}
    return {**manifest, 'manifest_sha256': hashlib.sha256(canonical_json(manifest).encode('utf-8')).hexdigest()}


def latest_attempt(attempts):
    return max((a for a in attempts if a['exercise_id'] == EXERCISE_ID and a['learning_version'] == VERSION),
               key=lambda a: a['number'], default=None)
