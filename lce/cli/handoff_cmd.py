from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.project_context import HandoffService
from lce.utils.file_utils import write_text

console = Console()


def handoff(
    to: Annotated[str, typer.Option("--to", help="Target agent.")] = "hermes",
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    task: Annotated[str | None, typer.Option("--task", help="Task id or latest.")] = "latest",
    format: Annotated[str, typer.Option("--format", help="json or markdown.")] = "markdown",
) -> None:
    """Generate an agent handoff package."""
    service = HandoffService(output)
    if format == "json":
        try:
            print_json(ok(service.build(to, task)))
        except Exception as error:
            print_json_error(
                exception_code(error),
                str(error),
                ["lce task \"Describe task\" --json", "lce handoff --to hermes --format json"],
            )
        return
    if format != "markdown":
        raise typer.BadParameter("format must be json or markdown")
    content = service.render_markdown(to, task)
    if to.lower() == "hermes":
        write_text(output / "hermes" / "handoff.md", content)
    console.print(content)
