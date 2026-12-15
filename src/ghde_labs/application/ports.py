"""Ports consumed by GHDE-Labs application services.

These protocols describe capabilities, not implementations.  The Web dashboard,
CLI, tests, and future integrations must call application services rather than
SQLite, Docker, or Proxmox directly.
"""
from dataclasses import dataclass
from typing import Mapping, Protocol, Sequence

from ..models import Session


@dataclass(frozen=True)
class LabCatalogItem:
    id: str
    version: str
    title: str
    status: str
    runtime: str
    compose_present: bool
    compose_relative: str
    access: Sequence[Mapping[str, object]]


@dataclass(frozen=True)
class RuntimeContainer:
    project: str | None
    service: str | None
    state: str
    status: str


@dataclass(frozen=True)
class RuntimeSnapshot:
    engine_available: bool
    engine_version: str | None
    containers_available: bool
    containers: Sequence[RuntimeContainer]
    observed_at: str
    error: str | None = None


class LabCatalogPort(Protocol):
    def list_labs(self) -> Sequence[LabCatalogItem]: ...


class SessionReadPort(Protocol):
    def list_sessions(self) -> Sequence[Session]: ...
    def counts(self) -> Mapping[str, int]: ...
    def list_session_resources(self) -> Mapping[str, Mapping[str, object]]: ...


class RuntimeObservationPort(Protocol):
    def snapshot(self) -> RuntimeSnapshot: ...
