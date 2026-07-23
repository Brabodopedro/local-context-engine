from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.generators.task_context_generator import (
    generate_task_context,
    render_agent_prompt,
    render_compact_context,
    render_risk_map,
    render_task_context,
    render_validation_checklist,
)
from lce.scanner.scan_config import load_project_profile, load_task_budget
from lce.services.io import ok, print_json, print_json_error
from lce.services.project_context import ProjectContextService, TaskService
from lce.store.context_store import ContextStore
from lce.utils.file_utils import write_json, write_text

console = Console()


def task(
    task_description: Annotated[
        str | None,
        typer.Argument(help="Task description, or list/latest/show."),
    ] = None,
    task_id: Annotated[
        str | None,
        typer.Argument(help="Task id for `lce task show <id>`."),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Context folder."),
    ] = Path(".ai-context"),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print machine-readable JSON only."),
    ] = False,
) -> None:
    """Generate a deterministic task-specific context pack."""
    service = TaskService(output)
    if task_description is None:
        message = (
            'No task description provided. Examples: '
            'lce task "add auth", lce task list, lce task latest, lce task show <id>.'
        )
        if json_output:
            print_json_error(
                "TASK_DESCRIPTION_REQUIRED",
                message,
                ['lce task "Describe the work"', "lce task list"],
            )
        raise typer.BadParameter(message)
    if task_description == "list":
        result = service.list_tasks()
        tasks = result.get("tasks", [])
        if json_output:
            print_json(ok(result))
        elif not tasks:
            console.print("[yellow]No tasks yet. Run:[/yellow] lce task \"Describe the work\"")
        else:
            for item in tasks:
                console.print(f"{item['task_id']} [{item['status']}] {item['title']}")
        return
    if task_description == "latest":
        result = service.latest()
        if json_output:
            print_json(ok(result or {}))
        elif not result:
            console.print("[yellow]No tasks yet. Run:[/yellow] lce task \"Describe the work\"")
        else:
            console.print(result)
        return
    if task_description == "show":
        if not task_id:
            message = "Usage: lce task show <task_id>"
            if json_output:
                print_json_error("TASK_ID_REQUIRED", message, ["lce task list"])
            raise typer.BadParameter(message)
        result = service.load_task(task_id)
        if json_output:
            print_json(ok(result or {}))
        elif not result:
            console.print(f"[yellow]Task not found:[/yellow] {task_id}")
        else:
            console.print(result)
        return

    store = ContextStore(output)
    file_index_path = output / "file-index.json"
    if not file_index_path.exists():
        if json_output:
            print_json_error(
                "CONTEXT_NOT_SCANNED",
                "Run lce scan . before generating a task context.",
                ["lce init", "lce scan .", "lce update --json"],
            )
        raise typer.BadParameter("Run `lce scan .` before generating a task context.")

    allocated_task_id = service.allocate_task_id(task_description)
    pack_dir = f"tasks/{allocated_task_id}"
    file_index = store.read_file_index()
    context = generate_task_context(
        file_index,
        task_description,
        budget=load_task_budget(output),
        profile=load_project_profile(output),
        slug=allocated_task_id,
    )
    task_dir = output / "tasks" / allocated_task_id
    write_text(task_dir / "task-context.md", render_task_context(context))
    write_text(task_dir / "compact-context.md", render_compact_context(context, file_index))
    write_json(
        task_dir / "relevant-files.json",
        {
            "task": context.task,
            "task_id": allocated_task_id,
            "slug": context.slug,
            "pack_dir": pack_dir,
            "project_profile": context.project_profile,
            "context_budget": {
                "max_primary_files": context.max_primary_files,
                "max_secondary_files": context.max_secondary_files,
                "max_context_files": context.max_context_files,
                "max_avoid_files": context.max_avoid_files,
            },
            "detected_intents": context.detected_intents,
            "detected_pipeline_phases": context.detected_pipeline_phases,
            "primary_files": [file.model_dump() for file in context.primary_files],
            "secondary_files": [file.model_dump() for file in context.secondary_files],
            "context_files": [file.model_dump() for file in context.context_files],
            "avoid_files": [file.model_dump() for file in context.avoid_files],
            "files": [file.model_dump() for file in context.relevant_files],
        },
    )
    write_text(task_dir / "risk-map.md", render_risk_map(context))
    write_text(task_dir / "validation-checklist.md", render_validation_checklist(context))
    write_text(task_dir / "agent-prompt.md", render_agent_prompt(context, "generic"))
    relevant_paths = [file.path for file in context.primary_files + context.secondary_files]
    task_entry = service.create_task_markdown(
        task_description,
        relevant_paths,
        task_id=allocated_task_id,
        pack_dir=pack_dir,
    )
    ProjectContextService(output).refresh_memory()
    result = {
        "task_id": task_entry["task_id"],
        "path": task_entry["path"],
        "pack_dir": task_entry["pack_dir"],
        "status": "created",
        "next_commands": [
            f"lce context --task {task_entry['task_id']} --format json",
            f"lce prompt --target hermes --task {task_entry['task_id']}",
            f"lce prompt --target cline --task {task_entry['task_id']}",
        ],
    }

    if json_output:
        print_json(ok(result))
        return
    console.print(f"[green]Generated task context:[/green] {task_dir}")
    console.print(f"Task id: [bold]{allocated_task_id}[/bold]")
    console.print(f"Primary files: [bold]{len(context.primary_files)}[/bold]")
    console.print(f"Secondary files: [bold]{len(context.secondary_files)}[/bold]")
    console.print(f"Context files: [bold]{len(context.context_files)}[/bold]")
    console.print(f"Avoid files: [bold]{len(context.avoid_files)}[/bold]")
