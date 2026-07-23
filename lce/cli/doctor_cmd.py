from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from lce.services.io import ok, print_json
from lce.services.project_context import DoctorService

console = Console()


def doctor(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print machine-readable JSON only."),
    ] = False,
) -> None:
    """Check whether .ai-context is healthy."""
    report = DoctorService(output).check()
    if json_output:
        print_json(ok(report))
        return

    table = Table(title="Local Context Engine Doctor")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Details")

    checks = report.get("checks", {})
    table.add_row(
        ".ai-context exists",
        "[green]ok[/green]" if checks.get("ai_context_exists") else "[red]missing[/red]",
        str(output),
    )
    table.add_row(
        ".lceignore",
        "[green]present[/green]" if checks.get("lceignore_present") else "[yellow]missing[/yellow]",
        ".lceignore",
    )
    table.add_row(
        "config.yml",
        "[green]ok[/green]" if checks.get("config_exists") else "[yellow]missing[/yellow]",
        (
            "scan settings present"
            if checks.get("config_has_scan_settings")
            else "scan settings incomplete"
        ),
    )
    table.add_row(
        "core context files",
        "[green]ok[/green]" if checks.get("core_files_present") else "[yellow]incomplete[/yellow]",
        "",
    )
    hermes_status = (
        "[green]ok[/green]" if checks.get("hermes_files_present") else "[yellow]incomplete[/yellow]"
    )
    table.add_row(
        "hermes memory files",
        hermes_status,
        "",
    )
    for name in report.get("missing_files", []):
        table.add_row(name, "[yellow]missing[/yellow]", "")

    table.add_row(
        "context freshness",
        "[green]ok[/green]"
        if report.get("context_freshness") == "fresh"
        else f"[yellow]{report.get('context_freshness')}[/yellow]",
        str(report.get("context_freshness")),
    )
    table.add_row(
        "registry entry",
        "[green]ok[/green]" if report.get("registry_entry_exists") else "[yellow]missing[/yellow]",
        "",
    )
    table.add_row(
        "secrets appear filtered",
        "[green]ok[/green]"
        if checks.get("secrets_appear_filtered")
        else "[yellow]check[/yellow]",
        f"ignored_sensitive_files={checks.get('ignored_sensitive_files', 0)}",
    )
    table.add_row(
        "ready_for_hermes",
        "[green]yes[/green]" if report.get("ready_for_hermes") else "[yellow]no[/yellow]",
        report.get("status", ""),
    )

    console.print(table)
    for warning in report.get("warnings", []):
        console.print(f"[yellow]Warning:[/yellow] {warning}")
    for error in report.get("errors", []):
        console.print(f"[red]Error:[/red] {error}")
    for command in report.get("suggested_commands", [])[:5]:
        console.print(f"[cyan]Suggested:[/cyan] {command}")

    if report.get("errors") or report.get("missing_files"):
        raise typer.Exit(code=1)
