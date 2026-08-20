from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lce import __version__
from lce.models.context_models import FileIndex, RepoMap
from lce.services.safety import DEFAULT_IGNORE_PATTERNS, SafetyScanner
from lce.store.context_store import ContextStore
from lce.utils.file_utils import ensure_dir, read_json, slugify, write_json, write_text

AGENT_TARGETS = ["hermes", "codex", "cline", "cursor", "local-llm"]

# Always useful for any project type.
CORE_MEMORY_MARKDOWN_FILES = {
    "project.md": "Project",
    "architecture.md": "Architecture",
    "runbook.md": "Runbook",
    "stack.md": "Stack",
    "env.md": "Environment",
    "decisions.md": "Decisions",
    "task-history.md": "Task History",
    "coding-rules.md": "Coding Rules",
    "known-issues.md": "Known Issues",
}

# Only meaningful when the detected stack/layout suggests the layer exists.
OPTIONAL_MEMORY_MARKDOWN_FILES = {
    "api.md": ("API", ("api", "fastapi", "flask", "django", "express")),
    "database.md": ("Database", ("database", "sql", "postgres", "sqlite", "mongo")),
    "frontend.md": ("Frontend", ("javascript", "typescript", "react", "vue", "frontend")),
    "backend.md": ("Backend", ("backend", "fastapi", "django", "flask", "express")),
    "mobile.md": ("Mobile", ("mobile", "swift", "kotlin", "android", "ios")),
    "workers.md": ("Workers", ("worker", "workers", "celery", "rq")),
    "docker.md": ("Docker", ("docker", "docker compose")),
    "deployment.md": ("Deployment", ("deploy", "kubernetes", "helm")),
}

# Backward-compatible alias used by older call sites/tests.
MEMORY_MARKDOWN_FILES = {
    **CORE_MEMORY_MARKDOWN_FILES,
    **{name: meta[0] for name, meta in OPTIONAL_MEMORY_MARKDOWN_FILES.items()},
}


