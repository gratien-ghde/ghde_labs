"""Messaging policy and use cases. Independent of labs, collectors and LMS."""
from .participant_access import digest, session_scope, utc_now


class ChatUnavailable(ValueError):
    pass


class ChatNotFound(ValueError):
    pass


class ChatRateLimit(ValueError):
    pass


MAX_TEXT = 2000
DEFAULT_SETTINGS = {'enabled': True, 'private': True, 'group': True}


def settings(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULT_SETTINGS) or any(type(v) is not bool for v in value.values()):
        raise ValueError('Expected boolean enabled, private and group settings')
    return value


def message(value):
    if not isinstance(value, dict) or set(value) != {'text'} or not isinstance(value['text'], str):
        raise ValueError('Expected a text message')
    text = value['text'].strip()
    if not 1 <= len(text) <= MAX_TEXT or any((ord(c) < 32 and c not in '\n\t') or 0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise ValueError('Message must contain 1–2000 characters of text')
    return text


def cursor(value):
    if type(value) is not int or not 1 <= value <= 2**53-1:
        raise ValueError('Invalid message cursor')
    return value


class Messaging:
    def __init__(self, adapter, clock=utc_now):
        self.adapter, self.clock = adapter, clock

    def summary(self):
        return self.adapter.summary()

    def get_settings(self, group_id):
        return self.adapter.get_settings(group_id)

    def configure(self, group_id, value):
        return self.adapter.configure(group_id, settings(value))

    def trainer(self, group_id, operation, *, channel=None, participant_id=None, value=None, before=None):
        return self._invoke(None, group_id, operation, channel, participant_id, value, before)

    def participant(self, token, session_id, operation, *, channel=None, value=None, before=None):
        session_scope(session_id)
        scope = (session_id, digest(token))
        return self._invoke(scope, None, operation, channel, None, value, before)

    def _invoke(self, scope, group_id, operation, channel, participant_id, value, before):
        if operation != 'conversations':
            if channel not in ('private', 'group'):
                raise ValueError('Invalid conversation')
            if scope is None and (channel == 'private') != bool(participant_id):
                raise ValueError('Select a participant for a private conversation only')
        if operation == 'send':
            value = message(value)
        elif operation == 'read':
            if not isinstance(value, dict) or set(value) != {'through'}:
                raise ValueError('Expected the last displayed message ID')
            value = cursor(value['through'])
        elif operation == 'history' and before is not None:
            before = cursor(before)
        elif operation not in ('history', 'conversations'):
            raise ValueError('Unknown messaging operation')
        return self.adapter.invoke(scope, group_id, operation, channel, participant_id, value, before, self.clock)
