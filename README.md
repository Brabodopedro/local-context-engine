# Local Context Engine

Version: 1.3.0

Local Context Engine is a local context agent for AI coding workflows. It scans repositories, builds persistent local memory, and generates task-specific context packs so AI coding agents can work with less context, fewer mistakes, and better architectural awareness.

## Why This Exists

AI coding agents often spend their first minutes rediscovering the same repository facts: where the source code lives, which files matter, what stack is present, where tests are located, and which files should not be touched casually. That burns context and increases the chance of unrelated changes.

Local Context Engine creates a deterministic `.ai-context/` folder that can be read by tools like Cline, Codex, Claude Code, Copilot, Cursor, or local agents before they start editing.

The first version does not call an LLM. It uses filesystem scanning, extension-based language detection, lightweight analyzers, and keyword-based task relevance.

## How `.ai-context/` Works

After initialization and scanning, your repository gets:

- `.ai-context/agent-context.md`: human-readable context for AI agents.
- `.ai-context/file-index.json`: structured file metadata, languages, tags, functions, classes, and imports where supported.
- `.ai-context/repo-map.json`: project summary and directory map.
- `.ai-context/metadata.json`: generation metadata.
- `.ai-context/tasks/<task>/`: task-specific relevant files, risk map, checklist, and agent prompt.
- `.ai-context/specs/<spec>/`: specification packs for plan-first implementation.

## Main Workflow

```bash
lce init
lce scan .
lce task "add JWT authentication"
lce prompt --target cline
lce spec "prepare YouTube upload integration skeleton after render"
lce update
```

Then paste the generated prompt into your AI coding agent. The prompt tells the agent to read the persistent context first, inspect only relevant files initially, avoid unrelated changes, and report validation steps.

Run `lce update` after code changes to refresh `.ai-context/` and record added, modified, removed, and unchanged indexed files.

## Install

### Recommended: pipx (CLI usage)

Install from a local clone so the `lce` command is isolated and does not touch the global Python site-packages:

```bash
pipx install .
```

On Windows, if your username contains spaces, configure space-free pipx paths **before** installing:

```powershell
[Environment]::SetEnvironmentVariable("PIPX_HOME", "C:\pipx", "User")
[Environment]::SetEnvironmentVariable("PIPX_BIN_DIR", "C:\pipx\bin", "User")
$env:PIPX_HOME = "C:\pipx"
$env:PIPX_BIN_DIR = "C:\pipx\bin"
# Ensure C:\pipx\bin is on your user PATH, then:
pipx ensurepath
pipx install --force .
```

After installation, `lce` should resolve to `C:\pipx\bin\lce.exe` (Windows) or `~/.local/bin/lce` (Unix).

There is no `lce --version` flag. Check the installed package metadata instead:

```bash
pipx runpip local-context-engine show local-context-engine
```

### Fix conflicting Windows installs

If multiple `lce.exe` copies exist (for example a global/editable pip install plus an old pipx install), run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\fix-windows-install.ps1
```

The script uninstalls conflicting installs, reconfigures pipx paths without spaces, reinstalls from the local repository, runs tests in `.venv`, and validates `lce doctor` on a project that already has `.ai-context`.

### Development install

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Do **not** install the CLI globally with plain `pip install` for day-to-day use. Prefer pipx for the `lce` command and a project `.venv` for development/tests.

## CLI Commands

### `lce init`

You can initialize with the default generic profile:

```bash
lce init --profile generic
```

For AI/video/rendering repositories, use:

```bash
lce init --profile ai-video
```

Creates:

```text
.ai-context/
├── config.yml
├── agent-rules.md
└── README.md
```

### `lce scan <path> --output .ai-context`

Scans a repository and generates:

- `repo-map.json`
- `file-index.json`
- `agent-context.md`
- `metadata.json`

The scanner ignores common heavy or sensitive paths such as `.git`, `node_modules`, build folders, virtual environments, caches, storage folders, and `.env` files.

## Safe scanning with `.lceignore`

LCE ignores common heavy and sensitive files by default, including local environment files, keys, certificates, local databases, archives, videos, images, caches, build outputs, and `.ai-context/` itself. `.ai-context/` is generated output and is ignored as source input.

Each repository can add a `.lceignore` file at the repository root for project-specific exclusions. The MVP supports simple gitignore-like patterns: directory patterns ending with `/`, exact file names, wildcard extensions, nested paths, comments starting with `#`, and blank lines.

