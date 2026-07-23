from __future__ import annotations

import ast
import re
from pathlib import Path

from lce.models.context_models import EntryPoint
from lce.utils.file_utils import read_text

FASTAPI_ROUTE_RE = re.compile(
    r"@\s*(?:\w+\.)?(?:get|post|put|patch|delete|route)\s*\(\s*[\"']([^\"']*)[\"']",
    re.IGNORECASE,
)
TYPER_COMMAND_RE = re.compile(r"@\s*\w+\.command\s*\(\s*[\"']([^\"']*)[\"']")
CLICK_COMMAND_RE = re.compile(r"@\s*click\.command\s*\(\s*[\"']([^\"']*)[\"']")
EXPRESS_ROUTE_RE = re.compile(
    r"\.\s*(?:get|post|put|patch|delete)\s*\(\s*[\"']([^\"']*)[\"']",
    re.IGNORECASE,
)
MAIN_GUARD_RE = re.compile(r'if\s+__name__\s*==\s*[\'"]__main__[\'"]')


def detect_entry_points(root: Path, indexed_paths: set[str]) -> list[EntryPoint]:
    entry_points: list[EntryPoint] = []
    for relative_path in sorted(indexed_paths):
        normalized = relative_path.replace("\\", "/")
        if normalized.startswith("tests/") or "/tests/" in normalized:
            continue
        if normalized.startswith("test/") or normalized.startswith("__tests__/"):
            continue
        path = root / relative_path
        if not path.exists() or path.suffix not in {".py", ".js", ".jsx", ".ts", ".tsx"}:
            continue
        content = read_text(path)
        if relative_path.endswith(".py"):
            entry_points.extend(_detect_python_entry_points(relative_path, content))
        else:
            entry_points.extend(_detect_javascript_entry_points(relative_path, content))
    return sorted(entry_points, key=lambda item: (item.file, item.line, item.name))


def _detect_python_entry_points(relative_path: str, content: str) -> list[EntryPoint]:
    entry_points: list[EntryPoint] = []
    lines = content.splitlines()

    for line_no, line in enumerate(lines, start=1):
        for match in FASTAPI_ROUTE_RE.finditer(line):
            entry_points.append(
                EntryPoint(
                    file=relative_path,
                    line=line_no,
                    kind="api_route",
                    name=match.group(1) or "/",
                    description="FastAPI/Starlette route decorator",
                )
            )
        for match in TYPER_COMMAND_RE.finditer(line):
            entry_points.append(
                EntryPoint(
                    file=relative_path,
                    line=line_no,
                    kind="cli_command",
                    name=match.group(1),
                    description="Typer CLI command",
                )
            )
        for match in CLICK_COMMAND_RE.finditer(line):
            entry_points.append(
                EntryPoint(
                    file=relative_path,
                    line=line_no,
                    kind="cli_command",
                    name=match.group(1),
                    description="Click CLI command",
                )
            )

    if MAIN_GUARD_RE.search(content):
        match = MAIN_GUARD_RE.search(content)
        assert match is not None
        entry_points.append(
            EntryPoint(
                file=relative_path,
                line=_line_number(content, match.start()),
                kind="main_guard",
                name="__main__",
                description="Python script entry point",
            )
        )

    if relative_path in {"main.py", "app.py", "__main__.py"}:
        entry_points.append(
            EntryPoint(
                file=relative_path,
                line=1,
                kind="conventional_main",
                name=Path(relative_path).stem,
                description="Conventional Python entry file",
            )
        )

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return _dedupe_entry_points(entry_points)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main":
            entry_points.append(
                EntryPoint(
                    file=relative_path,
                    line=node.lineno,
                    kind="main_function",
                    name="main",
                    description="Top-level main() function",
                )
            )
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "Typer":
                entry_points.append(
                    EntryPoint(
                        file=relative_path,
                        line=node.lineno,
                        kind="cli_app",
                        name="typer_app",
                        description="Typer application bootstrap",
                    )
                )

    return _dedupe_entry_points(entry_points)


def _detect_javascript_entry_points(relative_path: str, content: str) -> list[EntryPoint]:
    entry_points: list[EntryPoint] = []
    lines = content.splitlines()

    for line_no, line in enumerate(lines, start=1):
        for match in EXPRESS_ROUTE_RE.finditer(line):
            entry_points.append(
                EntryPoint(
                    file=relative_path,
                    line=line_no,
                    kind="api_route",
                    name=match.group(1),
                    description="Express-style HTTP route",
                )
            )

    if relative_path.endswith(("index.js", "index.ts", "main.js", "main.ts")):
        entry_points.append(
            EntryPoint(
                file=relative_path,
                line=1,
                kind="conventional_main",
                name=Path(relative_path).stem,
                description="Conventional JavaScript/TypeScript entry file",
            )
        )

    return _dedupe_entry_points(entry_points)


def _line_number(content: str, index: int) -> int:
    return content.count("\n", 0, index) + 1


def _dedupe_entry_points(entry_points: list[EntryPoint]) -> list[EntryPoint]:
    seen: set[tuple[str, int, str, str]] = set()
    deduped: list[EntryPoint] = []
    for entry in entry_points:
        key = (entry.file, entry.line, entry.kind, entry.name)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entry)
    return deduped
