"""Trusted local catalogue and image adapter. Reuses DockerBackend.build()."""
import json
from datetime import datetime, timezone
from pathlib import Path

from ...application.catalog_management import ImageDefinition, LabNotFound
from ...docker_backend import DockerBackend, run_command
from ...validation import CatalogManager, ValidationError
from .catalog import YamlLabCatalogAdapter
from dataclasses import asdict


class LocalCatalogManagementAdapter:
    def __init__(self, root: Path, runner=run_command):
        self.root = Path(root).resolve()
        self.manager = CatalogManager(self.root)
        self.runner = runner

    def _lab(self, lab_id):
        lab = self.manager.list().get(lab_id)
        if lab is None:
            raise LabNotFound('Unknown lab')
        return lab

    def get_lab(self, lab_id):
        for item in YamlLabCatalogAdapter(self.root).list_labs():
            if item.id == lab_id:
                return {**asdict(item), 'source': 'CONFIGURED'}
        raise LabNotFound('Unknown lab')

    def manifest(self, lab_id):
        lab = self._lab(lab_id)
        path = (self.root / 'labs' / lab.id / 'lab.yaml').resolve()
        if not path.is_relative_to(self.root / 'labs'):
            raise ValidationError('Manifest outside catalogue')
        return path.read_text(encoding='utf-8')

    def definitions(self, lab_id):
        lab = self._lab(lab_id)
        backend = DockerBackend(lab, lambda args, cwd: self.runner(args, cwd, timeout=15))
        return [ImageDefinition(**item) for item in backend.image_definitions()]

    def inspect_image(self, reference):
        result = {'source': 'LIVE', 'observed_at': datetime.now(timezone.utc).isoformat()}
        try:
            raw = self.runner(['docker', 'image', 'inspect', '--', reference], self.root, timeout=10)
            image = json.loads(raw)[0]
            return {**result, 'status': 'AVAILABLE', 'image_id': image['Id'], 'size_bytes': image['Size']}
        except ValidationError as exc:
            # Docker absence or an engine failure must not look like a missing image.
            msg = str(exc)
            status = 'MISSING' if 'no such image' in msg.lower() or 'no such object' in msg.lower() else 'UNKNOWN'
            return {**result, 'status': status, 'error': msg}
        except (ValueError, OSError, IndexError, KeyError, TypeError) as exc:
            return {**result, 'status': 'UNKNOWN', 'error': str(exc)}

    def build(self, lab_id, log, services=None):
        lab = self._lab(lab_id)
        def runner(args, cwd):
            if args[:2] == ['docker', 'compose'] and args[4:5] == ['build']:
                return self.runner(args, cwd, log=log)
            return self.runner(args, cwd, timeout=15)
        return DockerBackend(lab, runner).build(services)

    def pull(self, lab_id, service, log):
        # Resolve the reference from trusted Compose, never from an HTTP image name.
        item = next((x for x in self.definitions(lab_id) if x.service == service), None)
        if item is None or item.buildable or not item.reference or item.reference.startswith("-"):
            raise ValidationError("Service has no pullable external image")
        self.runner(["docker", "image", "pull", "--", item.reference], self.root,
                    log=log, timeout=1800)
        return item.reference
