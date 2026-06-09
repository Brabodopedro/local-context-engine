from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.project_context import ProjectContextService

console = Console()


def context(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    task: Annotated[str | None, typer.Option("--task", help="Task id or latest.")] = None,
    format: Annotated[str, typer.Option("--format", help="json or markdown.")] = "markdown",
) -> None:
    """Print minimum useful context for an agent."""
    service = ProjectContextService(output)
    if format == "json":
        try:
            print_json(ok(service.build_context(task)))
        except Exception as error:
            print_json_error(
                exception_code(error),
                str(error),
                ["lce init", "lce scan .", "lce update --json"],
            )
        return
    if format != "markdown":
        raise typer.BadParameter("format must be json or markdown")
    console.print(service.render_context_markdown(task))
