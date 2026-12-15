"""Group administration use cases; no HTTP, Docker or SQLite dependencies."""
from typing import Protocol
import re


class GroupConflict(ValueError):
    pass


class GroupNotFound(ValueError):
    pass


class GroupPort(Protocol):
    def list_groups(self) -> list[dict]: ...
    def detail(self, group_id: str) -> dict: ...
    def create(self, group_id: str, name: str) -> None: ...
    def rename(self, group_id: str, name: str) -> None: ...
    def delete(self, group_id: str) -> None: ...
    def rename_participant(self, group_id: str, participant_id: str, name: str) -> None: ...
    def remove_participant(self, group_id: str, participant_id: str) -> None: ...
    def import_group(self, data: dict, dry_run: bool) -> dict: ...
    def assign(self, group_id: str, participant_id: str, name: str | None, labs: list[str]) -> dict: ...


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', value):
        raise ValueError('ID must contain 1–64 lowercase letters, digits, underscores or hyphens; start with a letter or digit')
    return value


def display_name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError('Name must contain 1–160 characters')
    return value.strip()


def fields(data, keys):
    if not isinstance(data, dict) or set(data) != set(keys):
        raise ValueError('Expected fields: ' + ', '.join(keys))


def lab_ids(value, allow_empty=False):
    if not isinstance(value, list) or not (0 if allow_empty else 1) <= len(value) <= 100 or any(not isinstance(x, str) for x in value) or len(set(value)) != len(value):
        raise ValueError('Select 1–100 distinct lab IDs')
    return value


class GroupManagement:
    def __init__(self, port: GroupPort):
        self._port = port

    def list(self):
        return {'groups': self._port.list_groups(), 'source': 'PERSISTED'}

    def detail(self, group_id):
        return self._port.detail(identifier(group_id))

    def create(self, data):
        fields(data, ('id', 'name'))
        group_id = identifier(data['id'])
        self._port.create(group_id, display_name(data['name']))
        return self.detail(group_id)

    def rename(self, group_id, data):
        fields(data, ('name',))
        self._port.rename(identifier(group_id), display_name(data['name']))
        return self.detail(group_id)

    def delete(self, group_id):
        self._port.delete(identifier(group_id))
        return {'deleted': group_id}

    def add_participant(self, group_id, data):
        fields(data, ('id', 'display_name', 'labs'))
        return self._port.assign(identifier(group_id), identifier(data['id']), display_name(data['display_name']), lab_ids(data['labs'], allow_empty=True))

    def assign(self, group_id, participant_id, data):
        fields(data, ('labs',))
        return self._port.assign(identifier(group_id), identifier(participant_id), None, lab_ids(data['labs']))

    def rename_participant(self, group_id, participant_id, data):
        fields(data, ('display_name',))
        self._port.rename_participant(identifier(group_id), identifier(participant_id), display_name(data['display_name']))
        return self.detail(group_id)

    def remove_participant(self, group_id, participant_id):
        self._port.remove_participant(identifier(group_id), identifier(participant_id))
        return self.detail(group_id)

    def import_group(self, data, dry_run):
        return {**self._port.import_group(data, dry_run), 'dry_run': dry_run, 'containers_created': 0}
