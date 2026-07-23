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
    no_scan: Annotated[
        bool,
        typer.Option(
            "--no-scan",
            help="Skip repository rescan/update after recording handoff state.",
        ),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    """Refresh project memory after coding changes.

    By default this also rescans the repository and refreshes code-context
    artifacts (file index, code map, agent context). Use --no-scan to only
    update task/handoff memory without rescanning source files.
    """
    try:
        result = AfterService(output).run(no_scan=no_scan)
    except Exception as error:
        if json_output:
            print_json_error(exception_code(error), str(error), ["lce update --json"])
        raise
    if json_output:
        print_json(ok(result))
        return
    console.print(f"[green]{result['status']}[/green]")
    console.print(f"Changed files: {len(result['changed_files'])}")
    if result.get("scanned"):
        console.print("[green]Rescanned repository and refreshed code context.[/green]")
    elif no_scan:
        console.print("[yellow]Skipped rescan (--no-scan).[/yellow]")
