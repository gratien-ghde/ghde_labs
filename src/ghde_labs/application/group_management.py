"""Group administration use cases; no HTTP, Docker or SQLite dependencies."""
from typing import Protocol
import re
from ..learning.appsec import LAB, profile, username
from ..learning import assignments as teaching


class GroupConflict(ValueError):
    pass


class GroupNotFound(ValueError):
    pass


class GroupPort(Protocol):
    def list_groups(self, include_archived=False) -> list[dict]: ...
    def detail(self, group_id: str, include_archived=False) -> dict: ...
    def create(self, group_id: str, name: str) -> None: ...
    def rename(self, group_id: str, name: str) -> None: ...
    def delete(self, group_id: str) -> None: ...
    def rename_participant(self, group_id: str, participant_id: str, name: str) -> None: ...
    def remove_participant(self, group_id: str, participant_id: str) -> None: ...
    def import_group(self, data: dict, dry_run: bool) -> dict: ...
    def assign(self, group_id: str, participant_id: str, name: str | None, labs: list[str], appsec=None, learning=None) -> dict: ...
    def appsec_catalogue(self) -> dict: ...
    def save_appsec_group(self,group_id: str,value: dict) -> dict: ...
    def save_appsec_session(self,group_id: str,participant_id: str,value: dict) -> dict: ...
    def assign_appsec_group(self,group_id: str) -> dict: ...
    def learning_options(self,lab_id: str) -> dict: ...
    def learning_history(self,gid: str,sid: str) -> dict: ...
    def configure_learning(self,gid: str,lab_id: str,targets: list,value: dict) -> dict: ...
    def assign_learning_batch(self,gid: str,lab_id: str,participants: list,value: dict) -> dict: ...
    def withdraw_lab(self,gid: str,sid: str,restore=False) -> dict: ...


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

    def list(self, include_archived=False):
        return {'groups': self._port.list_groups(include_archived), 'source': 'PERSISTED'}

    def detail(self, group_id, include_archived=False):
        return self._port.detail(identifier(group_id),include_archived)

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

    @staticmethod
    def _appsec(data,labs):
        value=data.get('appsec')
        if 'appsec' not in data:return None
        if LAB not in labs:raise ValueError('Select APPSEC before configuring it')
        fields(value,('profile','webgoat_user'))
        return {'profile':profile(value['profile']),'webgoat_user':username(value['webgoat_user'])}

    @staticmethod
    def _learning(data,labs):
        value=data.get('learning')
        if not isinstance(value,dict) or not set(value)<=set(labs) or not set(value)<=set(teaching.SCHEMAS):
            raise ValueError('Learning configurations must reference selected, configurable labs')
        for config in value.values():
            teaching.exact(config,('mode','configuration'),('account',))
        return value

    def add_participant(self, group_id, data):
        teaching.exact(data, ('id','display_name','labs'), ('appsec','learning'))
        labs=lab_ids(data['labs'], allow_empty=True)
        args=(identifier(group_id), identifier(data['id']), display_name(data['display_name']),labs)
        value=self._appsec(data,labs)
        if "learning" in data:
            if value is not None:raise ValueError("Use one learning configuration format")
            return self._port.assign(*args,learning=self._learning(data,labs))
        return self._port.assign(*args,value) if value else self._port.assign(*args)

    def assign(self, group_id, participant_id, data):
        teaching.exact(data, ('labs',), ('appsec','learning'))
        labs=lab_ids(data['labs'])
        args=(identifier(group_id), identifier(participant_id), None, labs)
        value=self._appsec(data,labs)
        if "learning" in data:
            if value is not None:raise ValueError("Use one learning configuration format")
            return self._port.assign(*args,learning=self._learning(data,labs))
        return self._port.assign(*args,value) if value else self._port.assign(*args)

    def appsec_catalogue(self):return self._port.appsec_catalogue()

    def save_appsec_group(self,gid,data):
        fields(data,('profile',))
        return self._port.save_appsec_group(identifier(gid),profile(data['profile']))

    def save_appsec_session(self,gid,pid,data):
        fields(data,('profile','webgoat_user'))
        return self._port.save_appsec_session(identifier(gid),identifier(pid),{'profile':profile(data['profile']),'webgoat_user':username(data['webgoat_user'])})

    def assign_appsec_group(self,gid):return self._port.assign_appsec_group(identifier(gid))

    def rename_participant(self, group_id, participant_id, data):
        fields(data, ('display_name',))
        self._port.rename_participant(identifier(group_id), identifier(participant_id), display_name(data['display_name']))
        return self.detail(group_id)

    def remove_participant(self, group_id, participant_id):
        self._port.remove_participant(identifier(group_id), identifier(participant_id))
        return self.detail(group_id)

    def import_group(self, data, dry_run):
        return {**self._port.import_group(data, dry_run), 'dry_run': dry_run, 'containers_created': 0}


    def learning_options(self,lab_id):
        return self._port.learning_options(lab_id)

    def learning_history(self,gid,sid):
        return self._port.learning_history(identifier(gid),teaching.uid(sid))

    def configure_learning(self,gid,data):
        fields(data,('lab_id','targets','learning'))
        targets=data['targets']
        if not isinstance(targets,list) or not 1<=len(targets)<=100:raise ValueError('Select 1–100 assignments')
        ids=[]
        for t in targets:
            fields(t,('session_id','revision'))
            ids.append(teaching.uid(t['session_id']));teaching.positive(t['revision'],0)
        if len(set(ids))!=len(ids):raise ValueError('Duplicate session')
        if not isinstance(data['lab_id'],str) or data['lab_id'] not in teaching.SCHEMAS:raise ValueError('No learning configuration schema for this lab')
        required=('mode','configuration')
        teaching.exact(data['learning'],required,('account',) if len(ids)==1 else ())
        return self._port.configure_learning(identifier(gid),data['lab_id'],targets,data['learning'])

    def assign_learning_batch(self,gid,data):
        fields(data,('lab_id','participant_ids','learning'))
        ids=data['participant_ids']
        if not isinstance(ids,list) or not 1<=len(ids)<=100:raise ValueError('Select 1–100 participants')
        ids=[identifier(p) for p in ids]
        if len(set(ids))!=len(ids):raise ValueError('Duplicate participant')
        if not isinstance(data['lab_id'],str) or data['lab_id'] not in teaching.SCHEMAS:raise ValueError('No learning configuration schema for this lab')
        teaching.exact(data['learning'],('mode','configuration'))
        return self._port.assign_learning_batch(identifier(gid),data['lab_id'],ids,data['learning'])

    def withdraw_lab(self,gid,sid,data,restore=False):
        fields(data,('confirm_session_id',))
        if data['confirm_session_id']!=sid:raise ValueError('Confirm exact session')
        return self._port.withdraw_lab(identifier(gid),teaching.uid(sid),restore)
