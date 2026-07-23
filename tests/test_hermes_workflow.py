from __future__ import annotations

import json
import shutil
from pathlib import Path

from lce.cli.after_cmd import after
from lce.cli.brief_cmd import brief
from lce.cli.context_cmd import context
from lce.cli.doctor_cmd import doctor
from lce.cli.handoff_cmd import handoff
from lce.cli.hermes_cmd import contract
from lce.cli.init_cmd import init
from lce.cli.prompt_cmd import prompt
from lce.cli.registry_cmd import add, find, list_projects, remove
from lce.cli.scan_cmd import scan
from lce.cli.task_cmd import task
from lce.cli.update_cmd import update
from lce.scanner.ignore_rules import classify_ignore, load_ignore_rules
from lce.services.safety import SafetyScanner
from lce.utils.file_utils import read_json


def _json_output(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def _data(capsys) -> dict:
    payload = _json_output(capsys)
    assert payload["ok"] is True
    return payload["data"]


def _prepare_project(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    init()
    (tmp_path / "app.py").write_text("def run():\n    return True\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Example App\n\nA small app.\n", encoding="utf-8")
    scan(Path("."))


def _prepare_fixture_project(tmp_path: Path, monkeypatch) -> Path:
    source = Path(__file__).parent / "fixtures" / "sample_project"
    project = tmp_path / "sample_project"
    shutil.copytree(source, project)
    monkeypatch.chdir(project)
    init()
    scan(Path("."))
    return project


def test_registry_add_list_find_remove_json(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("LCE_HOME", str(tmp_path / "home"))
    project = tmp_path / "project"
    project.mkdir()
    (project / ".ai-context").mkdir()

    add(project, name="test-project", json_output=True)
    added = _data(capsys)
    assert added["status"] == "added"
    assert added["project"]["name"] == "test-project"
    assert added["project"]["path"] == str(project.resolve())

    add(project, name="test-project", json_output=True)
    updated = _data(capsys)
    assert updated["status"] == "updated"

    list_projects(json_output=True)
    listed = _data(capsys)
    assert listed["projects"][0]["name"] == "test-project"
    assert len(listed["projects"]) == 1

    find("test-project", json_output=True)
    found = _data(capsys)
    assert found["status"] == "found"

    remove("test-project", json_output=True)
    removed = _data(capsys)
    assert removed["status"] == "removed"


def test_context_task_prompt_contract_handoff_json_and_files(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    _prepare_project(tmp_path, monkeypatch)
    capsys.readouterr()

    task("Test Hermes-compatible context generation", json_output=True)
    task_result = _data(capsys)
    assert task_result["status"] == "created"
    assert (tmp_path / task_result["path"]).exists()

    context(format="json", task="latest")
    context_result = _data(capsys)
    assert context_result["project"]["name"] == tmp_path.name
    assert context_result["current_task"]["title"] == "Test Hermes-compatible context generation"

    brief(json_output=True)
    brief_result = _data(capsys)
    assert brief_result["project_name"] == tmp_path.name
    assert (tmp_path / ".ai-context" / "hermes" / "project-brief.json").exists()

    prompt(target="hermes", task="latest")
    prompt_output = capsys.readouterr().out
    assert "Hermes Orchestrator Prompt" in prompt_output
    assert (tmp_path / ".ai-context" / "prompts" / "hermes.md").exists()

    handoff(to="hermes", task="latest", format="json")
    handoff_result = _data(capsys)
    assert handoff_result["to"] == "hermes"
    handoff(to="hermes", task="latest", format="markdown")
    assert (tmp_path / ".ai-context" / "hermes" / "handoff.md").exists()
    capsys.readouterr()

    contract(json_output=True)
    contract_result = _data(capsys)
    assert contract_result["tool"] == "lce"
    assert "project_registry" in contract_result["capabilities"]
    assert contract_result["output_schema_convention"]["success"]["ok"] is True
    assert (tmp_path / ".ai-context" / "hermes" / "tool-contract.json").exists()


def test_after_and_doctor_json(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("LCE_HOME", str(tmp_path / "home"))
    _prepare_project(tmp_path, monkeypatch)
    capsys.readouterr()
    add(tmp_path, name=tmp_path.name, json_output=True)
    capsys.readouterr()
    task("Update app", json_output=True)
    capsys.readouterr()
    (tmp_path / "app.py").write_text("def run():\n    return False\n", encoding="utf-8")

    after(json_output=True)
    result = _data(capsys)
    assert result["status"] == "updated"
    assert result["task_status"] == "pending_validation"
    assert result["scanned"] is True
    assert result["no_scan"] is False
    assert ".ai-context/hermes/current-state.json" in result["updated_context_files"]
    assert ".ai-context/file-index.json" in result["updated_context_files"]

    doctor(json_output=True)
    doctor_result = _data(capsys)
    assert doctor_result["checks"]["ai_context_exists"] is True
    assert doctor_result["checks"]["hermes_contract_available"] is True
    assert doctor_result["checks"]["core_files_present"] is True
    assert "ignored_patterns_configured" not in doctor_result["checks"]
    assert "suspicious_secrets_not_indexed" not in doctor_result["checks"]
    assert doctor_result["ready_for_hermes"] is True
    assert doctor_result["missing_files"] == []


def test_secret_filtering_records_env_names_without_values(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("DATABASE_URL=secret\nJWT_SECRET=value\n", encoding="utf-8")
    rules = load_ignore_rules(tmp_path)

    assert classify_ignore(tmp_path / ".env", tmp_path, rules) is not None
    summary = SafetyScanner(tmp_path).env_summary()
    assert summary == {
        "env_files_detected": [".env"],
        "variables": ["DATABASE_URL", "JWT_SECRET"],
        "values_indexed": False,
    }


def test_update_writes_required_hermes_files(tmp_path: Path, monkeypatch) -> None:
    _prepare_project(tmp_path, monkeypatch)

    required = [
        ".ai-context/index.json",
        ".ai-context/project.md",
        ".ai-context/architecture.md",
        ".ai-context/runbook.md",
        ".ai-context/task-history.md",
        ".ai-context/coding-rules.md",
        ".ai-context/known-issues.md",
        ".ai-context/hermes/tool-contract.json",
        ".ai-context/hermes/project-brief.json",
        ".ai-context/hermes/current-state.json",
        ".ai-context/tasks",
        ".ai-context/prompts",
    ]
    for relative in required:
        assert (tmp_path / relative).exists()
    assert read_json(tmp_path / ".ai-context" / "index.json")["version"] == 1


def test_sample_fixture_context_generation_and_secret_filtering(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    project = _prepare_fixture_project(tmp_path, monkeypatch)
    capsys.readouterr()
    (project / "backend.py").write_text(
        "def get_status() -> dict[str, str]:\n    return {'status': 'ready'}\n",
        encoding="utf-8",
    )

    update(json_output=True)
    update_result = _data(capsys)
    assert update_result["status"] == "updated"
    assert "backend.py" in update_result["modified_files"]

    task("Validate fixture context", json_output=True)
    task_result = _data(capsys)
    assert (project / task_result["path"]).exists()

    context(format="json", task="latest")
    context_result = _data(capsys)
    indexed_paths = {
        item["path"] for item in read_json(project / ".ai-context" / "file-index.json")["files"]
    }
    assert "backend.py" in indexed_paths
    assert "frontend.js" in indexed_paths
    assert ".env" not in indexed_paths
    assert context_result["project"]["name"] == "sample_project"

    generated_context = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in (project / ".ai-context").rglob("*")
        if path.is_file()
    )
    assert "super-fake-secret-value" not in generated_context
    assert "postgres://user:password@example.local/db" not in generated_context
    assert "DATABASE_URL" in generated_context
