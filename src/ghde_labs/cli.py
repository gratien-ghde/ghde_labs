"""Local CLI for catalogue and Docker lifecycle."""
import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

import yaml
from .docker_backend import DockerBackend
from .storage import SessionRepository
from .session_manager import SessionManager
from .validation import CatalogManager, ParticipantManager, ValidationError


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ghde-labs")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    catalog = sub.add_parser("catalog").add_subparsers(dest="action", required=True)
    catalog.add_parser("list")
    group = sub.add_parser("group").add_subparsers(dest="action", required=True)
    importer = group.add_parser("import")
    importer.add_argument("--file", type=Path, required=True)
    importer.add_argument("--dry-run", action="store_true")
    lab = sub.add_parser("lab").add_subparsers(dest="action", required=True)
    build = lab.add_parser("build", help="Build reusable Docker images for a lab")
    build.add_argument("lab_id")
    for action in ('prepare', 'pull'):
        command = lab.add_parser(action, help='Prepare missing images' if action == 'prepare' else 'Pull missing external images')
        command.add_argument('lab_id')
    session = sub.add_parser("session").add_subparsers(dest="action", required=True)
    session.add_parser("list")
    for action in ("provision", "start", "stop", "reset", "reprovision", "destroy", "inspect", "access"):
        cmd = session.add_parser(action)
        cmd.add_argument("session_id")
        if action in ("reset", "destroy", "reprovision"):
            cmd.add_argument("--yes", action="store_true", help="Confirm deletion of session data")
    dashboard = sub.add_parser("dashboard", help="Start the private local administration dashboard")
    dashboard.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765)")
    portal = sub.add_parser("participant-portal", help="Start participant access using the deployment profile")
    for command in (portal, dashboard):
        command.add_argument("--deployment", type=Path, help="Deployment YAML (default config/deployment.yaml)")
    deployment_cmd = sub.add_parser('deployment', help='Prepare and diagnose deployment profiles')
    deploy_sub = deployment_cmd.add_subparsers(dest='action', required=True)
    plan = deploy_sub.add_parser('lan-plan', help='Create a LAN draft (does not activate it)')
    plan.add_argument('--ip', required=True)
    plan.add_argument('--cidr', required=True)
    plan.add_argument('--port', type=int, default=8766)
    plan.add_argument('--portal-host', default='portal.ghde.test')
    plan.add_argument('--app-domain', default='apps.ghde-labs.test')
    plan.add_argument('--output', type=Path)
    check = deploy_sub.add_parser('check', help='Read-only LAN readiness checks')
    check.add_argument('--deployment', type=Path, default=Path('config/deployment.lan.yaml'))
    check.add_argument('--live', action='store_true', help='Also probe HTTP gateway after activation')
    learning = sub.add_parser('learning', help='Standalone learning records and local artifact storage')
    learning_sub = learning.add_subparsers(dest='action', required=True)
    definition = learning_sub.add_parser('definition', help='Validate and display a lab learning.yaml')
    definition.add_argument('lab_id')
    attempt = learning_sub.add_parser('attempt-start', help='Create a pedagogical attempt for an existing session')
    attempt.add_argument('session_id')
    attempt.add_argument('exercise_id')
    attempts = learning_sub.add_parser('attempt-list')
    attempts.add_argument('session_id')
    detail = learning_sub.add_parser('attempt-show')
    detail.add_argument('attempt_id')
    event = learning_sub.add_parser('event-add', help='Record a local trainer-supplied JSON event')
    event.add_argument('attempt_id')
    event.add_argument('event_type')
    event.add_argument('--file', type=Path, required=True)
    assessment = learning_sub.add_parser('assessment-add', help='Record a trainer-assigned score, not automatic grading')
    assessment.add_argument('attempt_id')
    assessment.add_argument('--score', required=True, type=float)
    assessment.add_argument('--feedback', default='')
    artifact = learning_sub.add_parser('artifact-add', help='Snapshot a local file or directory (not a container path)')
    artifact.add_argument('attempt_id')
    artifact.add_argument('--path', type=Path, required=True)
    artifact.add_argument('--label')
    export = learning_sub.add_parser('artifact-export', help='Export a verified file or directory ZIP without overwriting')
    export.add_argument('artifact_id')
    export.add_argument('--output', type=Path, required=True)
    collect = learning_sub.add_parser('collect', help='Collect declared runtime evidence for one attempt')
    collect.add_argument('attempt_id')
    collect.add_argument('--collector', help='Only run the selected declared collector')
    coding = learning_sub.add_parser('coding-discover', help='Discover Coding Challenges metadata from one running APPSEC session (no grade)')
    coding.add_argument('session_id')
    coding_collect = learning_sub.add_parser('coding-collect', help='Collect ungraded coding observations for explicitly selected sessions of one group')
    coding_collect.add_argument('session_ids', nargs='+')
    coding_collect.add_argument('--key', action='append', dest='keys', help='Optional coding key filter; repeat (not an assignment)')
    for action in ('coding-history', 'coding-show', 'coding-export'):
        command = learning_sub.add_parser(action, help='Read stored coding observations without contacting Docker')
        command.add_argument('session_id')
        if action != 'coding-history':
            command.add_argument('--attempt', help='Historical observation attempt ID (default: latest)')
        if action == 'coding-export':
            command.add_argument('--output', type=Path, required=True)
    for action in ('coding-rule','coding-configure','coding-enable','coding-disable',
                   'coding-evaluation-collect','coding-evaluation-show'):
        command=learning_sub.add_parser(action, help='Trainer-only Coding Challenges configuration and collection')
        command.add_argument('session_id')
        command.add_argument('--evaluation-id', default='appsec-coding')
        if action=='coding-configure':
            command.add_argument('--file', type=Path, required=True, help='JSON with expected_token and settings')
        if action in ('coding-enable','coding-disable'):
            command.add_argument('--expected-token', required=True, help='Selection token from coding-rule')
    correction_list = learning_sub.add_parser('correction-list', help='List trainer-only reference corrections for a lab')
    correction_list.add_argument('lab_id')
    correction_release = learning_sub.add_parser('correction-release', help='Explicitly publish reference corrections to a participant or group')
    correction_target = correction_release.add_mutually_exclusive_group(required=True)
    correction_target.add_argument('--session-id')
    correction_target.add_argument('--group-id')
    correction_release.add_argument('--lab-id', help='Required with --group-id')
    correction_release.add_argument('--file', action='append', dest='files', help='Correction filename; repeat to select multiple (default: all)')
    correction_release.add_argument('--released-by', default='trainer_local')
    correction_release.add_argument('--yes', action='store_true', help='Confirm disclosure of reference corrections')
    correction_history = learning_sub.add_parser('correction-history', help='Show the audit history of correction releases')
    correction_history.add_argument('--session-id')
    correction_history.add_argument('--group-id')
    correction_history.add_argument('--lab-id')
    correction_history.add_argument('--limit', type=int, default=500)
    sub.add_parser("status")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if not (root / "schemas").is_dir() or not (root / "labs").is_dir():
            raise ValidationError("Run from the GHDE-Labs root or supply --root")
        if args.command == "catalog":
            labs = CatalogManager(root).list()
            output = [{"id": l.id, "version": l.version, "title": l.title, "status": l.status,
                       "compose_present": l.compose_file.is_file()} for l in labs.values()]
        elif args.command == "group":
            labs = CatalogManager(root).list()
            spec = ParticipantManager(root).load(args.file, labs)
            repo = SessionRepository(root / "runtime/ghde-labs.sqlite3")
            output = repo.import_group(spec, labs, dry_run=args.dry_run)
            output.update({"dry_run": args.dry_run, "state": "NEW", "containers_created": 0})
        elif args.command == "lab":
            labs = CatalogManager(root).list()
            selected = labs.get(args.lab_id)
            if selected is None:
                raise ValidationError(f"Unknown lab: {args.lab_id}")
            if args.action == 'build':
                output = DockerBackend(selected).build()
            else:
                from .application.catalog_management import CatalogManagement
                from .infrastructure.adapters.catalog_management import LocalCatalogManagementAdapter
                management = CatalogManagement(LocalCatalogManagementAdapter(root))
                output = management.execute(args.lab_id, 'prepare' if args.action == 'prepare' else 'pull_missing',
                                            lambda message: print(message, file=sys.stderr))
        elif args.command == 'deployment':
            from .lan import lan_plan, check_lan
            from .deployment import Deployment
            if args.action == 'lan-plan':
                output = lan_plan(root, args.ip, args.cidr, args.port, args.portal_host, args.app_domain, args.output)
            else:
                output = check_lan(Deployment.load(root, args.deployment, allow_unverified_lan=True), live=args.live)
                print(json.dumps(output, indent=2, ensure_ascii=True))
                return 0 if output['passed'] else 1
        elif args.command == "dashboard":
            if not 1 <= args.port <= 65535:
                raise ValidationError("Dashboard port must be between 1 and 65535")
            import uvicorn
            from .web.app import create_app
            from .wiring import build_dashboard_queries, build_catalog_management, build_group_management, build_session_management, build_participant_access, build_learning_management
            from .deployment import Deployment
            deployment = Deployment.load(root, args.deployment)
            if args.port == deployment.port:
                raise ValidationError("Dashboard and participant listener ports must differ")
            management, operations = build_catalog_management(root)
            app = create_app(build_dashboard_queries(root), management, operations, build_group_management(root), build_session_management(root), build_participant_access(root, deployment), learning=build_learning_management(root))
            uvicorn.run(app, host="127.0.0.1", port=args.port, reload=False, access_log=False)
            return 0
        elif args.command == "participant-portal":
            import uvicorn
            from .web.participant_app import create_participant_app
            from .wiring import build_participant_access
            from .deployment import Deployment
            deployment = Deployment.load(root, args.deployment)
            uvicorn.run(create_participant_app(build_participant_access(root, deployment)), host=deployment.bind_host, port=deployment.port, reload=False, access_log=False, proxy_headers=False)
            return 0
        elif args.command == 'learning':
            from .wiring import build_learning_engine
            from .validation import read_json
            engine = build_learning_engine(root)
            if args.action == 'correction-list':
                from .wiring import build_correction_engine
                output = build_correction_engine(root).list_corrections(args.lab_id)
            elif args.action == 'correction-release':
                if not args.yes:
                    raise ValidationError('This publishes reference corrections to participants; repeat with --yes to confirm')
                from .wiring import build_correction_engine
                output = build_correction_engine(root).release(
                    session_id=args.session_id, group_id=args.group_id, lab_id=args.lab_id,
                    files=args.files, released_by=args.released_by)
                print(json.dumps(output, indent=2, ensure_ascii=True))
                return 0 if output['status'] == 'published' else 1
            elif args.action == 'correction-history':
                from .wiring import build_correction_engine
                output = build_correction_engine(root).history(
                    session_id=args.session_id, group_id=args.group_id,
                    lab_id=args.lab_id, limit=args.limit)
            elif args.action == 'coding-discover':
                from .wiring import build_collection_engine
                from .application.coding_discovery import CodingDiscovery
                output = CodingDiscovery(engine.sessions, build_collection_engine(root, engine).runtime).discover(args.session_id)
            elif args.action in ('coding-collect', 'coding-history', 'coding-show', 'coding-export'):
                from .application.coding_observations import CodingObservations
                if args.action == 'coding-collect':
                    from .wiring import build_collection_engine
                    service = CodingObservations(engine, build_collection_engine(root, engine))
                    output = service.collect(args.session_ids, keys=args.keys)
                    print(json.dumps(output, indent=2, ensure_ascii=True))
                    return 0 if output['status'] == 'collected' else 1
                service = CodingObservations(engine)
                if args.action == 'coding-history':
                    output = service.history(args.session_id)
                elif args.action == 'coding-show':
                    output = service.show(args.session_id, args.attempt)
                    print(json.dumps(output, indent=2, ensure_ascii=True))
                    return 0 if output['status'] == 'collected' else 1
                else:
                    output = service.export(args.session_id, args.output, args.attempt)
            elif args.action in ('coding-rule','coding-configure','coding-enable','coding-disable',
                                  'coding-evaluation-collect','coding-evaluation-show'):
                from .learning.evaluation.engine import EvaluationEngine
                from .wiring import build_collection_engine
                evaluation=EvaluationEngine(engine, lambda: build_collection_engine(root, engine))
                sid,eid=args.session_id,args.evaluation_id
                rule=evaluation.session_rule(sid,eid)
                if not rule.get('supported') or rule['configuration']['evaluator']!='juice_shop_coding':
                    raise ValidationError('Select a Coding Challenges evaluator')
                if args.action=='coding-rule':
                    output={'rule':rule,'selection':evaluation.session_selection(sid),
                            'workspace':evaluation.participant_workspace(sid,eid)}
                elif args.action=='coding-configure':
                    if args.file.stat().st_size>1024*1024:
                        raise ValidationError('Coding configuration exceeds 1 MiB')
                    output=evaluation.configure_session(sid,read_json(args.file),eid)
                elif args.action in ('coding-enable','coding-disable'):
                    selection=evaluation.session_selection(sid)
                    ids=[c['id'] for c in selection['evaluators'] if c['enabled'] and c['id']!=eid]
                    if args.action=='coding-enable':ids.append(eid)
                    output=evaluation.configure_selection(sid,{'expected_token':args.expected_token,'evaluation_ids':ids})
                elif args.action=='coding-evaluation-collect':
                    workspace=evaluation.participant_workspace(sid,eid)
                    format,payload=evaluation.collect_data(sid,eid,{'collection_token':workspace['actions']['collection_token']})
                    output=payload
                else:
                    output=evaluation.last_observation(sid,eid)
            elif args.action == 'definition':
                output = engine.definition(args.lab_id)
            elif args.action == 'attempt-start':
                output = engine.start_attempt(args.session_id, args.exercise_id)
            elif args.action == 'attempt-list':
                output = engine.list_attempts(args.session_id)
            elif args.action == 'attempt-show':
                output = engine.detail(args.attempt_id)
            elif args.action == 'event-add':
                if args.file.stat().st_size > 65536:
                    raise ValidationError('Learning event file exceeds 64 KiB')
                output = engine.record_event(args.attempt_id, args.event_type, read_json(args.file))
            elif args.action == 'assessment-add':
                output = engine.record_assessment(args.attempt_id, args.score, args.feedback)
            elif args.action == 'artifact-add':
                output = engine.add_artifact(args.attempt_id, args.path, args.label)
            elif args.action == 'collect':
                from .wiring import build_collection_engine
                output = build_collection_engine(root, engine).collect(args.attempt_id, args.collector)
                print(json.dumps(output, indent=2, ensure_ascii=True))
                return 0 if output['status'] == 'collected' else 1
            else:
                output = engine.export_artifact(args.artifact_id, args.output)
        elif args.command == "session":
            repo = SessionRepository(root / "runtime/ghde-labs.sqlite3")
            if args.action == "list":
                withdrawn = repo.withdrawn_ids()
                output = [{**asdict(s), **({"withdrawn": True} if s.id in withdrawn else {})} for s in repo.list_sessions()]
            else:
                if args.action in ("reset", "destroy", "reprovision") and not args.yes:
                    raise ValidationError("This deletes session data; repeat with --yes to confirm")
                output = SessionManager(repo, CatalogManager(root).list()).execute(args.action, args.session_id)
        else:
            repo = SessionRepository(root / "runtime/ghde-labs.sqlite3")
            output = repo.counts()
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return 0
    except (ValueError, OSError, sqlite3.Error, yaml.YAMLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
