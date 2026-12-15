"""Immutable domain objects; no Docker or Moodle dependencies."""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class SessionState(str, Enum):
    NEW = "NEW"
    PROVISIONING = "PROVISIONING"
    READY = "READY"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    RESETTING = "RESETTING"
    DESTROYING = "DESTROYING"
    ERROR = "ERROR"
    EXPIRED = "EXPIRED"
    DESTROYED = "DESTROYED"


@dataclass(frozen=True)
class Participant:
    id: str
    display_name: str


@dataclass(frozen=True)
class Group:
    id: str
    name: str


@dataclass(frozen=True)
class Access:
    service: str
    port: int
    type: str
    path: str = "/"


@dataclass(frozen=True)
class Lab:
    id: str
    version: str
    title: str
    status: str
    runtime: str
    compose_file: Path
    access: tuple[Access, ...]


@dataclass(frozen=True)
class Assignment:
    participant: Participant
    lab_ids: tuple[str, ...]


@dataclass(frozen=True)
class GroupImport:
    group: Group
    assignments: tuple[Assignment, ...]


@dataclass(frozen=True)
class Session:
    id: str
    group_id: str
    participant_id: str
    lab_id: str
    lab_version: str
    backend: str
    state: SessionState
    created_at: str
