from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from lce.generators.agent_context_generator import generate_agent_context
from lce.generators.code_intelligence_generator import select_important_files
from lce.generators.context_artifacts import write_code_intelligence_artifacts
from lce.generators.file_index_generator import generate_file_index
from lce.generators.repo_map_generator import generate_repo_map
from lce.scanner.file_scanner import scan_repository
from lce.scanner.scan_config import load_scan_config
from lce.store.context_store import ContextStore

console = Console()


def map_cmd(
    path: Annotated[
        Path,
        typer.Option("--path", "-p", help="Repository root to map."),
    ] = Path("."),
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output context folder."),
    ] = Path(".ai-context"),
    rescan: Annotated[
        bool,
        typer.Option("--rescan", help="Rescan the repository before generating the code map."),
    ] = False,
) -> None:
    """Generate or refresh code intelligence artifacts for AI navigation."""
    if not output.exists():
        raise typer.BadParameter("Missing .ai-context/. Run `lce init` and `lce scan .` first.")

    store = ContextStore(output)
    if rescan or not (output / "file-index.json").exists():
        if not path.exists():
            raise typer.BadParameter(f"Path does not exist: {path}")
        scan_config = load_scan_config(output)
        result = scan_repository(path, config=scan_config)
        file_index = generate_file_index(result.files)
        repo_map = generate_repo_map(result)
        root = result.root
    else:
        file_index = store.read_file_index()
        repo_map = store.read_repo_map()
        root = Path(repo_map.project.root)

    intelligence = write_code_intelligence_artifacts(store, file_index, repo_map, root)
    important_files = select_important_files(file_index, intelligence)
    store.write_text(
        "agent-context.md",
        generate_agent_context(repo_map, file_index, important_files=important_files),
    )

    table = Table(title="Local Context Engine Map")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Entry points", str(len(intelligence.entry_points)))
    table.add_row("Symbols indexed", str(sum(len(v) for v in intelligence.symbol_index.values())))
    table.add_row("Import edges", str(len(intelligence.import_graph)))
    table.add_row("Hub files", str(len(intelligence.hub_files)))
    table.add_row("Domains", str(len(intelligence.domains)))
    table.add_row("Output path", str(output))
    console.print(table)
