from __future__ import annotations

from pathlib import Path

from lce.cli.after_cmd import after
from lce.cli.init_cmd import init
from lce.cli.prompt_cmd import prompt
from lce.cli.scan_cmd import scan
from lce.cli.task_cmd import task
from lce.cli.update_cmd import update
from lce.intelligence.entry_points import detect_entry_points
from lce.utils.file_utils import read_json, slugify


def test_slugify_truncates_long_names() -> None:
    long_title = "Phase 1 " + ("hardening-" * 40) + " complete"
    slug = slugify(long_title)
    assert len(slug) <= 80
    assert slug.count("-") >= 1


def test_task_uses_stable_task_id_as_pack_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("def run():\n    return True\n", encoding="utf-8")
    scan(Path("."))

    long_title = (
        "Phase 1 low-risk LCE hardening unify doctor checks link task pack dir "
        "in manifest fix false doctor security checks reduce placeholders "
        "document after vs update filter test entry points standardize empty "
        "states and cli errors complete config yml on update"
    )
    task(long_title)

    manifest = read_json(tmp_path / ".ai-context" / "tasks" / "index.json")
    latest = manifest["tasks"][-1]
    assert len(Path(latest["task_id"]).name) <= 120
    pack = tmp_path / ".ai-context" / latest["pack_dir"]
    assert pack.is_dir()
    assert (pack / "relevant-files.json").exists()
    assert (tmp_path / latest["path"]).exists()
    assert latest["slug"] == latest["task_id"]
    assert latest["pack_dir"] == f"tasks/{latest['task_id']}"


def test_update_completes_sparse_config_yml(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    scan(Path("."))
    config_path = tmp_path / ".ai-context" / "config.yml"
    config_path.write_text(
        "version: 1\ncontext_dir: .ai-context\ndefault_output: .ai-context\n",
        encoding="utf-8",
    )

    update()

    text = config_path.read_text(encoding="utf-8")
    assert "profile:" in text
    assert "max_file_size_kb:" in text
    assert "max_primary_files:" in text


def test_optional_memory_files_mark_not_applicable_for_cli_project(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("def run():\n    return True\n", encoding="utf-8")
    scan(Path("."))
    update()

    frontend = (tmp_path / ".ai-context" / "frontend.md").read_text(encoding="utf-8")
    mobile = (tmp_path / ".ai-context" / "mobile.md").read_text(encoding="utf-8")
    assert "Status: not applicable" in frontend
    assert "applicable: false" in frontend
    assert "Unknown. Generated as a placeholder" not in frontend
    assert "Status: not applicable" in mobile


def test_entry_points_skip_tests(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "if __name__ == '__main__':\n    pass\n",
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_main.py").write_text(
        "if __name__ == '__main__':\n    pass\n",
        encoding="utf-8",
    )

    points = detect_entry_points(tmp_path, {"main.py", "tests/test_main.py"})
    assert all(not point.file.startswith("tests/") for point in points)
    assert any(point.file == "main.py" for point in points)


def test_prompt_latest_uses_manifest_pack(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("def run():\n    return True\n", encoding="utf-8")
    scan(Path("."))
    task("Short validation task")
    older = tmp_path / ".ai-context" / "tasks" / "zzz-old-pack"
    older.mkdir(parents=True)
    (older / "relevant-files.json").write_text(
        '{"task":"old","slug":"zzz-old-pack","primary_files":[],'
        '"secondary_files":[],"context_files":[],"avoid_files":[],"files":[]}',
        encoding="utf-8",
    )

    prompt(target="cline", task="latest")
    output = capsys.readouterr().out
    assert "Short validation task" in output
    assert "zzz-old-pack" not in output


def test_after_no_scan_skips_rescan(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("def run():\n    return True\n", encoding="utf-8")
    scan(Path("."))
    task("Short validation task")
    capsys.readouterr()

    after(no_scan=True, json_output=True)
    payload = capsys.readouterr().out
    import json

    data = json.loads(payload)["data"]
    assert data["scanned"] is False
    assert data["no_scan"] is True


def test_after_help_documents_default_rescan() -> None:
    import re

    from typer.testing import CliRunner

    from lce.main import app

    result = CliRunner().invoke(app, ["after", "--help"], env={"COLUMNS": "120", "TERM": "dumb"})
    assert result.exit_code == 0
    # Rich/Typer may inject ANSI codes or wrap option names across lines in CI.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
    collapsed = re.sub(r"\s+", " ", plain).lower()
    assert "rescan" in collapsed
    assert "no-scan" in collapsed
    assert "by default" in collapsed
