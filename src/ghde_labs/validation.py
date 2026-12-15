"""Local, administrator-controlled manifest and participant import validation."""
import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .models import Access, Assignment, Group, GroupImport, Lab, Participant


class ValidationError(ValueError):
    pass


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)


def validate(data, schema_path: Path):
    schema = read_json(schema_path)
    Draft202012Validator.check_schema(schema)
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        location = "/".join(str(p) for p in error.absolute_path) or "/"
        raise ValidationError(f"{schema_path.name}: {location}: {error.message}")


class CatalogManager:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def list(self) -> dict[str, Lab]:
        labs = {}
        for path in sorted((self.root / "labs").glob("*/lab.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValidationError(f"Invalid manifest: {path.name}")
            # Backward compatibility with the OT draft already in the repository.
            if "entrypoint" in data:
                if "compose_file" in data:
                    raise ValidationError("Use either entrypoint or compose_file, not both")
                data["compose_file"] = data.pop("entrypoint")
            if isinstance(data.get("access"), dict):
                data["access"] = [data["access"]]
            for access in data.get("access", []) if isinstance(data.get("access"), list) else []:
                if isinstance(access, dict) and access.get("type") == "web-terminal":
                    access["type"] = "terminal"
            validate(data, self.root / "schemas/lab.schema.json")
            if data["id"] != path.parent.name or data["id"] in labs:
                raise ValidationError(f"Manifest ID does not match directory or is duplicated: {data['id']}")
            compose = (path.parent / data["compose_file"]).resolve()
            if not compose.is_relative_to(path.parent.resolve()) or Path(data["compose_file"]).is_absolute():
                raise ValidationError("Compose file must be inside its lab directory")
            if data["status"] == "ready" and not compose.is_file():
                raise ValidationError(f"Ready lab has no Compose file: {data['id']}")
            declared = data.get("services")
            if declared and any(a["service"] not in declared for a in data["access"]):
                raise ValidationError(f"Undeclared access service: {data['id']}")
            labs[data["id"]] = Lab(data["id"], data["version"], data["title"], data["status"],
                                   data["runtime"], compose, tuple(Access(**a) for a in data["access"]))
        return labs


class ParticipantManager:
    def __init__(self, root: Path):
        self.root = root

    def load(self, path: Path, catalog: dict[str, Lab]) -> GroupImport:
        return self.parse(read_json(path), catalog)

    def parse(self, data, catalog: dict[str, Lab]) -> GroupImport:
        validate(data, self.root / "schemas/participants.schema.json")
        assignments = []
        seen = set()
        for p in data["participants"]:
            if p["id"] in seen:
                raise ValidationError(f"Duplicate participant ID: {p['id']}")
            seen.add(p["id"])
            unknown = set(p["labs"]) - catalog.keys()
            if unknown:
                raise ValidationError(f"Unknown lab(s): {', '.join(sorted(unknown))}")
            assignments.append(Assignment(Participant(p["id"], p["display_name"].strip()), tuple(p["labs"])))
        group = Group(data["group"]["id"], data["group"]["name"].strip())
        return GroupImport(group, tuple(assignments))
