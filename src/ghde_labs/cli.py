"""Local CLI for catalogue and Docker lifecycle."""
import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

import yaml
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
    session = sub.add_parser("session").add_subparsers(dest="action", required=True)
    session.add_parser("list")
    for action in ("provision", "start", "stop", "reset", "destroy", "inspect", "access"):
        cmd = session.add_parser(action)
        cmd.add_argument("session_id")
        if action in ("reset", "destroy"):
            cmd.add_argument("--yes", action="store_true", help="Confirm deletion of session data")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if not (root / "schemas").is_dir() or not (root / "labs").is_dir():
            raise ValidationError("Run from the GHDE-Labs root or supply --root")
        repo = SessionRepository(root / "runtime/ghde-labs.sqlite3")
        if args.command == "catalog":
            labs = CatalogManager(root).list()
            output = [{"id": l.id, "version": l.version, "title": l.title, "status": l.status,
                       "compose_present": l.compose_file.is_file()} for l in labs.values()]
        elif args.command == "group":
            labs = CatalogManager(root).list()
            spec = ParticipantManager(root).load(args.file, labs)
            output = repo.import_group(spec, labs, dry_run=args.dry_run)
            output.update({"dry_run": args.dry_run, "state": "NEW", "containers_created": 0})
        elif args.command == "session":
            if args.action == "list":
                output = [asdict(s) for s in repo.list_sessions()]
            else:
                if args.action in ("reset", "destroy") and not args.yes:
                    raise ValidationError("This deletes session data; repeat with --yes to confirm")
                output = SessionManager(repo, CatalogManager(root).list()).execute(args.action, args.session_id)
        else:
            output = repo.counts()
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return 0
    except (ValueError, OSError, sqlite3.Error, yaml.YAMLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
