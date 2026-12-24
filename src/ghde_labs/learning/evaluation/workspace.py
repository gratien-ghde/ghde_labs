"""Trainer-facing, versioned evaluator workspace contract.

This is a projection, not a new source of rules, scores or permissions.
Adapters describe their data and reuse the existing rule/assignment stores.
"""
from dataclasses import dataclass, asdict
from typing import Literal


@dataclass(frozen=True)
class WorkspaceCapabilities:
    scoring_mode: Literal['automatic', 'manual', 'hybrid']
    evaluation_handler: str
    configuration_editor: str
    content_editor: str | None
    collection_kind: Literal['observation', 'deliverables']
    collection_format: Literal['json', 'zip']

    def json(self):
        return asdict(self)
