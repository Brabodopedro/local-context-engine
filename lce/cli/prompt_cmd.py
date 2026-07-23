from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from lce.generators.prompt_generator import SUPPORTED_TARGETS, generate_prompt
from lce.generators.task_context_generator import latest_task_dir
from lce.models.context_models import TaskContext
from lce.services.project_context import PromptService, TaskService
from lce.utils.file_utils import read_json, write_text

console = Console()


def _resolve_task_pack(context_dir: Path, task: str | None) -> Path | None:
    service = TaskService(context_dir)
    pack = service.resolve_pack_dir(task or "latest")
    if pack is not None:
        return pack
    if task in {None, "latest"}:
        return latest_task_dir(context_dir)
    candidate = context_dir / "tasks" / task
    return candidate if candidate.is_dir() else None


def _prompt_from_pack(task_dir: Path, target: str, compact: bool) -> str:
    relevant_path = task_dir / "relevant-files.json"
    if not relevant_path.exists():
        raise typer.BadParameter(f"Missing relevant-files.json in {task_dir}")
    data = read_json(relevant_path)
    compatibility_files = data.get("files", [])
    primary_files = data["primary_files"] if "primary_files" in data else compatibility_files
    context = TaskContext(
        task=data["task"],
        slug=data.get("slug") or data.get("task_id") or task_dir.name,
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
    return generate_prompt(context, target, compact=compact)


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
    normalized_target = target.lower()

    # Hermes remains orchestrator-oriented via PromptService.
    if normalized_target == "hermes":
        content = PromptService(context_dir).render(normalized_target, task, compact=compact)
        prompt_path = output_file or PromptService(context_dir).write_target_prompt(
            normalized_target,
            content,
        )
        if output_file:
            write_text(output_file, content)
        console.print(content)
        console.print("")
        console.print(f"[green]Wrote prompt:[/green] {prompt_path}")
        return

    task_dir = _resolve_task_pack(context_dir, task)
    if task_dir is not None and (task_dir / "relevant-files.json").exists():
        try:
            content = _prompt_from_pack(task_dir, normalized_target, compact)
        except ValueError as error:
            raise typer.BadParameter(str(error)) from error
        suffix = f"{normalized_target}-compact" if compact else normalized_target
        prompt_path = output_file or (task_dir / f"agent-prompt-{suffix}.md")
        write_text(prompt_path, content)
        # Keep shared prompts/ in sync for non-hermes targets when possible.
        PromptService(context_dir).write_target_prompt(normalized_target, content)
        console.print(content)
        console.print("")
        console.print(f"[green]Wrote prompt:[/green] {prompt_path}")
        console.print(f"Supported targets: {', '.join(sorted(SUPPORTED_TARGETS))}")
        return

    # Fallback when no classic pack exists yet.
    if TaskService(context_dir).load_task(task or "latest"):
        content = PromptService(context_dir).render(normalized_target, task, compact=compact)
        prompt_path = output_file or PromptService(context_dir).write_target_prompt(
            normalized_target,
            content,
        )
        if output_file:
            write_text(output_file, content)
        console.print(content)
        console.print("")
        console.print(f"[green]Wrote prompt:[/green] {prompt_path}")
        return

    raise typer.BadParameter(
        'No task context found. Run `lce task "Describe the work"` first.'
    )
