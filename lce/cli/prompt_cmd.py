from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.generators.prompt_generator import SUPPORTED_TARGETS, generate_prompt
from lce.generators.task_context_generator import latest_task_dir
from lce.models.context_models import TaskContext
from lce.services.project_context import PromptService
from lce.utils.file_utils import read_json, write_text

console = Console()


def prompt(
    target: Annotated[
        str,
        typer.Option("--target", "-t", help="AI coding agent target."),
    ] = "generic",
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Context folder, or output file when a suffix is provided.",
        ),
    ] = Path(".ai-context"),
    task: Annotated[
        str | None,
        typer.Option("--task", help="Task id or latest."),
    ] = "latest",
    compact: Annotated[
        bool,
        typer.Option("--compact", help="Generate a compact prompt for local LLMs."),
    ] = False,
) -> None:
    """Generate a prompt for an AI coding agent from the latest task folder."""
    context_dir = output if output.suffix == "" else Path(".ai-context")
    output_file = output if output.suffix else None

    if target.lower() == "hermes" or task not in {None, "latest"}:
        content = PromptService(context_dir).render(target, task, compact=compact)
        prompt_path = output_file or PromptService(context_dir).write_target_prompt(
            target.lower(),
            content,
        )
        if output_file:
            write_text(output_file, content)
        console.print(content)
        console.print("")
        console.print(f"[green]Wrote prompt:[/green] {prompt_path}")
        return

    task_dir = latest_task_dir(context_dir)
    if task_dir is None:
        raise typer.BadParameter("No task context found. Run `lce task \"...\"` first.")

    relevant_path = task_dir / "relevant-files.json"
    if not relevant_path.exists():
        raise typer.BadParameter(f"Missing relevant-files.json in {task_dir}")

    try:
        data = read_json(relevant_path)
        compatibility_files = data.get("files", [])
        primary_files = (
            data["primary_files"] if "primary_files" in data else compatibility_files
        )
        context = TaskContext(
            task=data["task"],
            slug=data["slug"],
            project_profile=data.get("project_profile", "generic"),
            detected_intents=data.get("detected_intents", []),
            detected_pipeline_phases=data.get("detected_pipeline_phases", []),
            primary_files=primary_files,
            secondary_files=data.get("secondary_files", []),
            context_files=data.get("context_files", []),
            avoid_files=data.get("avoid_files", []),
            relevant_files=compatibility_files,
            generated_files=[],
            validation_checklist=[],
        )
        content = generate_prompt(context, target, compact=compact)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    suffix = f"{target.lower()}-compact" if compact else target.lower()
    prompt_path = output_file or (task_dir / f"agent-prompt-{suffix}.md")
    write_text(prompt_path, content)
    console.print(content)
    console.print("")
    console.print(f"[green]Wrote prompt:[/green] {prompt_path}")
    console.print(f"Supported targets: {', '.join(sorted(SUPPORTED_TARGETS))}")
