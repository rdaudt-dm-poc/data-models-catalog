"""Where downstream information comes from. A catalog-backed provider can replace the file."""

import json
from pathlib import Path
from typing import Protocol


class LineageProvider(Protocol):
    def downstream(self, fqn: str) -> list[dict]: ...
    def consumers(self, fqn: str) -> list[dict]: ...
    def coverage(self) -> dict: ...


class FileLineage:
    """lineage/lineage.json."""

    def __init__(self, data: dict):
        self.data = data

    @classmethod
    def from_file(cls, path: Path) -> "FileLineage":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def downstream(self, fqn: str) -> list[dict]:
        return [edge for edge in self.data["edges"] if edge["from"] == fqn]

    def consumers(self, fqn: str) -> list[dict]:
        return [c for c in self.data["consumers"] if c["reads"] == fqn]

    def coverage(self) -> dict:
        return {
            "edges": len(self.data["edges"]),
            "synthetic": sum(bool(e["synthetic"]) for e in self.data["edges"]),
            "generated_at": self.data["generated_at"],
        }
