from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from lce import __version__
from lce.generators.agent_context_generator import generate_agent_context
from lce.generators.code_intelligence_generator import select_important_files
from lce.generators.context_artifacts import write_code_intelligence_artifacts
from lce.generators.file_index_generator import generate_file_index
from lce.generators.repo_map_generator import generate_repo_map
from lce.generators.update_generator import compare_file_indexes, render_last_update
from lce.models.context_models import UpdateSummary
from lce.scanner.file_scanner import scan_repository
from lce.scanner.scan_config import load_project_profile, load_scan_config
from lce.services.io import ok, print_json, print_json_error
from lce.services.project_context import ProjectContextService
from lce.store.context_store import ContextStore

console = Console()

DEFAULT_CONFIG_BODY = """version: 1
profile: {profile}
context_dir: .ai-context
default_output: .ai-context
scan:
  max_file_size_kb: 500
task:
  max_primary_files: 5
  max_secondary_files: 8
  max_context_files: 10
  max_avoid_files: 20
"""


def ensure_config_defaults(output: Path) -> None:
    """Fill missing config keys without wiping an existing profile."""
    config_path = output / "config.yml"
    profile = load_project_profile(output)
    if not config_path.exists():
        config_path.write_text(
            DEFAULT_CONFIG_BODY.format(profile=profile),
            encoding="utf-8",
        )
        return
    text = config_path.read_text(encoding="utf-8", errors="ignore")
    needs_rewrite = False
    if "profile:" not in text:
        needs_rewrite = True
    if "scan:" not in text or "max_file_size_kb:" not in text:
        needs_rewrite = True
    if "task:" not in text or "max_primary_files:" not in text:
        needs_rewrite = True
    if needs_rewrite:
        # Preserve detected profile; rewrite a complete deterministic template.
        config_path.write_text(
            DEFAULT_CONFIG_BODY.format(profile=profile),
            encoding="utf-8",
        )


def perform_context_refresh(path: Path, output: Path) -> UpdateSummary:
    """Rescan repository and rewrite core + Hermes memory artifacts."""
    ensure_config_defaults(output)
    store = ContextStore(output)
    previous_index = store.read_file_index()
    scan_config = load_scan_config(output)
    project_profile = load_project_profile(output)
    result = scan_repository(path, config=scan_config)
    current_index = generate_file_index(result.files)
    repo_map = generate_repo_map(result)
    updated_at = datetime.now(UTC).isoformat()
    summary = compare_file_indexes(
        previous_index=previous_index,
        current_index=current_index,
        updated_at=updated_at,
        ignored_files=result.ignored_files,
        skipped_large_files=result.skipped_large_files,
        ignored_sensitive_files=result.ignored_sensitive_files,
        ignored_binary_files=result.ignored_binary_files,
        lceignore_detected=result.lceignore_detected,
    )
    metadata = {
        "generated_at": updated_at,
        "updated_at": updated_at,
        "lce_version": __version__,
        "profile": project_profile,
        "root_path": str(result.root),
        "output_path": str(output.resolve()),
        "indexed_files": len(result.files),
        "ignored_files": result.ignored_files,
        "skipped_large_files": result.skipped_large_files,
        "ignored_sensitive_files": result.ignored_sensitive_files,
        "ignored_binary_files": result.ignored_binary_files,
        "lceignore_detected": result.lceignore_detected,
        "config_source": result.config_source,
        "last_update_added_files": summary.added_files,
        "last_update_modified_files": summary.modified_files,
        "last_update_removed_files": summary.removed_files,
    }

    store.write_json("repo-map.json", repo_map)
    store.write_json("file-index.json", current_index)
    intelligence = write_code_intelligence_artifacts(store, current_index, repo_map, result.root)
    important_files = select_important_files(current_index, intelligence)
    store.write_text(
        "agent-context.md",
        generate_agent_context(repo_map, current_index, important_files=important_files),
    )
    store.write_json("metadata.json", metadata)
    store.write_json("last-update.json", summary)
    store.write_text("last-update.md", render_last_update(summary))
    ProjectContextService(output, path).refresh_memory()
    return summary


def update(
    path: Annotated[
        Path,
        typer.Option("--path", "-p", help="Repository root to update."),
    ] = Path("."),
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print machine-readable JSON only."),
    ] = False,
) -> None:
    """Refresh .ai-context after files are added, modified, or removed."""
    if not output.exists():
        if json_output:
            print_json_error(
                "CONTEXT_NOT_INITIALIZED",
                ".ai-context was not found. Run lce init or lce update first.",
                ["lce init", "lce scan .", "lce update --json"],
            )
        raise typer.BadParameter("Missing .ai-context/. Run `lce init` and `lce scan .` first.")
    if not (output / "file-index.json").exists():
        if json_output:
            print_json_error(
                "CONTEXT_NOT_SCANNED",
                ".ai-context/file-index.json was not found. Run lce scan . first.",
                ["lce scan .", "lce update --json"],
            )
        raise typer.BadParameter("Missing .ai-context/file-index.json. Run `lce scan .` first.")

    summary = perform_context_refresh(path, output)
    memory_files = [
        ".ai-context/index.json",
        ".ai-context/hermes/project-brief.json",
        ".ai-context/hermes/tool-contract.json",
        ".ai-context/hermes/current-state.json",
    ]

    if json_output:
        print_json(ok(
            {
                "status": "updated",
                "updated_at": summary.updated_at,
                "added_files": summary.added_files,
                "modified_files": summary.modified_files,
                "removed_files": summary.removed_files,
                "indexed_files": summary.indexed_files,
                "ignored_files": summary.ignored_files,
                "updated_context_files": [
                    ".ai-context/repo-map.json",
                    ".ai-context/file-index.json",
                    ".ai-context/code-intelligence.json",
                    ".ai-context/agent-context.md",
                    ".ai-context/metadata.json",
                    ".ai-context/last-update.json",
                    ".ai-context/last-update.md",
                    *memory_files,
                ],
            }
        ))
        return
    _print_update_summary(summary)


def _print_update_summary(summary: UpdateSummary) -> None:
    table = Table(title="Local Context Engine Update")
    table.add_column("Metric")
    table.add_column("Count", justify="right")
    table.add_row("Added files", str(len(summary.added_files)))
    table.add_row("Modified files", str(len(summary.modified_files)))
    table.add_row("Removed files", str(len(summary.removed_files)))
    table.add_row("Indexed files", str(summary.indexed_files))
    table.add_row("Ignored files", str(summary.ignored_files))
    table.add_row("Skipped large files", str(summary.skipped_large_files))
    table.add_row("Ignored sensitive files", str(summary.ignored_sensitive_files))
    table.add_row("Ignored binary files", str(summary.ignored_binary_files))
    table.add_row(".lceignore detected", "yes" if summary.lceignore_detected else "no")
    console.print(table)

    changed_files = summary.added_files + summary.modified_files + summary.removed_files
    if not changed_files:
        console.print("[green]No indexed file changes detected.[/green]")
    elif len(changed_files) <= 20:
        console.print("[bold]Changed files:[/bold]")
        for path in summary.added_files:
            console.print(f"[green]+[/green] {path}")
        for path in summary.modified_files:
            console.print(f"[yellow]~[/yellow] {path}")
        for path in summary.removed_files:
            console.print(f"[red]-[/red] {path}")
    else:
        console.print(
            f"[yellow]{len(changed_files)} changed files. "
            "See .ai-context/last-update.md.[/yellow]"
        )