For video, AI, and media-heavy projects, ignore videos, generated outputs, model files, logs, and local storage. Example for AETHEL-like projects:

```gitignore
.ai-context/
storage/
outputs/
videos/
models/
logs/
tmp/
*.mp4
*.mov
*.mkv
*.pt
*.onnx
*.safetensors
.env
.env.*
```

By default, files larger than 500 KB are skipped. You can override this in `.ai-context/config.yml`:

```yaml
scan:
  max_file_size_kb: 500
```

### `lce update`

Refreshes an existing `.ai-context/` folder after files are added, modified, or removed.

The update command reuses the scanner, regenerates the base context files, compares the previous and current file indexes using SHA-256 content hashes, and writes:

- `last-update.md`
- `last-update.json`

It also updates `metadata.json` with the latest added, modified, and removed files.

### `lce task "<task description>"`

Creates a deterministic task context pack:

```text
.ai-context/tasks/add-jwt-authentication/
├── task-context.md
├── relevant-files.json
├── compact-context.md
├── risk-map.md
├── validation-checklist.md
└── agent-prompt.md
```

Task context generation uses deterministic relevance scoring in the MVP. It combines keyword matches with source-directory priority, file type weighting, and penalties for documentation, examples, and generated output. For example, auth-related tasks prioritize files containing terms like `auth`, `user`, `login`, `token`, `jwt`, `session`, `middleware`, and `security`. LLM-based semantic relevance will be added later.

Project profiles can refine deterministic task relevance. The `generic` profile is the default. The `ai-video` profile adds AI/video pipeline phases and module roles for render, worker, output, shared model, storage, upload, planning, quality, highlight, transcription, and ffmpeg workflows.

## Spec Engine

Spec Engine converts an implementation idea into a structured technical specification before coding.

```bash
lce spec "prepare YouTube upload integration skeleton after render"
```

This creates a deterministic specification folder:

```text
.ai-context/specs/prepare-youtube-upload-integration-skeleton-after-render/
├── spec.md
├── requirements.md
├── technical-plan.md
├── affected-context.json
├── acceptance-criteria.md
├── risks.md
├── validation-checklist.md
└── agent-prompt-local-llm.md
```

Workflow:

1. Generate context with LCE.
2. Generate a spec with `lce spec`.
3. Review the spec.
4. Send the spec-aware local LLM prompt to Cline/Qwen.
5. Approve the plan.
6. Only then allow implementation.

Spec generation is deterministic. It reuses `.ai-context/agent-context.md`, `.ai-context/file-index.json`, `.ai-context/repo-map.json`, project profiles, and task relevance logic where useful. It does not call OpenAI, Ollama, embeddings, vector databases, or external LLMs.

### `lce prompt --target <target>`

Generates an agent prompt from the latest task folder.

Supported targets:

- `generic`
- `cline`
- `codex`
- `copilot`
- `cursor`
- `claude`
- `local-llm`

## Local LLM workflow

Local coding models can struggle when too many source files are opened at once. `lce prompt --target local-llm` generates a plan-first compact prompt for workflows such as Cline with Qwen, DeepSeek Coder, CodeLlama, or other local models.

```bash
lce task "add YouTube private upload after render"
lce prompt --target local-llm
```

Then paste `agent-prompt-local-llm.md` into the coding agent. The prompt tells the model to read `compact-context.md` first, avoid opening source files initially, return a concise plan, choose the first single source file it would inspect, and wait for approval before reading or editing source files.

For compact prompts with another target:

```bash
lce prompt --target cline --compact
```

### `lce doctor`

