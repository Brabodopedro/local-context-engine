from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.project_context import HermesContractService

hermes_app = typer.Typer(help="Hermes Agent integration commands.")
console = Console()


@hermes_app.command("contract")
def contract(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    """Output the Hermes tool contract for LCE."""
    try:
        data = HermesContractService(output).write_contract()
    except Exception as error:
        if json_output:
            print_json_error(exception_code(error), str(error), ["lce init", "lce update --json"])
        raise
    if json_output:
        print_json(ok(data))
        return
    console.print_json(data=data)
