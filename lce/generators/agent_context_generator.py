from __future__ import annotations

from lce.models.context_models import FileIndex, RepoMap

AGENT_RULES = """# Agent Rules

- Read `.ai-context/overview.md` and `.ai-context/code-map.md` before making changes.
- Use `.ai-context/code-intelligence.json` to locate symbols, entry points, and imports.
- Use `.ai-context/file-index.json` to locate relevant files.
- Do not modify environment files unless explicitly requested.
- Do not modify migrations unless explicitly requested.
- Prefer small, focused changes.
- Follow existing test conventions (fixtures, factories, helpers, naming).
- Add or update unit tests for changed logic.
- Add or update feature/integration tests for the requirement flow.
- Cover every requested acceptance criterion with automated tests.
- Detail every functional and non-functional requirement before implementing it.
- Record where each requirement was completed in the task traceability markdown.
- Update documentation when public behavior changes.
"""


def generate_agent_context(
    repo_map: RepoMap,
    file_index: FileIndex,
    *,
    important_files: list | None = None,
) -> str:
    if important_files is None:
        important_files = file_index.files[:12]
    directories = repo_map.directories[:20]
    stack = repo_map.project.detected_stack or ["Unknown"]

    lines = [
        "# Agent Context",
        "",
        "## Project Overview",
        "",
        f"- Project: {repo_map.project.name}",
        f"- Root: {repo_map.project.root}",
        "",
        "## Detected Stack",
        "",
        *[f"- {item}" for item in stack],
        "",
        "## Repository Summary",
        "",
        f"- Total files seen: {repo_map.summary.total_files}",
        f"- Indexed files: {repo_map.summary.indexed_files}",
        f"- Ignored files: {repo_map.summary.ignored_files}",
        "",
        "## Context Layers",
        "",
        "- `overview.md` — one-screen project summary (read first).",
        "- `code-map.md` — architecture map with entry points, domains, and symbols.",
        "- `code-intelligence.json` — machine-readable symbol index and import graph.",
        "- `file-index.json` — per-file metadata and lightweight analysis.",
        "",
        "## Main Directories",
        "",
    ]
    lines.extend(f"- `{directory.path}`: {directory.purpose}" for directory in directories)
    lines.extend(
        [
            "",
            "## Important Files",
            "",
        ]
    )
    lines.extend(
        f"- `{file.path}` ({file.language}, {file.size_lines} lines): {file.summary}"
        for file in important_files
    )
    lines.extend(
        [
            "",
            "## Agent Rules",
            "",
            "- Read `.ai-context/overview.md` and `.ai-context/code-map.md` before making changes.",
            "- Use `.ai-context/code-intelligence.json` for symbol lookup and import navigation.",
            "- Use `.ai-context/file-index.json` to locate relevant files.",
            "- Do not modify environment files unless explicitly requested.",
            "- Do not modify migrations unless explicitly requested.",
            "- Prefer small, focused changes.",
            "- Follow existing test conventions (fixtures, factories, helpers, naming).",
            "- Add or update unit tests for changed logic.",
            "- Add or update feature/integration tests for the requirement flow.",
            "- Cover every requested acceptance criterion with automated tests.",
            "- Detail every functional and non-functional requirement before implementing it.",
            "- Record where each requirement was completed in the task traceability markdown.",
            "- Update documentation when public behavior changes.",
            "",
            "## Recommended Workflow For AI Agents",
            "",
            "1. Read `overview.md` first.",
            "2. Consult `code-map.md` or search `code-intelligence.json` for symbols and paths.",
            "3. For a specific task, read the generated task context in `tasks/<slug>/`.",
            "4. Open only relevant source files before expanding the search.",
            "5. Avoid unrelated refactors.",
            "6. Implement the change, then add unit and feature/integration tests.",
            "7. Run the relevant test suite and update documentation when behavior changes.",
            "8. Record each delivered requirement and its location in the traceability markdown.",
            "",
        ]
    )
    return "\n".join(lines)