Checks whether `.ai-context/` exists and includes expected scan outputs. Warnings are printed if no scan has been run or the context looks empty.

## Using LCE as a Hermes Tool

Hermes is an orchestrator agent. LCE is the local project memory and context layer Hermes can call before, during, and after coding work. The goal is that Hermes, Codex, Cline, Cursor, and local LLMs can read `.ai-context/` and immediately understand the project identity, architecture, conventions, important files, workflows, risks, and task-specific context without scanning the whole repository manually.

Hermes-facing commands support deterministic JSON on stdout with `--json` or `--format json`.
When JSON mode is enabled, stdout contains JSON only: no banners, progress bars, Markdown, warnings, or human logs. Diagnostics belong on stderr. Hermes should parse stdout as JSON and treat non-zero exits or `ok: false` as command failures.

Successful JSON responses use:

```json
{
  "ok": true,
  "data": {}
}
```

Predictable JSON failures use:

```json
{
  "ok": false,
  "error": {
    "code": "CONTEXT_NOT_INITIALIZED",
    "message": ".ai-context was not found. Run lce init or lce update first.",
    "suggested_commands": ["lce init", "lce scan .", "lce update --json"]
  }
}
```

```bash
lce registry add .
lce registry find microflix --json
lce update --json
lce brief --json
lce task "Fix generated video preview in mobile app" --json
lce context --task latest --format json
lce prompt --target hermes --task latest
lce handoff --to hermes --task latest --format markdown
lce hermes contract --json
lce after --json
lce doctor --json
```

The expanded `.ai-context/` structure includes best-effort memory files. Unknown areas are marked clearly instead of being invented.

```text
.ai-context/
├── index.json
├── project.md
├── architecture.md
├── runbook.md
├── stack.md
├── env.md
├── api.md
├── database.md
├── frontend.md
├── backend.md
├── mobile.md
├── workers.md
├── docker.md
├── deployment.md
├── decisions.md
├── task-history.md
├── coding-rules.md
├── known-issues.md
├── hermes/
│   ├── tool-contract.json
│   ├── project-brief.json
│   ├── current-state.json
│   └── handoff.md
├── prompts/
│   ├── hermes.md
│   ├── codex.md
│   ├── cline.md
│   ├── cursor.md
│   └── local-llm.md
└── tasks/
```

### Global project registry

LCE keeps a machine-local registry at `~/.lce/registry.json` by default. Tests and automation can override this with `LCE_HOME`.

```bash
lce registry add .
lce registry add /path/to/project --name microflix
lce registry list --json
lce registry find microflix --json
lce registry remove microflix --json
```

Example registry output:

```json
{
  "ok": true,
  "data": {
    "projects": [
      {
        "has_ai_context": true,
        "last_context_update": "2026-06-09T10:30:00+00:00",
        "name": "microflix",
        "path": "/Users/pedro/dev/MicroFlix",
        "stack": ["ios", "swift", "node", "docker"],
        "status": "fresh",
        "type": "mobile_backend_system"
      }
    ],
    "version": 1
  }
}
```

Registry paths are expanded, stored as absolute paths, and must exist. Adding an existing name or path updates the entry instead of creating duplicates.

### Hermes contract

`lce hermes contract --json` prints the tool contract and writes `.ai-context/hermes/tool-contract.json`.

```json
{
  "ok": true,
  "data": {
    "tool": "lce",
    "output_schema_convention": {
      "success": {"ok": true, "data": {}},
      "failure": {"ok": false, "error": {}}
    },
    "required_working_directory": "Run project-local commands from the repository root."
  }
}
```

### Context and handoff outputs

`lce brief --json` writes `.ai-context/hermes/project-brief.json` and returns a compact project summary with stack, purpose, architecture summary, modules, important files, run/test/build/deploy commands, known risks, and last update time.

`lce context --task latest --format json` returns the minimum useful coding-agent context:

```json
{
  "ok": true,
  "data": {
    "architecture": {},
    "coding_rules": [],
    "commands": {},
    "current_task": {},
    "important_files": [],
    "known_issues": [],
    "project": {},
    "relevant_context": [],
    "stack": [],
    "validation": []
  }
}
```

