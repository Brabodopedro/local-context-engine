from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lce.utils.file_utils import ensure_dir, read_json, write_json


def lce_home() -> Path:
    return Path(os.environ.get("LCE_HOME", "~/.lce")).expanduser()


class RegistryService:
    def __init__(self, home: Path | None = None) -> None:
        self.home = home or lce_home()
        self.registry_path = self.home / "registry.json"

    def ensure(self) -> None:
        ensure_dir(self.home / "projects")
        ensure_dir(self.home / "agents")
        ensure_dir(self.home / "memory")
        if not self.registry_path.exists():
            write_json(self.registry_path, {"version": 1, "projects": []})

    def load(self) -> dict[str, Any]:
        self.ensure()
        return read_json(self.registry_path)

    def save(self, data: dict[str, Any]) -> None:
        self.ensure()
        projects = sorted(data.get("projects", []), key=lambda item: item["name"])
        write_json(self.registry_path, {"version": 1, "projects": projects})

    def add(self, path: Path, name: str | None = None) -> dict[str, Any]:
        project_path = path.expanduser().resolve()
        if not project_path.exists():
            raise FileNotFoundError(f"Project path does not exist: {project_path}")
        if not project_path.is_dir():
            raise NotADirectoryError(f"Project path is not a directory: {project_path}")
        project_name = name or project_path.name
        ai_context = project_path / ".ai-context"
        stack = self._stack_from_context(ai_context)
        entry = {
            "name": project_name,
            "path": str(project_path),
            "type": self._project_type(stack),
            "stack": stack,
            "has_ai_context": ai_context.exists(),
            "last_context_update": self._last_update(ai_context),
            "status": self._status(ai_context),
        }
        data = self.load()
        before = data.get("projects", [])
        projects = [
            item
            for item in before
            if item.get("name") != project_name and item.get("path") != str(project_path)
        ]
        projects.append(entry)
        data["projects"] = projects
        self.save(data)
        status = "updated" if len(projects) <= len(before) else "added"
        return {"status": status, "project": entry}

    def list(self) -> dict[str, Any]:
        return self.load()

    def find(self, name: str) -> dict[str, Any]:
        data = self.load()
        needle = name.lower()
        for project in data.get("projects", []):
            if project.get("name", "").lower() == needle:
                return {"status": "found", "project": project}
        matches = [
            project
            for project in data.get("projects", [])
            if needle in project.get("name", "").lower()
            or needle in Path(project.get("path", "")).name.lower()
        ]
        if matches:
            return {"status": "matched", "projects": matches}
        return {"status": "not_found", "project": None}

    def remove(self, name: str) -> dict[str, Any]:
        data = self.load()
        before = data.get("projects", [])
        after = [project for project in before if project.get("name") != name]
        data["projects"] = after
        self.save(data)
        return {"status": "removed" if len(after) != len(before) else "not_found", "name": name}

    def has_path(self, path: Path) -> bool:
        resolved = str(path.expanduser().resolve())
        try:
            projects = self.load().get("projects", [])
        except OSError:
            return False
        return any(project.get("path") == resolved for project in projects)

    def _stack_from_context(self, ai_context: Path) -> list[str]:
        repo_map_path = ai_context / "repo-map.json"
        if not repo_map_path.exists():
            return []
        try:
            return read_json(repo_map_path).get("project", {}).get("detected_stack", [])
        except Exception:
            return []

    def _last_update(self, ai_context: Path) -> str | None:
        metadata_path = ai_context / "metadata.json"
        if metadata_path.exists():
            try:
                return read_json(metadata_path).get("updated_at")
            except Exception:
                return None
        return None

    def _status(self, ai_context: Path) -> str:
        updated_at = self._last_update(ai_context)
        if not ai_context.exists():
            return "missing_context"
        if not updated_at:
            return "unknown"
        try:
            updated = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        except ValueError:
            return "unknown"
        age_days = (datetime.now(UTC) - updated).days
        return "fresh" if age_days <= 7 else "stale"

    def _project_type(self, stack: list[str]) -> str:
        lowered = {item.lower() for item in stack}
        if {"swift", "ios"} & lowered and {"node", "python", "docker"} & lowered:
            return "mobile_backend_system"
        if "python" in lowered:
            return "python"
        if "javascript" in lowered or "typescript" in lowered:
            return "web"
        return "unknown"
