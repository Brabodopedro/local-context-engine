from __future__ import annotations

from pathlib import Path

from lce.generators.code_intelligence_generator import (
    generate_code_intelligence,
    render_code_map,
    render_overview,
    select_important_files,
)
from lce.generators.context_artifacts import write_code_intelligence_artifacts
from lce.generators.file_index_generator import generate_file_index
from lce.generators.repo_map_generator import generate_repo_map
from lce.intelligence.import_resolver import resolve_import
from lce.models.context_models import FileIndex, FileInfo
from lce.scanner.file_scanner import scan_repository
from lce.store.context_store import ContextStore


def test_python_symbols_include_line_numbers(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n"
        "    pass\n\n"
        "def run():\n"
        "    return True\n",
        encoding="utf-8",
    )

    result = scan_repository(tmp_path)
    info = result.files[0]

    assert info.symbols
    class_symbol = next(symbol for symbol in info.symbols if symbol.name == "Service")
    run_symbol = next(symbol for symbol in info.symbols if symbol.name == "run")
    assert class_symbol.line == 1
    assert run_symbol.line == 4
    assert run_symbol.signature == "run()"


def test_code_intelligence_builds_import_graph_and_symbol_index(tmp_path: Path) -> None:
    package = tmp_path / "app"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "models.py").write_text("class User:\n    pass\n", encoding="utf-8")
    (package / "auth.py").write_text(
        "from app.models import User\n\n"
        "def create_token(user: User):\n"
        "    return 'token'\n",
        encoding="utf-8",
    )
    (package / "main.py").write_text(
        "from app.auth import create_token\n\n"
        "if __name__ == '__main__':\n"
        "    create_token(None)\n",
        encoding="utf-8",
    )

    scan = scan_repository(tmp_path)
    file_index = generate_file_index(scan.files)
    repo_map = generate_repo_map(scan)
    intelligence = generate_code_intelligence(file_index, repo_map, tmp_path)

    assert any(entry.file == "app/main.py" for entry in intelligence.entry_points)
    assert "create_token" in intelligence.symbol_index
    assert intelligence.symbol_index["create_token"][0].line == 3
    assert any(
        edge.source == "app/main.py" and edge.target == "app/auth.py"
        for edge in intelligence.import_graph
    )
    assert any(hub.path == "app/auth.py" for hub in intelligence.hub_files)


def test_resolve_import_maps_python_package_paths(tmp_path: Path) -> None:
    package = tmp_path / "lce"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "models.py").write_text("VALUE = 1\n", encoding="utf-8")

    file_index = FileIndex(
        files=[
            FileInfo(
                path="lce/models.py",
                language="Python",
                size_lines=1,
                summary="models",
            )
        ]
    )

    resolved = resolve_import("lce/cli/main.py", "lce.models", file_index)
    assert resolved == "lce/models.py"


def test_render_code_map_and_overview(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("def main():\n    pass\n", encoding="utf-8")

    scan = scan_repository(tmp_path)
    file_index = generate_file_index(scan.files)
    repo_map = generate_repo_map(scan)
    intelligence = generate_code_intelligence(file_index, repo_map, tmp_path)

    code_map = render_code_map(intelligence, file_index, repo_map)
    overview = render_overview(intelligence, file_index, repo_map)

    assert "# Code Map" in code_map
    assert "## Entry Points" in code_map
    assert "# Project Overview" in overview
    assert "code-intelligence.json" in overview


def test_select_important_files_prefers_entry_points_and_hubs(tmp_path: Path) -> None:
    package = tmp_path / "app"
    package.mkdir()
    (package / "models.py").write_text("class User:\n    pass\n", encoding="utf-8")
    (package / "auth.py").write_text(
        "from app.models import User\n\n"
        "def create_token(user: User):\n"
        "    return 'token'\n",
        encoding="utf-8",
    )
    (package / "main.py").write_text(
        "from app.auth import create_token\n\n"
        "if __name__ == '__main__':\n"
        "    create_token(None)\n",
        encoding="utf-8",
    )
    (package / "notes.md").write_text("# Notes\n", encoding="utf-8")

    scan = scan_repository(tmp_path)
    file_index = generate_file_index(scan.files)
    repo_map = generate_repo_map(scan)
    intelligence = generate_code_intelligence(file_index, repo_map, tmp_path)
    important = select_important_files(file_index, intelligence, limit=3)

    assert important[0].path in {"app/main.py", "app/auth.py"}


def test_write_code_intelligence_artifacts(tmp_path: Path) -> None:
    output = tmp_path / ".ai-context"
    output.mkdir()
    (tmp_path / "main.py").write_text("def main():\n    pass\n", encoding="utf-8")

    scan = scan_repository(tmp_path)
    file_index = generate_file_index(scan.files)
    repo_map = generate_repo_map(scan)
    store = ContextStore(output)

    write_code_intelligence_artifacts(store, file_index, repo_map, tmp_path)

    assert (output / "code-intelligence.json").exists()
    assert (output / "code-map.md").exists()
    assert (output / "overview.md").exists()

    intelligence = store.read_code_intelligence()
    assert intelligence.symbol_index


def test_scan_generates_code_intelligence_artifacts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    from lce.cli.init_cmd import init
    from lce.cli.scan_cmd import scan

    init()
    (tmp_path / "main.py").write_text("def main():\n    pass\n", encoding="utf-8")
    scan(Path("."))

    context_dir = tmp_path / ".ai-context"
    assert (context_dir / "code-map.md").exists()
    assert (context_dir / "overview.md").exists()
    assert (context_dir / "code-intelligence.json").exists()


def test_map_command_is_registered() -> None:
    from lce.main import app

    command_names = {command.name for command in app.registered_commands}
    assert "map" in command_names
