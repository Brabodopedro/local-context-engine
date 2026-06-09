from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from lce.services.io import exception_code, ok, print_json, print_json_error
from lce.services.registry import RegistryService

registry_app = typer.Typer(help="Manage the global LCE project registry.")
console = Console()


@registry_app.command("add")
def add(
    path: Annotated[Path, typer.Argument(help="Project path to register.")] = Path("."),
    name: Annotated[str | None, typer.Option("--name", help="Registry name.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    try:
        result = RegistryService().add(path, name=name)
    except Exception as error:
        if json_output:
            print_json_error(
                exception_code(error),
                str(error),
                ["lce registry add <path> --name <name>"],
            )
        raise typer.BadParameter(str(error)) from error
    if json_output:
        print_json(ok(result))
        return
    console.print(f"[green]Registered project:[/green] {result['project']['name']}")


@registry_app.command("list")
def list_projects(
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    try:
        result = RegistryService().list()
    except Exception as error:
        if json_output:
            print_json_error(
                exception_code(error),
                str(error),
                ["mkdir -p ~/.lce", "lce registry list --json"],
            )
        raise typer.BadParameter(str(error)) from error
    if json_output:
        print_json(ok(result))
        return
    table = Table(title="LCE Project Registry")
    table.add_column("Name")
    table.add_column("Path")
    table.add_column("Status")
    for project in result.get("projects", []):
        table.add_row(project["name"], project["path"], project["status"])
    console.print(table)


@registry_app.command("find")
def find(
    name: Annotated[str, typer.Argument(help="Project name or partial name.")],
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    try:
        result = RegistryService().find(name)
    except Exception as error:
        if json_output:
            print_json_error(
                exception_code(error),
                str(error),
                ["lce registry add . --name <name>", "lce registry find <name> --json"],
            )
        raise typer.BadParameter(str(error)) from error
    if json_output:
        print_json(ok(result))
        return
    if result["status"] == "found":
        project = result["project"]
        console.print(f"{project['name']}: {project['path']}")
    elif result["status"] == "matched":
        for project in result["projects"]:
            console.print(f"{project['name']}: {project['path']}")
    else:
        console.print(f"[yellow]No project found for {name}[/yellow]")


@registry_app.command("remove")
def remove(
    name: Annotated[str, typer.Argument(help="Project name to remove.")],
    json_output: Annotated[bool, typer.Option("--json", help="Print JSON only.")] = False,
) -> None:
    try:
        result = RegistryService().remove(name)
    except Exception as error:
        if json_output:
            print_json_error(
                exception_code(error),
                str(error),
                ["lce registry list --json", "lce registry remove <name> --json"],
            )
        raise typer.BadParameter(str(error)) from error
    if json_output:
        print_json(ok(result))
        return
    console.print(f"{result['status']}: {name}")
