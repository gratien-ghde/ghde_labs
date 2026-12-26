"""Composition root: select concrete adapters for application services.

Only this module knows which infrastructure implementations are used by the
local deployment.  A future web deployment can supply PostgreSQL and a remote
runtime adapter without changing the dashboard routes or query services.
"""
from pathlib import Path

from .application.dashboard_queries import DashboardQueries
from .infrastructure.adapters.catalog import YamlLabCatalogAdapter
from .infrastructure.adapters.docker_runtime import DockerRuntimeAdapter
from .infrastructure.adapters.sqlite_sessions import SQLiteSessionReadAdapter


def build_dashboard_queries(root: Path) -> DashboardQueries:
    root = Path(root).resolve()
    if not (root / "schemas").is_dir() or not (root / "labs").is_dir():
        raise ValueError("Dashboard root must contain both 'schemas/' and 'labs/' directories")
    return DashboardQueries(
        catalog=YamlLabCatalogAdapter(root),
        sessions=SQLiteSessionReadAdapter(root / "runtime" / "ghde-labs.sqlite3"),
        runtime=DockerRuntimeAdapter(),
    )


def build_catalog_management(root: Path):
    """Compose the local management service and a replaceable operation executor."""
    from .application.catalog_management import CatalogManagement
    from .application.operations import OperationService
    from .infrastructure.adapters.catalog_management import LocalCatalogManagementAdapter
    return CatalogManagement(LocalCatalogManagementAdapter(root)), OperationService()


def build_group_management(root: Path):
    from .application.group_management import GroupManagement
    from .infrastructure.adapters.groups import SQLiteGroupAdapter
    return GroupManagement(SQLiteGroupAdapter(Path(root).resolve()))


def build_session_management(root: Path):
    from .application.session_management import SessionManagement
    from .infrastructure.adapters.session_management import LocalSessionManagementAdapter
    return SessionManagement(LocalSessionManagementAdapter(Path(root).resolve()))


def build_participant_access(root: Path, deployment=None):
    from .application.participant_access import ParticipantAccess
    from .infrastructure.adapters.participant_access import SQLiteParticipantAccessAdapter
    root = Path(root).resolve()
    from .application.participant_progress import participant_progress, ParticipantProgressRefresh
    learning = build_learning_engine(root)
    from .learning.evaluation.engine import EvaluationEngine
    evaluation = EvaluationEngine(learning)
    from .application.composite_progress import CompositeProgressEngine
    composite = CompositeProgressEngine(learning)
    from .application.evaluation_requests import EvaluationRequests
    from .application.pedagogy import PedagogyService
    from .application.workspace_transfer import WorkspaceTransfer
    pedagogy=PedagogyService(learning)
    progress_refresher=ParticipantProgressRefresh(learning, lambda: build_collection_engine(root, learning).runtime)
    transfer=WorkspaceTransfer(learning.sessions,lambda: build_collection_engine(root,learning).runtime,pedagogy.view,
        evaluation_contracts=evaluation.participant_data_contracts, observation_readers={'juice-shop':progress_refresher.export_data,'juice-shop-coding':evaluation.participant_observation_export})
    return ParticipantAccess(SQLiteParticipantAccessAdapter(root / 'runtime/ghde-labs.sqlite3'),
        build_session_management(root), deployment=deployment,
        progress_reader=lambda row: participant_progress(learning, row),
        messaging=build_messaging(root),
        progress_refresher=progress_refresher,
        evaluation_reader=evaluation.participant, composite_reader=composite.view,
        evaluation_requests=EvaluationRequests(learning,lambda: build_collection_engine(root,learning),evaluation),
        activity_reader=pedagogy.view, workspace_transfer=transfer)


def build_learning_engine(root: Path):
    from .storage import SessionRepository
    from .learning.manifest import LearningCatalog
    from .learning.repository import SQLiteLearningStore
    from .learning.artifacts import FilesystemArtifactStore
    from .learning.engine import LearningEngine
    root = Path(root).resolve()
    sessions = SessionRepository(root / 'runtime/ghde-labs.sqlite3')
    return LearningEngine(sessions, LearningCatalog(root), SQLiteLearningStore(sessions),
                          FilesystemArtifactStore(root / 'runtime/learning/artifacts'))


def build_collection_engine(root: Path, learning=None):
    from .learning.collectors import CollectionEngine
    from .infrastructure.adapters.learning_runtime import DockerCollectorRuntime
    from .validation import CatalogManager
    learning = learning or build_learning_engine(root)
    return CollectionEngine(learning, DockerCollectorRuntime(learning.sessions, CatalogManager(Path(root)).list()))


def build_correction_engine(root: Path):
    """Compose the explicit trainer-only correction publication service."""
    from .storage import SessionRepository
    from .learning.repository import SQLiteLearningStore
    from .learning.corrections import CorrectionReleaseEngine
    from .infrastructure.adapters.learning_runtime import DockerCollectorRuntime
    from .validation import CatalogManager
    root = Path(root).resolve()
    sessions = SessionRepository(root / 'runtime/ghde-labs.sqlite3')
    catalog = CatalogManager(root).list()
    repository = SQLiteLearningStore(sessions)
    runtime = DockerCollectorRuntime(sessions, catalog)
    return CorrectionReleaseEngine(root, sessions, catalog, repository, runtime)


def build_learning_management(root: Path):
    from .application.learning_management import LearningManagement
    learning = build_learning_engine(root)
    from .learning.exchange import DocumentDeliveryEngine
    from .infrastructure.adapters.learning_runtime import DockerCollectorRuntime
    from .validation import CatalogManager
    return LearningManagement(learning, lambda: build_collection_engine(root, learning),
                              lambda: build_correction_engine(root),
                              lambda: DocumentDeliveryEngine(learning.sessions, learning.repository,
                                  DockerCollectorRuntime(learning.sessions, CatalogManager(Path(root)).list())))

def build_messaging(root: Path):
    from .application.messaging import Messaging
    from .infrastructure.adapters.messaging import SQLiteMessagingAdapter
    return Messaging(SQLiteMessagingAdapter(Path(root).resolve() / 'runtime/ghde-labs.sqlite3'))
