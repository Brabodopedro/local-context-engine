from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.project_context import ProjectContextService

console = Console()


def brief(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    """Generate a compact project brief for agents."""
    try:
        service = ProjectContextService(output)
        service.ensure_structure()
        data = service.build_brief()
        service.refresh_memory()
    except Exception as error:
        if json_output:
            print_json_error(exception_code(error), str(error), ["lce update --json"])
        raise
    if json_output:
        print_json(ok(data))
        return
    console.print(f"[bold]{data['project_name']}[/bold]")
    console.print(data["architecture_summary"])
