# Fix Windows LCE installation

Use this script on Windows when multiple `lce.exe` installs conflict (global/editable pip + old pipx), or when pipx warns about spaces in `PIPX_HOME`.

## What it does

1. Diagnoses current `lce` / pip / pipx / git state
2. Fast-forward updates the local repository (stash if dirty; never `reset --hard`)
3. Uninstalls global pip and pipx copies of `local-context-engine`
4. Removes confirmed residual `lce.exe` files only
5. Sets user `PIPX_HOME=C:\pipx` and `PIPX_BIN_DIR=C:\pipx\bin`
6. Installs from the local repo with `pipx install --force .` (non-editable)
7. Validates `lce --help`
8. Runs pytest + ruff inside `.venv`
9. Runs `lce doctor` / `lce update` on a project that already has `.ai-context`

## Run

From the repository root in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\fix-windows-install.ps1
```

Optional parameters:

```powershell
.\scripts\fix-windows-install.ps1 `
  -RepoPath "E:\IA-infra\local-context-engine" `
  -DoctorProjectPath "E:\path\to\project-with-ai-context"
```

A text report is written to `scripts/fix-windows-install-report.txt`.
