"""Catalogue use cases. No dependency on HTTP, Docker or SQLite."""
from dataclasses import asdict, dataclass
from typing import Callable, Protocol


class LabNotFound(ValueError):
    pass


class BuildUnavailable(ValueError):
    pass


@dataclass(frozen=True)
class ImageDefinition:
    service: str
    reference: str | None
    buildable: bool


class CatalogManagementPort(Protocol):
    def get_lab(self, lab_id: str) -> dict: ...
    def manifest(self, lab_id: str) -> str: ...
    def definitions(self, lab_id: str) -> list[ImageDefinition]: ...
    def inspect_image(self, reference: str) -> dict: ...
    def build(self, lab_id: str, log: Callable[[str], None], services=None) -> dict: ...
    def pull(self, lab_id: str, service: str, log: Callable[[str], None]) -> str: ...


class CatalogManagement:
    def __init__(self, port: CatalogManagementPort):
        self._port = port

    def detail(self, lab_id):
        return self._port.get_lab(lab_id)

    def manifest(self, lab_id):
        return {"lab_id": lab_id, "source": "CONFIGURED", "manifest": self._port.manifest(lab_id)}

    def images(self, lab_id):
        lab = self.detail(lab_id)
        if not lab['compose_present']:
            return {'lab_id': lab_id, 'status': 'COMPOSE_MISSING', 'images': [], 'build_available': False, 'pull_available': False, 'prepare_available': False, 'readiness': 'UNKNOWN'}
        try:
            definitions = self._port.definitions(lab_id)
        except (ValueError, OSError) as exc:
            return {'lab_id': lab_id, 'status': 'UNKNOWN', 'images': [], 'build_available': False,
                    'error': str(exc), 'pull_available': False, 'prepare_available': False, 'readiness': 'UNKNOWN'}
        observations = {}
        rows = []
        for item in definitions:
            if item.reference and item.reference not in observations:
                observations[item.reference] = self._port.inspect_image(item.reference)
            observed = observations.get(item.reference, {'status': 'UNDECLARED'})
            rows.append({**asdict(item), **observed})
        states = {row['status'] for row in rows}
        known = bool(rows) and states <= {'AVAILABLE', 'MISSING'}
        readiness = ('READY' if states == {'AVAILABLE'} else 'NOT_READY') if known else 'UNKNOWN'
        return {'lab_id': lab_id, 'status': 'OBSERVED', 'images': rows,
                'build_available': any(x.buildable for x in definitions) and
                all(x.reference for x in definitions if x.buildable),
                'pull_available': any(not x.buildable and x.reference for x in definitions),
                'prepare_available': known, 'readiness': readiness}

    def check_build(self, lab_id):
        lab = self.detail(lab_id)
        if not lab['compose_present']:
            raise BuildUnavailable('Compose file missing; lab is not deployable yet')
        try:
            definitions = self._port.definitions(lab_id)
        except (ValueError, OSError) as exc:
            raise BuildUnavailable(str(exc)) from exc
        buildable = [x for x in definitions if x.buildable]
        if not buildable or any(not x.reference for x in buildable):
            raise BuildUnavailable('No reusable build images declared (build: requires image:)')

    def build(self, lab_id, log):
        return self._port.build(lab_id, log)

    def _definitions(self, lab_id):
        if not self.detail(lab_id)['compose_present']:
            raise BuildUnavailable('Compose file missing; lab is not deployable yet')
        definitions = self._port.definitions(lab_id)
        if not definitions:
            raise BuildUnavailable('No services declared')
        return definitions

    def check_action(self, lab_id, action, service=None):
        definitions = self._definitions(lab_id)
        if action in ('pull', 'rebuild'):
            selected = next((x for x in definitions if x.service == service), None)
            if selected is None or not selected.reference or selected.buildable != (action == 'rebuild'):
                raise BuildUnavailable('Service does not support this action')
        elif action == 'pull_missing':
            if not any(x.reference and not x.buildable for x in definitions):
                raise BuildUnavailable('No external images declared')
        elif action == 'prepare':
            if any(not x.reference for x in definitions):
                raise BuildUnavailable('All services must declare a reusable image')
        else:
            raise ValueError('Unknown image action')

    def execute(self, lab_id, action, log, service=None):
        # Re-evaluate the trusted catalogue when the worker actually starts.
        self.check_action(lab_id, action, service)
        definitions = self._definitions(lab_id)
        selected = [x for x in definitions if x.service == service] if service is not None else definitions
        if action == 'pull_missing':
            selected = [x for x in selected if not x.buildable and x.reference]
        if action == 'prepare':
            # Avoid ambiguous ownership of a shared tag within a lab.
            refs = {}
            for x in selected:
                if x.reference in refs and (x.buildable or refs[x.reference].buildable):
                    raise BuildUnavailable('Ambiguous shared build image: ' + x.reference)
                refs[x.reference] = x
        pulled, built, skipped = [], [], []
        planned = []
        seen = set()
        for item in selected:
            if item.reference in seen:
                continue
            seen.add(item.reference)
            if action in ('prepare', 'pull_missing'):
                observed = self._port.inspect_image(item.reference)
                if observed['status'] == 'AVAILABLE':
                    skipped.append(item.reference)
                    log('Already available: ' + item.reference)
                    continue
                if observed['status'] != 'MISSING':
                    raise BuildUnavailable('Cannot determine local image state: ' + item.reference + ' · ' + observed.get('error', 'UNKNOWN'))
            planned.append(item)
        # Pull first, then build only the missing custom services.
        for item in planned:
            if not item.buildable:
                log('Pulling ' + item.reference)
                self._port.pull(lab_id, item.service, log)
                pulled.append(item.reference)
        build_items = [x for x in planned if x.buildable]
        if build_items:
            log('Building ' + ', '.join(x.reference for x in build_items))
            self._port.build(lab_id, log, [x.service for x in build_items])
            built.extend(x.reference for x in build_items)
        # Verify the actual engine state; successful commands are not enough.
        for item in selected:
            if self._port.inspect_image(item.reference)['status'] != 'AVAILABLE':
                raise BuildUnavailable('Image not available after operation: ' + item.reference)
        report = self.images(lab_id)
        if action == 'prepare' and report['readiness'] != 'READY':
            raise BuildUnavailable('Lab image readiness could not be confirmed')
        log('Image readiness: ' + report['readiness'])
        return {'lab_id': lab_id, 'pulled': pulled, 'built': built, 'skipped': skipped,
                'readiness': report['readiness']}
