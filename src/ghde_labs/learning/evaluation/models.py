"""Shared, versioned evaluation contract. Scores are percentages, not grades on 20."""
from dataclasses import dataclass, asdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Protocol
from .workspace import WorkspaceCapabilities
from hashlib import sha256
import math
import re

from ...validation import ValidationError
from ..manifest import canonical_json

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')


def digest(value):
    return sha256(canonical_json(value).encode('utf-8')).hexdigest()


def exact(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValidationError('Invalid evaluation fields')


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValidationError('Invalid evaluation identifier')
    return value


def threshold(value):
    if value is not None and (type(value) not in (int,float) or
                              not 0 <= value <= 100 or not math.isfinite(value)):
        raise ValidationError('Passing threshold must be null or between 0 and 100')
    return value


@dataclass(frozen=True)
class EvaluationResult:
    status: str
    earned_points: int | float | None
    max_points: int | float | None
    score_percent: float | None
    passed: bool | None
    criteria: list[dict]
    message: str

    @classmethod
    def unavailable(cls, status, message, criteria=None):
        if status not in ('incomplete','unavailable','not_assigned'):
            raise ValidationError('Invalid unavailable evaluation status')
        return cls(status,None,None,None,None,criteria or [],message)

    @classmethod
    def complete(cls, earned, maximum, passing_threshold, criteria, message=''):
        if (type(earned) not in (int,float) or type(maximum) not in (int,float) or
                not 0 <= earned <= maximum <= 10**12 or maximum <= 0 or
                not math.isfinite(earned) or not math.isfinite(maximum)):
            raise ValidationError('Invalid evaluation points')
        percent = float((Decimal(str(earned))*100/Decimal(str(maximum))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
        return cls('complete',earned,maximum,percent,
                   None if passing_threshold is None else percent >= passing_threshold,criteria,message)

    def json(self):
        return asdict(self)


class Evaluator(Protocol):
    version: str
    workspace: "WorkspaceCapabilities"
    def describe_content(self, db, config: dict, plan: dict) -> dict: ...
    def collection_plan(self, engine, db, row: dict, context: dict) -> dict: ...
    def collection_available(self, row: dict, plan: dict) -> bool: ...
    def collect_data(self, engine, row: dict, context: dict, plan: dict) -> dict: ...
    def validate(self, config: dict) -> dict: ...
    def settings(self, settings: dict) -> dict: ...
    def plan(self, learning, db, row, config: dict, definition=None) -> dict: ...
    def observe(self, learning, attempt: dict, collector_id: str) -> tuple[dict, dict]: ...
    def evaluate(self, config: dict, plan: dict, observation: dict) -> EvaluationResult: ...