class ProjectContextService:
    def __init__(self, context_dir: Path = Path(".ai-context"), root: Path = Path(".")) -> None:
        self.context_dir = context_dir
        self.root = root.resolve()
        self.store = ContextStore(context_dir)

    def ensure_structure(self) -> None:
        ensure_dir(self.context_dir)
        ensure_dir(self.context_dir / "hermes")
        ensure_dir(self.context_dir / "prompts")
        ensure_dir(self.context_dir / "tasks")
        for target in AGENT_TARGETS:
            path = self.context_dir / "prompts" / f"{target}.md"
            if not path.exists():
                write_text(
                    path,
                    f"# {target.title()} Prompt\n\nGenerated after a task is created.\n",
                )
        for filename, title in CORE_MEMORY_MARKDOWN_FILES.items():
            path = self.context_dir / filename
            if not path.exists():
                write_text(path, self._default_markdown(title, applicable=True))
        for filename, (title, _signals) in OPTIONAL_MEMORY_MARKDOWN_FILES.items():
            path = self.context_dir / filename
            if path.exists():
                continue
            applicable = self._layer_applicable(filename)
            write_text(path, self._default_markdown(title, applicable=applicable))

    def refresh_memory(self) -> dict[str, Any]:
        self.ensure_structure()
        brief = self.build_brief()
        context = self.build_context()
        tool_contract = HermesContractService(self.context_dir).contract()
        current_state = self.current_state()

        write_json(self.context_dir / "index.json", self.build_index())
        write_json(self.context_dir / "hermes" / "project-brief.json", brief)
        write_json(self.context_dir / "hermes" / "tool-contract.json", tool_contract)
        write_json(self.context_dir / "hermes" / "current-state.json", current_state)
        self._write_memory_markdown(brief, context)
        return {
            "updated_context_files": [
                ".ai-context/index.json",
                ".ai-context/hermes/project-brief.json",
                ".ai-context/hermes/tool-contract.json",
                ".ai-context/hermes/current-state.json",
            ],
            "brief": brief,
        }

    def build_index(self) -> dict[str, Any]:
        metadata = self._read_optional_json("metadata.json")
        brief = self.build_brief()
        return {
            "version": 1,
            "project": {
                "name": brief["project_name"],
                "path": brief["project_path"],
                "stack": brief["detected_stack"],
            },
            "last_update_time": brief["last_update_time"],
            "lce_version": metadata.get("lce_version", __version__),
            "context_files": sorted(
                path.relative_to(self.context_dir).as_posix()
                for path in self.context_dir.rglob("*")
                if path.is_file()
            ),
            "safety": SafetyScanner(self.root).env_summary(),
        }

    def build_brief(self) -> dict[str, Any]:
        repo_map = self._repo_map()
        file_index = self._file_index()
        metadata = self._read_optional_json("metadata.json")
        important_files = self._important_files(file_index)
        commands = self.detect_commands()
        return {
            "project_name": repo_map.project.name if repo_map else self.root.name,
            "project_path": str(self.root),
            "detected_stack": repo_map.project.detected_stack if repo_map else [],
            "project_purpose": self._purpose(repo_map),
            "architecture_summary": self._architecture_summary(repo_map),
            "main_modules": self._main_modules(repo_map),
            "important_files": important_files,
            "run_commands": commands["run"],
            "test_commands": commands["test"],
            "build_commands": commands["build"],
            "deploy_commands": commands["deploy"],
            "known_risks": self._known_risks(),
            "last_update_time": metadata.get("updated_at") or metadata.get("generated_at"),
        }

    def build_context(self, task_id: str | None = None) -> dict[str, Any]:
        brief = self.build_brief()
        task = TaskService(self.context_dir).load_task(task_id)
        return {
            "project": {
                "name": brief["project_name"],
                "path": brief["project_path"],
                "purpose": brief["project_purpose"],
            },
            "architecture": {
                "summary": brief["architecture_summary"],
                "main_modules": brief["main_modules"],
            },
            "stack": brief["detected_stack"],
            "important_files": brief["important_files"],
            "commands": {
                "run": brief["run_commands"],
                "test": brief["test_commands"],
                "build": brief["build_commands"],
                "deploy": brief["deploy_commands"],
            },
            "current_task": task or {},
            "relevant_context": self._relevant_context(task),
            "known_issues": self._markdown_bullets("known-issues.md"),
            "coding_rules": self._markdown_bullets("coding-rules.md"),
            "validation": brief["test_commands"] or brief["build_commands"],
        }

    def render_context_markdown(self, task_id: str | None = None) -> str:
        context = self.build_context(task_id)
        task = context["current_task"]
        stack_lines = [f"- {item}" for item in context["stack"]] or ["- Not detected"]
        important_lines = [
            f"- `{item['path']}`: {item['reason']}" for item in context["important_files"]
        ] or ["- None listed"]
        validation_lines = [
            f"- `{command}`" for command in context["validation"]
        ] or ["- No validation commands detected"]
        lines = [
            "# Agent Context",
            "",
            f"Project: {context['project']['name']}",
            f"Path: {context['project']['path']}",
            "",
            "## Architecture",
            "",
            context["architecture"]["summary"],
            "",
            "## Stack",
            "",
            *stack_lines,
            "",
            "## Current Task",
            "",
            f"- {task.get('title', 'None')}" if task else "- None",
            "",
            "## Important Files",
            "",
            *important_lines,
            "",
            "## Validation",
            "",
            *validation_lines,
            "",
        ]
        return "\n".join(lines)

    def current_state(self) -> dict[str, Any]:
        latest_task = TaskService(self.context_dir).load_task("latest")
        return {
            "updated_at": datetime.now(UTC).isoformat(),
            "git": self.git_status(),
            "latest_task": latest_task,
            "suggested_validation": (
                self.detect_commands()["test"] or self.detect_commands()["build"]
            ),
        }

    def detect_commands(self) -> dict[str, list[str]]:
        commands = {"run": [], "test": [], "build": [], "deploy": []}
        if (self.root / "pyproject.toml").exists():
            commands["test"].append("pytest")
            commands["build"].append("python -m build")
        if (self.root / "package.json").exists():
            package = self._read_root_json("package.json")
            scripts = package.get("scripts", {}) if isinstance(package, dict) else {}
            for key in scripts:
                if key in {"dev", "start"}:
                    commands["run"].append(f"npm run {key}")
                if "test" in key:
                    commands["test"].append(f"npm run {key}")
                if key == "build":
                    commands["build"].append("npm run build")
                if "deploy" in key:
                    commands["deploy"].append(f"npm run {key}")
        if (self.root / "Makefile").exists():
            commands["run"].append("make run")
            commands["test"].append("make test")
            commands["build"].append("make build")
        return {key: sorted(set(value)) for key, value in commands.items()}

    def git_status(self) -> dict[str, Any]:
        try:
            result = subprocess.run(
                ["git", "status", "--short"],
                cwd=self.root,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError:
            return {"available": False, "changed_files": []}
        if result.returncode != 0:
            return {"available": False, "changed_files": []}
        changed = [line[3:] for line in result.stdout.splitlines() if len(line) >= 4]
        return {"available": True, "changed_files": sorted(changed)}

    def _write_memory_markdown(self, brief: dict[str, Any], context: dict[str, Any]) -> None:
        write_text(
            self.context_dir / "project.md",
            "\n".join(
                [
                    f"# {brief['project_name']}",
                    "",
                    f"Path: `{brief['project_path']}`",
                    "",
                    "## Purpose",
                    "",
                    brief["project_purpose"],
                    "",
                ]
            ),
        )
        write_text(
            self.context_dir / "architecture.md",
            f"# Architecture\n\n{brief['architecture_summary']}\n",
        )
        write_text(
            self.context_dir / "stack.md",
            "# Stack\n\n"
            + "\n".join(f"- {item}" for item in brief["detected_stack"] or ["Unknown"])
            + "\n",
        )
        write_text(
            self.context_dir / "runbook.md",
            "# Runbook\n\n"
            "## Run\n\n"
            + self._command_lines(brief["run_commands"])
            + "\n## Test\n\n"
            + self._command_lines(brief["test_commands"])
            + "\n## Build\n\n"
            + self._command_lines(brief["build_commands"]),
        )
        write_text(
            self.context_dir / "env.md",
            "# Environment\n\n"
            + "LCE records variable names from env files, never values.\n\n"
            + "```json\n"
            + _json_block(SafetyScanner(self.root).env_summary())
            + "\n```\n",
        )
        write_text(
            self.context_dir / "coding-rules.md",
            "# Coding Rules\n\n"
            "- Prefer small, focused changes.\n"
            "- Follow existing test conventions (fixtures, factories, helpers, naming).\n"
            "- Add or update unit tests for changed logic.\n"
            "- Add or update feature/integration tests for the requirement flow.\n"
            "- Cover every requested acceptance criterion with automated tests.\n"
            "- Detail every functional and non-functional requirement before implementing it.\n"
            "- Record where each requirement was completed in the task traceability markdown.\n"
            "- Do not index or expose secrets.\n",
        )
        if not (self.context_dir / "known-issues.md").exists():
            write_text(
                self.context_dir / "known-issues.md",
                "# Known Issues\n\nStatus: none recorded\n",
            )
        if not (self.context_dir / "decisions.md").exists():
            write_text(
                self.context_dir / "decisions.md",
                self._default_markdown("Decisions", applicable=True),
            )
        if not (self.context_dir / "task-history.md").exists():
            write_text(self.context_dir / "task-history.md", "# Task History\n\n")
        for filename, (title, _signals) in OPTIONAL_MEMORY_MARKDOWN_FILES.items():
            path = self.context_dir / filename
            applicable = self._layer_applicable(filename)
            if not path.exists() or self._is_placeholder_or_unknown(path):
                write_text(path, self._default_markdown(title, applicable=applicable))

    def _layer_applicable(self, filename: str) -> bool:
        meta = OPTIONAL_MEMORY_MARKDOWN_FILES.get(filename)
        if meta is None:
            return True
        _title, signals = meta
        repo_map = self._repo_map()
        stack = {item.lower() for item in (repo_map.project.detected_stack if repo_map else [])}
        directories = {
            directory.path.lower()
            for directory in (repo_map.directories if repo_map else [])
        }
        haystack = " ".join(sorted(stack | directories | {self.root.name.lower()}))
        if filename == "docker.md":
            return (self.root / "Dockerfile").exists() or any(
                (self.root / name).exists()
                for name in ("docker-compose.yml", "docker-compose.yaml")
            ) or "docker" in haystack
        if filename == "frontend.md":
            return bool(
                {"javascript", "typescript"} & stack
                or any(token in haystack for token in ("frontend", "dashboard", "web"))
            )
        if filename == "backend.md":
            return bool(
                "python" in stack
                or any(token in haystack for token in ("backend", "api", "server"))
            )
        if filename == "api.md":
            return any(token in haystack for token in signals) or (self.root / "api").exists()
        return any(token in haystack for token in signals)

    def _is_placeholder_or_unknown(self, path: Path) -> bool:
        content = path.read_text(encoding="utf-8", errors="ignore").lower()
        return "unknown. generated as a placeholder" in content or (
            "status: not applicable" not in content and "unknown" in content and len(content) < 120
        )

    def _repo_map(self) -> RepoMap | None:
        path = self.context_dir / "repo-map.json"
        if not path.exists():
            return None
        return self.store.read_repo_map()

    def _file_index(self) -> FileIndex | None:
        path = self.context_dir / "file-index.json"
        if not path.exists():
            return None
        return self.store.read_file_index()

    def _important_files(self, file_index: FileIndex | None) -> list[dict[str, str]]:
        if file_index is None:
            return []
        preferred = []
        for file in file_index.files:
            if file.path in {"README.md", "pyproject.toml", "package.json"} or file.path.endswith(
                ("main.py", "app.py", "manage.py", "Dockerfile")
            ):
                preferred.append({"path": file.path, "reason": file.summary})
        if len(preferred) < 8:
            for file in file_index.files:
                if file.functions or file.classes:
                    item = {"path": file.path, "reason": file.summary}
                    if item not in preferred:
                        preferred.append(item)
                if len(preferred) >= 12:
                    break
        return preferred[:12]

    def _purpose(self, repo_map: RepoMap | None) -> str:
        readme = self.root / "README.md"
        if readme.exists():
            for line in readme.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip("# ").strip()
                if stripped:
                    return stripped
        return f"{repo_map.project.name if repo_map else self.root.name} project. Purpose unknown."

    def _architecture_summary(self, repo_map: RepoMap | None) -> str:
        if repo_map is None:
            return "Architecture unknown. Run `lce scan .` or `lce update`."
        modules = ", ".join(directory.path for directory in repo_map.directories[:8])
        stack = ", ".join(repo_map.project.detected_stack) or "an unknown stack"
        areas = modules or "unknown"
        return f"{repo_map.project.name} uses {stack} with main areas: {areas}."

    def _main_modules(self, repo_map: RepoMap | None) -> list[dict[str, str]]:
        if repo_map is None:
            return []
        return [
            {"path": directory.path, "purpose": directory.purpose}
            for directory in repo_map.directories[:20]
        ]

    def _known_risks(self) -> list[str]:
        risks = self._markdown_bullets("known-issues.md")
        return risks if risks else ["Unknown; run `lce doctor` for checks."]

    def _markdown_bullets(self, name: str) -> list[str]:
        path = self.context_dir / name
        if not path.exists():
            return []
        items = []
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("- "):
                items.append(stripped[2:])
        return items

    def _relevant_context(self, task: dict[str, Any] | None) -> list[dict[str, str]]:
        if not task:
            return []
        paths = task.get("relevant_files", [])
        return [{"path": item, "reason": "Task-relevant file"} for item in paths[:12]]

    def _read_optional_json(self, name: str) -> dict[str, Any]:
        path = self.context_dir / name
        if not path.exists():
            return {}
        try:
            data = read_json(path)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _read_root_json(self, name: str) -> dict[str, Any]:
        path = self.root / name
        if not path.exists():
            return {}
        try:
            data = read_json(path)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _default_markdown(self, title: str, applicable: bool = True) -> str:
        if not applicable:
            return (
                f"# {title}\n\n"
                "Status: not applicable\n\n"
                "applicable: false\n\n"
                "This layer was not detected for the current project stack/layout.\n"
            )
        return (
            f"# {title}\n\n"
            "Status: pending documentation\n\n"
            "No project-specific notes recorded yet. "
            "Update this file or run `lce learn`-style notes when available.\n"
        )

    def _command_lines(self, commands: list[str]) -> str:
        if not commands:
            return "- Not detected\n"
        return "\n".join(f"- `{command}`" for command in commands) + "\n"


class HermesContractService:
    def __init__(self, context_dir: Path = Path(".ai-context")) -> None:
        self.context_dir = context_dir

    def contract(self) -> dict[str, Any]:
        return {
            "tool": "lce",
            "version": __version__,
            "required_working_directory": "Run project-local commands from the repository root.",
            "capabilities": [
                "project_registry",
                "project_scan",
                "context_update",
                "task_context_generation",
                "prompt_generation",
                "handoff_generation",
                "post_code_context_refresh",
            ],
            "commands": {
                "registry_add": {
                    "command": "lce registry add <path> --name <name> --json",
                    "json": True,
                    "working_directory": "any",
                },
                "registry_find": {
                    "command": "lce registry find <name> --json",
                    "json": True,
                    "working_directory": "any",
                },
                "update": {
                    "command": "lce update --json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "brief": {
                    "command": "lce brief --json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "task": {
                    "command": "lce task <description> --json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "context": {
                    "command": "lce context --task latest --format json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "prompt": {
                    "command": "lce prompt --target hermes --task latest",
                    "json": False,
                    "working_directory": "project_root",
                },
                "handoff": {
                    "command": "lce handoff --to hermes --task latest --format json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "after": {
                    "command": "lce after --json",
                    "json": True,
                    "working_directory": "project_root",
                },
                "doctor": {
                    "command": "lce doctor --json",
                    "json": True,
                    "working_directory": "project_root",
                },
            },
            "output_format": "json",
            "json_stdout_rule": (
                "When --json or --format json is used, stdout contains only JSON. "
                "Human logs and diagnostics belong on stderr."
            ),
            "output_schema_convention": {
                "success": {"ok": True, "data": {}},
                "failure": {
                    "ok": False,
                    "error": {
                        "code": "ERROR_CODE",
                        "message": "Human readable error.",
                        "suggested_commands": [],
                    },
                },
            },
            "safety": {
                "secrets_are_never_indexed": True,
                "large_files_are_skipped": True,
                "ignored_patterns_supported": True,
                "default_ignore_patterns": DEFAULT_IGNORE_PATTERNS,
            },
            "common_error_codes": {
                "CONTEXT_NOT_INITIALIZED": ".ai-context is missing.",
                "CONTEXT_NOT_SCANNED": ".ai-context/file-index.json is missing.",
                "PATH_NOT_FOUND": "Requested project path does not exist.",
                "REGISTRY_UNAVAILABLE": "Global registry cannot be read or written.",
                "COMMAND_FAILED": "The command failed unexpectedly.",
            },
            "recommended_coding_workflow": [
                "lce registry add . --name <project>",
                "lce update --json",
                "lce task \"Describe the coding task\" --json",
                "lce context --task latest --format json",
                "lce prompt --target hermes --task latest",
            ],
            "post_code_workflow": [
                "lce after --json",
                "lce doctor --json",
            ],
            "examples": {
                "context": "lce context --task latest --format json",
                "handoff": "lce handoff --to hermes --task latest --format json",
            },
        }

    def write_contract(self) -> dict[str, Any]:
        contract = self.contract()
        write_json(self.context_dir / "hermes" / "tool-contract.json", contract)
        return contract


class TaskService:
    def __init__(self, context_dir: Path = Path(".ai-context")) -> None:
        self.context_dir = context_dir
        self.tasks_dir = context_dir / "tasks"

    def allocate_task_id(self, description: str) -> str:
        """Allocate a stable truncated task_id used as pack directory and markdown stem."""
        ensure_dir(self.tasks_dir)
        today = datetime.now().date().isoformat()
        base_slug = slugify(description)
        task_id = f"{today}-{base_slug}"
        counter = 2
        while self._task_id_exists(task_id):
            task_id = f"{today}-{base_slug}-{counter}"
            counter += 1
        return task_id

    def _task_id_exists(self, task_id: str) -> bool:
        if (self.tasks_dir / f"{task_id}.md").exists():
            return True
        if (self.tasks_dir / task_id).exists():
            return True
        return any(
            item.get("task_id") == task_id for item in self._load_manifest().get("tasks", [])
        )

    def create_task_markdown(
        self,
        description: str,
        relevant_files: list[str],
        *,
        task_id: str | None = None,
        pack_dir: str | None = None,
    ) -> dict[str, Any]:
        ensure_dir(self.tasks_dir)
        resolved_task_id = task_id or self.allocate_task_id(description)
        resolved_pack_dir = pack_dir or f"tasks/{resolved_task_id}"
        path = self.tasks_dir / f"{resolved_task_id}.md"
        content = self.render_task_file(description, relevant_files)
        write_text(path, content)
        manifest = self._load_manifest()
        entry = {
            "task_id": resolved_task_id,
            "title": description,
            "path": path.as_posix(),
            "pack_dir": resolved_pack_dir,
            "slug": resolved_task_id,
            "status": "pending",
            "created_at": datetime.now(UTC).isoformat(),
            "relevant_files": relevant_files,
        }
        manifest["tasks"] = [
            item for item in manifest.get("tasks", []) if item.get("task_id") != resolved_task_id
        ]
        manifest["tasks"].append(entry)
        manifest["tasks"] = sorted(manifest["tasks"], key=lambda item: item["created_at"])
        write_json(self.tasks_dir / "index.json", manifest)
        return entry

    def render_task_file(self, description: str, relevant_files: list[str]) -> str:
        relevant_lines = [f"- `{path}`" for path in relevant_files] or [
            "- None listed yet"
        ]
        inspection_lines = [f"- `{path}`" for path in relevant_files[:8]] or [
            "- None listed yet"
        ]
        return "\n".join(
            [
                f"# Task: {description}",
                "",
                "## Objective",
                "",
                description,
                "",
                "## Background",
                "",
                "Generated by LCE from current project context.",
                "",
                "## Current Project Context",
                "",
                "See `.ai-context/project.md`, `.ai-context/architecture.md`, and `lce context`.",
                "",
                "## Relevant Files",
                "",
                *relevant_lines,
                "",
                "## Likely Areas To Inspect",
                "",
                *inspection_lines,
                "",
                "## Constraints",
                "",
                "- Preserve existing behavior unless explicitly changing it.",
                "- Do not expose secrets or index secret values.",
                "",
                "## Risks",
                "",
                "- Review primary files before expanding scope.",
                "",
                "## Acceptance Criteria",
                "",
                "- The requested behavior works.",
                "- Tests or validation commands pass.",
                "",
                "## Validation Commands",
                "",
                "- Use `lce context --format json` for detected commands.",
                "",
                "## Notes For Coding Agent",
                "",
                "- Start from the relevant files and expand only as needed.",
                "- Run `lce after` when code changes are complete.",
                "",
                "## Status",
                "pending",
                "",
            ]
        )

    def list_tasks(self) -> dict[str, Any]:
        return self._load_manifest()

    def latest(self) -> dict[str, Any] | None:
        tasks = self._load_manifest().get("tasks", [])
        return tasks[-1] if tasks else None

    def load_task(self, task_id: str | None = None) -> dict[str, Any] | None:
        if task_id in {None, "", "latest"}:
            return self.latest()
        for task in self._load_manifest().get("tasks", []):
            if task.get("task_id") == task_id:
                return task
        return None

    def resolve_pack_dir(self, task_id: str | None = "latest") -> Path | None:
        task = self.load_task(task_id)
        if not task:
            return None
        pack_dir = task.get("pack_dir")
        if isinstance(pack_dir, str) and pack_dir:
            candidate = self.context_dir / pack_dir
            if candidate.is_dir():
                return candidate
        resolved_id = task.get("task_id")
        if isinstance(resolved_id, str) and resolved_id:
            candidate = self.tasks_dir / resolved_id
            if candidate.is_dir():
                return candidate
        return None

    def mark_latest_pending_validation(self) -> dict[str, Any] | None:
        manifest = self._load_manifest()
        if not manifest["tasks"]:
            return None
        manifest["tasks"][-1]["status"] = "pending_validation"
        write_json(self.tasks_dir / "index.json", manifest)
        return manifest["tasks"][-1]

    def _load_manifest(self) -> dict[str, Any]:
        path = self.tasks_dir / "index.json"
        if not path.exists():
            return {"version": 1, "tasks": []}
        data = read_json(path)
        if not isinstance(data, dict) or "tasks" not in data:
            return {"version": 1, "tasks": []}
        return data


class PromptService:
    def __init__(self, context_dir: Path = Path(".ai-context"), root: Path = Path(".")) -> None:
        self.context_dir = context_dir
        self.root = root

    def render(self, target: str, task_id: str | None = "latest", compact: bool = False) -> str:
        target = target.lower()
        context_service = ProjectContextService(self.context_dir, self.root)
        context = context_service.build_context(task_id)
        task = context["current_task"]
        if target == "local-llm" or compact:
            return self._compact_prompt(target, context)
        if target == "hermes":
            return self._hermes_prompt(context)
        return self._executor_prompt(target, context, task)

    def write_target_prompt(self, target: str, content: str) -> Path:
        path = self.context_dir / "prompts" / f"{target}.md"
        write_text(path, content)
        return path

    def _hermes_prompt(self, context: dict[str, Any]) -> str:
        validation_lines = [
            f"- `{command}`" for command in context["validation"]
        ] or ["- No validation commands detected"]
        return "\n".join(
            [
                "# Hermes Orchestrator Prompt",
                "",
                "Use LCE as the project memory and context tool.",
                "",
                "## Required Workflow",
                "",
                "1. `lce update --json`",
                "2. `lce context --task latest --format json`",
                "3. Delegate implementation to the chosen coding agent.",
                "4. After edits, run `lce after --json`.",
                "",
                "## Project",
                "",
                _json_block(context["project"]),
                "",
                "## Current Task",
                "",
                _json_block(context["current_task"]),
                "",
                "## Validation",
                "",
                *validation_lines,
                "",
            ]
        )

    def _executor_prompt(self, target: str, context: dict[str, Any], task: dict[str, Any]) -> str:
        title = task.get("title", "No active task") if task else "No active task"
        relevant_lines = [
            f"- `{item['path']}`: {item['reason']}" for item in context["relevant_context"]
        ] or ["- None listed"]
        validation_lines = [
            f"- `{command}`" for command in context["validation"]
        ] or ["- No validation commands detected"]
        return "\n".join(
            [
                f"# {target.title()} Implementation Prompt",
                "",
                f"Task: {title}",
                "",
                "## Project Context",
                "",
                context["architecture"]["summary"],
                "",
                "## Relevant Files",
                "",
                *relevant_lines,
                "",
                "## Acceptance Criteria",
                "",
                "- Implement the requested task.",
                "- Preserve backward compatibility unless explicitly requested.",
                "- Run validation commands.",
                "",
                "## Validation",
                "",
                *validation_lines,
                "",
                "After code changes, run `lce after`.",
                "",
            ]
        )

    def _compact_prompt(self, target: str, context: dict[str, Any]) -> str:
        task = context["current_task"]
        file_lines = [
            f"- `{item['path']}`" for item in context["important_files"][:8]
        ] or ["- None listed"]
        validation_lines = [
            f"- `{command}`" for command in context["validation"][:4]
        ] or ["- No validation commands detected"]
        return "\n".join(
            [
                f"# {target.title()} Compact Prompt",
                "",
                f"Project: {context['project']['name']}",
                f"Task: {task.get('title', 'No active task') if task else 'No active task'}",
                f"Stack: {', '.join(context['stack']) or 'Not detected'}",
                "",
                "Important files:",
                *file_lines,
                "",
                "Validate with:",
                *validation_lines,
                "",
            ]
        )


class HandoffService:
    def __init__(self, context_dir: Path = Path(".ai-context"), root: Path = Path(".")) -> None:
        self.context_dir = context_dir
        self.root = root

    def build(self, target: str, task_id: str | None = "latest") -> dict[str, Any]:
        context = ProjectContextService(self.context_dir, self.root).build_context(task_id)
        return {
            "to": target,
            "project": context["project"],
            "current_task": context["current_task"],
            "project_brief": {
                "architecture": context["architecture"],
                "stack": context["stack"],
                "important_files": context["important_files"],
            },
            "relevant_files": [item["path"] for item in context["relevant_context"]],
            "constraints": context["coding_rules"],
            "known_issues": context["known_issues"],
            "validation_commands": context["validation"],
            "expected_output": "Code changes, validation result, and `lce after` refresh summary.",
            "post_task_instruction": "Run `lce after --json` after edits.",
        }

    def render_markdown(self, target: str, task_id: str | None = "latest") -> str:
        data = self.build(target, task_id)
        relevant_lines = [f"- `{path}`" for path in data["relevant_files"]] or ["- None listed"]
        validation_lines = [
            f"- `{command}`" for command in data["validation_commands"]
        ] or ["- No validation commands detected"]
        current_task = (
            data["current_task"].get("title", "No active task")
            if data["current_task"]
            else "No active task"
        )
        lines = [
            f"# Handoff To {target.title()}",
            "",
            f"Project: {data['project']['name']}",
            f"Path: `{data['project']['path']}`",
            "",
            "## Current Task",
            "",
            current_task,
            "",
            "## Relevant Files",
            "",
            *relevant_lines,
            "",
            "## Validation Commands",
            "",
            *validation_lines,
            "",
            "## Post Task",
            "",
            data["post_task_instruction"],
            "",
        ]
        return "\n".join(lines)


class AfterService:
    def __init__(self, context_dir: Path = Path(".ai-context"), root: Path = Path(".")) -> None:
        self.context_dir = context_dir
        self.root = root

    def run(self, no_scan: bool = False) -> dict[str, Any]:
        project_service = ProjectContextService(self.context_dir, self.root)
        project_service.ensure_structure()
        changed_files = project_service.git_status()["changed_files"]
        task = TaskService(self.context_dir).mark_latest_pending_validation()
        refresh = project_service.refresh_memory()
        history_line = (
            f"- {datetime.now(UTC).isoformat()} - "
            f"{task.get('task_id') if task else 'no-task'} - pending_validation - "
            f"{len(changed_files)} changed files\n"
        )
        task_history = self.context_dir / "task-history.md"
        existing = (
            task_history.read_text(encoding="utf-8")
            if task_history.exists()
            else "# Task History\n\n"
        )
        write_text(task_history, existing.rstrip() + "\n" + history_line)
        updated_files = refresh["updated_context_files"] + [".ai-context/task-history.md"]
        state_path = ".ai-context/hermes/current-state.json"
        if state_path not in updated_files:
            updated_files.append(state_path)

        scanned = False
        if not no_scan and (self.context_dir / "file-index.json").exists():
            from lce.cli.update_cmd import perform_context_refresh

            perform_context_refresh(self.root, self.context_dir)
            scanned = True
            updated_files.extend(
                [
                    ".ai-context/repo-map.json",
                    ".ai-context/file-index.json",
                    ".ai-context/code-intelligence.json",
                    ".ai-context/code-map.md",
                    ".ai-context/overview.md",
                    ".ai-context/agent-context.md",
                    ".ai-context/metadata.json",
                    ".ai-context/last-update.json",
                    ".ai-context/last-update.md",
                ]
            )

        return {
            "status": "updated",
            "changed_files": changed_files,
            "task_status": "pending_validation" if task else "none",
            "scanned": scanned,
            "no_scan": no_scan,
            "updated_context_files": sorted(set(updated_files)),
            "suggested_validation": project_service.detect_commands()["test"]
            or project_service.detect_commands()["build"],
        }


class DoctorService:
    CORE_REQUIRED_FILES = [
        "config.yml",
        "overview.md",
        "code-map.md",
        "code-intelligence.json",
        "agent-context.md",
        "file-index.json",
        "repo-map.json",
        "metadata.json",
    ]
    HERMES_REQUIRED_FILES = [
        "index.json",
        "project.md",
        "architecture.md",
        "runbook.md",
        "task-history.md",
        "coding-rules.md",
        "known-issues.md",
        "hermes/tool-contract.json",
        "hermes/project-brief.json",
        "hermes/current-state.json",
        "tasks",
        "prompts",
    ]
    REQUIRED_FILES = CORE_REQUIRED_FILES + HERMES_REQUIRED_FILES

    def __init__(self, context_dir: Path = Path(".ai-context"), root: Path = Path(".")) -> None:
        self.context_dir = context_dir
        self.root = root.resolve()

    def check(self) -> dict[str, Any]:
        project_service = ProjectContextService(self.context_dir, self.root)
        commands = project_service.detect_commands()
        missing = [
            name
            for name in self.REQUIRED_FILES
            if not (self.context_dir / name).exists()
        ]
        metadata_path = self.context_dir / "metadata.json"
        metadata = read_json(metadata_path) if metadata_path.exists() else {}
        registry_entry_exists = RegistryFreshness.registry_has_project(self.root)
        hermes_contract_exists = (self.context_dir / "hermes" / "tool-contract.json").exists()
        context_freshness = RegistryFreshness.status(metadata.get("updated_at"))
        warnings: list[str] = []
        errors: list[str] = []
        suggested_commands: list[str] = []

        if not self.context_dir.exists():
            errors.append(".ai-context is missing.")
            suggested_commands.extend(["lce init", "lce scan .", "lce update --json"])
        if missing:
            warnings.append("Required context files are missing.")
            suggested_commands.append("lce update --json")
        if not registry_entry_exists:
            warnings.append("Project is not registered in the global LCE registry.")
            suggested_commands.append(f"lce registry add . --name {self.root.name}")
        if not hermes_contract_exists:
            warnings.append("Hermes tool contract is missing.")
            suggested_commands.append("lce hermes contract --json")
        if context_freshness in {"unknown", "stale"}:
            warnings.append(f"Context freshness is {context_freshness}.")
            suggested_commands.append("lce update --json")
        if not any(commands.values()):
            warnings.append("No run/test/build/deploy commands were detected.")

        lceignore_exists = (self.root / ".lceignore").exists()
        ignored_sensitive = int(metadata.get("ignored_sensitive_files", 0) or 0)
        secrets_look_filtered = (
            bool(metadata)
            and "ignored_sensitive_files" in metadata
            and ignored_sensitive >= 0
            and not self._secrets_leaked_into_index()
        )
        config_path = self.context_dir / "config.yml"
        config_has_scan_section = False
        if config_path.exists():
            config_text = config_path.read_text(encoding="utf-8", errors="ignore")
            config_has_scan_section = "scan:" in config_text or "max_file_size_kb" in config_text

        ready_for_hermes = (
            self.context_dir.exists()
            and not missing
            and registry_entry_exists
            and hermes_contract_exists
            and context_freshness == "fresh"
            and not errors
        )
        checks = {
            "ai_context_exists": self.context_dir.exists(),
            "required_files_missing": missing,
            "core_files_present": all(
                (self.context_dir / name).exists() for name in self.CORE_REQUIRED_FILES
            ),
            "hermes_files_present": all(
                (self.context_dir / name).exists() for name in self.HERMES_REQUIRED_FILES
            ),
            "context_freshness": context_freshness,
            "registry_entry_exists": registry_entry_exists,
            "config_exists": config_path.exists(),
            "config_has_scan_settings": config_has_scan_section,
            "lceignore_present": lceignore_exists,
            "ignored_sensitive_files": ignored_sensitive,
            "secrets_appear_filtered": secrets_look_filtered,
            "commands_detected": any(commands.values()),
            "git_status": project_service.git_status(),
            "missing_task_history": not (self.context_dir / "task-history.md").exists(),
            "missing_coding_rules": not (self.context_dir / "coding-rules.md").exists(),
            "hermes_contract_available": hermes_contract_exists,
        }
        status = "ok" if ready_for_hermes else "warning"
        return {
            "status": status,
            "project_context_exists": self.context_dir.exists(),
            "registry_entry_exists": registry_entry_exists,
            "hermes_contract_exists": hermes_contract_exists,
            "context_freshness": context_freshness,
            "missing_files": missing,
            "warnings": sorted(set(warnings)),
            "errors": errors,
            "suggested_commands": sorted(set(suggested_commands)),
            "ready_for_hermes": ready_for_hermes,
            "checks": checks,
            "commands": commands,
        }

    def _secrets_leaked_into_index(self) -> bool:
        index_path = self.context_dir / "file-index.json"
        if not index_path.exists():
            return False
        try:
            data = read_json(index_path)
        except Exception:
            return False
        paths = [str(item.get("path", "")).lower() for item in data.get("files", [])]
        suspicious = (".env", "credentials.json", "secrets.yml", "secrets.yaml", "id_rsa")
        return any(
            path.endswith(name) or path.endswith(f"/{name}") or "/.env." in path
            for path in paths
            for name in suspicious
        )


class RegistryFreshness:
    @staticmethod
    def status(updated_at: str | None) -> str:
        if not updated_at:
            return "unknown"
        try:
            updated = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        except ValueError:
            return "unknown"
        return "fresh" if (datetime.now(UTC) - updated).days <= 7 else "stale"

    @staticmethod
    def registry_has_project(root: Path) -> bool:
        try:
            from lce.services.registry import RegistryService

            return RegistryService().has_path(root)
        except Exception:
            return False


def _json_block(data: Any) -> str:
    import json

    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True)
