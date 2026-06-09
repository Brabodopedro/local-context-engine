from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.project_context import AfterService

console = Console()


def after(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    """Refresh project memory after a coding agent modifies files."""
    try:
        result = AfterService(output).run()
    except Exception as error:
        if json_output:
            print_json_error(exception_code(error), str(error), ["lce update --json"])
        raise
    if json_output:
        print_json(ok(result))
        return
    console.print(f"[green]{result['status']}[/green]")
    console.print(f"Changed files: {len(result['changed_files'])}")
