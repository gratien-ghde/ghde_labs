"""Provider-neutral identity and activity references for future adapters.

These are value objects only, not a Moodle client or a mapping/sync database.
Never treat an externally supplied identity as authenticated without the adapter.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ExternalIdentityRef:
    provider: str
    issuer: str
    subject: str


@dataclass(frozen=True)
class ExternalActivityRef:
    provider: str
    issuer: str
    deployment_id: str
    context_id: str
    activity_id: str


@dataclass(frozen=True)
class LearningResultRef:
    session_id: str
    attempt_id: str
    assessment_id: str | None = None
