"""YAML catalogue adapter."""
from pathlib import Path
from ...application.ports import LabCatalogItem
from ...validation import CatalogManager


class YamlLabCatalogAdapter:
    def __init__(self, root: Path):
        self._manager = CatalogManager(root)

    def list_labs(self):
        items = []
        for lab in self._manager.list().values():
            items.append(
                LabCatalogItem(
                    id=lab.id,
                    version=lab.version,
                    title=lab.title,
                    status=lab.status,
                    runtime=lab.runtime,
                    compose_present=lab.compose_file.is_file(),
                    compose_relative=f"labs/{lab.id}/{lab.compose_file.name}",
                    access=tuple(
                        {"service": item.service, "port": item.port, "type": item.type, "path": item.path}
                        for item in lab.access
                    ),
                )
            )
        return tuple(items)