`lce handoff --to hermes --task latest --format markdown` writes `.ai-context/hermes/handoff.md` and includes the current task, compact project brief, relevant files, constraints, known issues, validation commands, expected output, and a post-task instruction to run `lce after`.

`lce handoff --to hermes --task latest --format json` returns the same handoff as parseable JSON.

### Doctor readiness

`lce doctor --json` is the readiness probe Hermes should call before delegating work. A correctly initialized project returns `ready_for_hermes: true`.

```json
{
  "ok": true,
  "data": {
    "project_context_exists": true,
    "registry_entry_exists": true,
    "hermes_contract_exists": true,
    "context_freshness": "fresh",
    "missing_files": [],
    "warnings": [],
    "errors": [],
    "suggested_commands": [],
    "ready_for_hermes": true
  }
}
```

### Safety rules

LCE never indexes secret values. `.env` files are ignored as source input; LCE may record only variable names for the environment summary.

Default safety exclusions include `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, local databases, virtual environments, dependency directories, build outputs, caches, `.git/`, archives, and video files. Repository-specific exclusions belong in `.lceignore`.

Example environment summary:

```json
{
  "env_files_detected": [".env"],
  "values_indexed": false,
  "variables": ["DATABASE_URL", "JWT_SECRET", "OPENAI_API_KEY"]
}
```

### Expected Hermes workflow

```bash
lce registry find microflix --json
cd /path/to/microflix
lce registry add . --name microflix
lce update --json
lce task "Fix generated video preview in mobile app" --json
lce context --task latest --format json
lce prompt --target hermes --task latest
# Hermes or another coding agent edits the project
lce after --json
```

## Recommended Coding Workflow

```bash
lce registry add . --name my-project
lce update --json
lce task "Implement feature X" --json
lce context --task latest --format json
lce prompt --target hermes --task latest
# Hermes/code agent edits
lce after --json
lce doctor --json
```

Hermes should call project-local LCE commands from the repository root, parse stdout as JSON for JSON-mode commands, use `.ai-context/hermes/` for contract, current state, project brief, and handoff artifacts, and run `lce after --json` after code edits to refresh project memory.

## Current MVP Features

- Python 3.12+ CLI built with Typer.
- Rich terminal output.
- Pydantic data models.
- Deterministic recursive repository scan.
- Default ignore rules for heavy and sensitive files.
- `.lceignore` support for repository-specific safe scanning.
- Large file skipping with metadata counters.
- Extension-based language detection.
- Python AST analyzer for imports, functions, and classes.
- JavaScript and TypeScript regex analyzer for imports, functions, classes, and simple exports.
- Generic analyzer for structured metadata and tags.
- Repository map, file index, agent context, metadata, task context, risk map, validation checklist, prompts, spec packs, and update summaries.
- Pytest coverage for core scanner and generator behavior.
- Ruff configuration for linting and formatting.

## Supported Files

The MVP indexes:

- `.py`
- `.js`
- `.jsx`
- `.ts`
- `.tsx`
- `.php`
- `.go`
- `.java`
- `.cs`
- `.json`
- `.yml`
- `.yaml`
- `.md`
- `.toml`
- `.ini`
- `.dockerfile`
- `Dockerfile`
- `docker-compose.yml`
- `docker-compose.yaml`

## Development

Run tests:

```bash
pytest
```

Run linting:

```bash
ruff check .
```

Smoke test the CLI:

```bash
python -m lce.main --help
```

## Roadmap

- Skills Registry.
- Code Intelligence Map.
- `detailed-context.json`.
- Function and line-range mapping.
- `lce learn` for storing user-approved project notes.
- `lce pr-summary` for pull request context packs.
- Better framework detection.
- More analyzers for PHP, Go, Java, and C#.

## Non-Goals For The MVP

This implementation intentionally does not include OpenAI, Ollama, embeddings, vector databases, a web dashboard, an API server, or watch mode.
