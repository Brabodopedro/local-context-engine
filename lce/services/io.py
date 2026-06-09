from __future__ import annotations

import json
from typing import Any

import typer


def print_json(data: Any) -> None:
    """Print deterministic JSON without Rich formatting."""
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))


def ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data}


def error_response(
    code: str,
    message: str,
    suggested_commands: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "suggested_commands": suggested_commands or [],
        },
    }


def print_json_error(
    code: str,
    message: str,
    suggested_commands: list[str] | None = None,
    exit_code: int = 1,
) -> None:
    print_json(error_response(code, message, suggested_commands))
    raise typer.Exit(code=exit_code)


def exception_code(error: Exception) -> str:
    if isinstance(error, FileNotFoundError):
        return "PATH_NOT_FOUND"
    if isinstance(error, PermissionError):
        return "REGISTRY_UNAVAILABLE"
    return "COMMAND_FAILED"
