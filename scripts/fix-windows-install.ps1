#Requires -Version 5.1
<#
.SYNOPSIS
  Corrige instalações conflitantes do Local Context Engine (LCE) no Windows.

.DESCRIPTION
  Remove instalação global/editável e instalação pipx antiga, configura PIPX_HOME
  e PIPX_BIN_DIR sem espaços, reinstala o LCE apenas via pipx a partir do repositório
  local, valida o comando `lce`, roda testes em .venv e executa `lce doctor` em um
  projeto que já contenha `.ai-context`.

  NÃO apaga o repositório. NÃO usa git reset --hard / git clean -fd.
  NÃO instala LCE globalmente com pip. NÃO usa --break-system-packages.

.PARAMETER RepoPath
  Caminho do repositório local-context-engine. Default: E:\IA-infra\local-context-engine

.PARAMETER PipxHome
  Diretório PIPX_HOME sem espaços. Default: C:\pipx

.PARAMETER PipxBinDir
  Diretório PIPX_BIN_DIR sem espaços. Default: C:\pipx\bin

.PARAMETER SkipGitPull
  Não atualiza o repositório via git.

.PARAMETER SkipTests
  Não cria .venv nem executa pytest/ruff.

.PARAMETER DoctorProjectPath
  Projeto existente com `.ai-context` para validar `lce doctor`.
  Se omitido, o script procura sob E:\IA-infra e o diretório do usuário.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\fix-windows-install.ps1
#>
[CmdletBinding()]
param(
    [string]$RepoPath = "E:\IA-infra\local-context-engine",
    [string]$PipxHome = "C:\pipx",
    [string]$PipxBinDir = "C:\pipx\bin",
    [switch]$SkipGitPull,
    [switch]$SkipTests,
    [string]$DoctorProjectPath = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "=== $Message ===" -ForegroundColor Cyan
}

function Write-Info {
    param([string]$Message)
    Write-Host $Message -ForegroundColor Gray
}

function Write-Ok {
    param([string]$Message)
    Write-Host "[OK] $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Write-Host "[WARN] $Message" -ForegroundColor Yellow
}

function Write-Err {
    param([string]$Message)
    Write-Host "[ERROR] $Message" -ForegroundColor Red
}

function Invoke-Capture {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Script,
        [string]$Label = "command"
    )
    Write-Info "> $Label"
    try {
        & $Script 2>&1 | ForEach-Object { "$_" }
    }
    catch {
        Write-Warn "Falha ao executar: $Label — $($_.Exception.Message)"
        return @()
    }
}

function Get-UserPathEntries {
    $raw = [Environment]::GetEnvironmentVariable("Path", "User")
    if ([string]::IsNullOrWhiteSpace($raw)) {
        return @()
    }
    return @($raw -split ";" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}

function Ensure-UserPathEntry {
    param([Parameter(Mandatory = $true)][string]$Entry)
    $entries = @(Get-UserPathEntries)
    $exists = $entries | Where-Object { $_.TrimEnd("\") -ieq $Entry.TrimEnd("\") }
    if ($exists) {
        Write-Ok "PATH do usuário já contém: $Entry"
        return
    }
    $newPath = (@($entries) + @($Entry)) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Write-Ok "Adicionado ao PATH do usuário: $Entry"
}

function Ensure-SessionPathEntry {
    param([Parameter(Mandatory = $true)][string]$Entry)
    $parts = @($env:Path -split ";" | Where-Object { $_ })
    $exists = $parts | Where-Object { $_.TrimEnd("\") -ieq $Entry.TrimEnd("\") }
    if (-not $exists) {
        $env:Path = "$Entry;$env:Path"
        Write-Ok "Adicionado ao PATH da sessão: $Entry"
    }
}

function Get-DeclaredProjectVersion {
    param([Parameter(Mandatory = $true)][string]$Root)
    $pyproject = Join-Path $Root "pyproject.toml"
    $initFile = Join-Path $Root "lce\__init__.py"
    $result = [ordered]@{
        pyproject = $null
        package_init = $null
    }
    if (Test-Path $pyproject) {
        $match = Select-String -Path $pyproject -Pattern '^\s*version\s*=\s*"([^"]+)"' | Select-Object -First 1
        if ($match) {
            $result.pyproject = $match.Matches[0].Groups[1].Value
        }
    }
    if (Test-Path $initFile) {
        $match = Select-String -Path $initFile -Pattern '__version__\s*=\s*"([^"]+)"' | Select-Object -First 1
        if ($match) {
            $result.package_init = $match.Matches[0].Groups[1].Value
        }
    }
    return $result
}

function Test-IsLceResidual {
    param([Parameter(Mandatory = $true)][string]$ExePath)
    if (-not (Test-Path $ExePath)) {
        return $false
    }
    # Confirma que o executável ainda responde como LCE residual órfão
    # (não há instalação válida listada pelo pipx / pip).
    try {
        $help = & $ExePath --help 2>&1 | Out-String
        if ($help -match "Local Context Engine|lce init|Usage:\s*lce") {
            return $true
        }
    }
    catch {
        # Se o exe quebrar ao rodar, ainda pode ser residual do pacote removido.
        return $true
    }
    return $false
}

function Find-AiContextProject {
    param(
        [string]$Preferred,
        [string]$RepoRoot
    )
    if ($Preferred -and (Test-Path (Join-Path $Preferred ".ai-context"))) {
        return (Resolve-Path $Preferred).Path
    }

    $searchRoots = @(
        "E:\IA-infra",
        (Split-Path $RepoRoot -Parent),
        $env:USERPROFILE
    ) | Select-Object -Unique

    foreach ($root in $searchRoots) {
        if (-not $root -or -not (Test-Path $root)) {
            continue
        }
        Write-Info "Procurando .ai-context em: $root"
        try {
            $hit = Get-ChildItem -Path $root -Filter ".ai-context" -Directory -Recurse -Depth 4 -ErrorAction SilentlyContinue |
                Where-Object {
                    $_.FullName -notmatch '\\(\.venv|node_modules|\.git|__pycache__)\\' -and
                    $_.FullName -ne (Join-Path $RepoRoot ".ai-context")
                } |
                Select-Object -First 1
            if ($hit) {
                return $hit.Parent.FullName
            }
        }
        catch {
            Write-Warn "Busca em $root falhou: $($_.Exception.Message)"
        }
    }
    return $null
}

# ---------------------------------------------------------------------------
# Relatório acumulado
# ---------------------------------------------------------------------------
$report = [ordered]@{
    old_installs_found = @()
    installs_removed = @()
    residual_paths_removed = @()
    branch = $null
    last_commit = $null
    declared_version = $null
    installed_version = $null
    final_lce_path = $null
    lce_help = $null
    tests = $null
    ruff = $null
    doctor = $null
    unresolved = @()
}

Write-Host "Local Context Engine — correção de instalação Windows" -ForegroundColor White
Write-Host "Repositório: $RepoPath"
Write-Host "PIPX_HOME:   $PipxHome"
Write-Host "PIPX_BIN_DIR:$PipxBinDir"

if (-not (Test-Path $RepoPath)) {
    throw "Repositório não encontrado: $RepoPath (não será criado/apagado por este script)."
}

# ===========================================================================
# Etapa 1 — Diagnóstico
# ===========================================================================
Write-Step "Etapa 1 — Diagnóstico"

$diagCommands = Invoke-Capture -Label "Get-Command lce -All" -Script { Get-Command lce -All | Format-List * | Out-String }
$diagWhere = Invoke-Capture -Label "where.exe lce" -Script { where.exe lce }
$diagPipShow = Invoke-Capture -Label "py -3.12 -m pip show local-context-engine" -Script { py -3.12 -m pip show local-context-engine }
$diagPipxList = Invoke-Capture -Label "pipx list" -Script { pipx list }
$diagPipxEnv = Invoke-Capture -Label "pipx environment" -Script { pipx environment }

Push-Location $RepoPath
try {
    $diagGitStatus = Invoke-Capture -Label "git status" -Script { git status }
    $diagBranch = Invoke-Capture -Label "git branch --show-current" -Script { git branch --show-current }
    $diagRemote = Invoke-Capture -Label "git remote -v" -Script { git remote -v }
}
finally {
    Pop-Location
}

$diagCommands | ForEach-Object { Write-Info $_ }
$diagWhere | ForEach-Object { Write-Info $_ }
$diagPipShow | ForEach-Object { Write-Info $_ }
$diagPipxList | ForEach-Object { Write-Info $_ }
$diagPipxEnv | ForEach-Object { Write-Info $_ }
$diagGitStatus | ForEach-Object { Write-Info $_ }
$diagBranch | ForEach-Object { Write-Info $_ }
$diagRemote | ForEach-Object { Write-Info $_ }

foreach ($line in $diagWhere) {
    if ($line -match "lce\.exe") {
        $report.old_installs_found += $line.Trim()
    }
}
if ($diagPipShow -match "Name:\s*local-context-engine") {
    $report.old_installs_found += "pip global/editable: local-context-engine"
}
if ($diagPipxList -match "local-context-engine") {
    $report.old_installs_found += "pipx: local-context-engine"
}

$versions = Get-DeclaredProjectVersion -Root $RepoPath
$report.declared_version = $versions
Write-Info ("Versão pyproject.toml: {0}" -f $versions.pyproject)
Write-Info ("Versão lce/__init__.py: {0}" -f $versions.package_init)
if ($versions.pyproject -and $versions.package_init -and ($versions.pyproject -ne $versions.package_init)) {
    Write-Warn "Inconsistência de versão: pyproject=$($versions.pyproject) vs __init__=$($versions.package_init)"
    $report.unresolved += "Versões divergentes no código-fonte (pyproject=$($versions.pyproject), __init__=$($versions.package_init)). pipx usará a versão do pyproject.toml."
}

# ===========================================================================
# Etapa 2 — Atualizar o repositório
# ===========================================================================
Write-Step "Etapa 2 — Atualizar o repositório"

Push-Location $RepoPath
try {
    $gitStatusPorcelain = @(git status --porcelain)
    $currentBranch = (git branch --show-current).Trim()
    $report.branch = $currentBranch
    Write-Info "Branch atual: $currentBranch"
    Write-Info "Remotes:"
    git remote -v | ForEach-Object { Write-Info $_ }

    if (-not $SkipGitPull) {
        git fetch --all --prune
        git status -sb | ForEach-Object { Write-Info $_ }

        $remoteHead = $null
        try {
            $remoteHead = (git symbolic-ref --short refs/remotes/origin/HEAD 2>$null)
            if ($remoteHead) {
                $remoteHead = $remoteHead -replace "^origin/", ""
            }
        }
        catch {
            $remoteHead = $null
        }
        if (-not $remoteHead) {
            $remoteHead = "main"
            Write-Warn "Não foi possível resolver origin/HEAD; assumindo branch remota 'main' apenas para comparação."
        }
        Write-Info "Branch principal remota identificada: $remoteHead"

        if ($gitStatusPorcelain.Count -gt 0) {
            Write-Warn "Alterações locais detectadas. Criando backup com git stash push -u (sem reset/clean)."
            $stashMsg = "lce-fix-windows-install $(Get-Date -Format 'yyyy-MM-ddTHH:mm:ss')"
            git stash push -u -m $stashMsg
            Write-Ok "Stash criado: $stashMsg"
            $report.unresolved += "Havia alterações locais; foram preservadas em git stash ('$stashMsg'). Revise com: git stash list / git stash pop"
        }

        # Fast-forward only da branch atual se tracking existir
        $upstream = $null
        try {
            $upstream = (git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>$null)
        }
        catch {
            $upstream = $null
        }

        if ($upstream) {
            Write-Info "Upstream: $upstream — tentando git pull --ff-only"
            git pull --ff-only
            Write-Ok "Repositório atualizado com fast-forward."
        }
        else {
            Write-Warn "Sem upstream configurado para '$currentBranch'. Pulando git pull."
            $report.unresolved += "Branch local '$currentBranch' sem upstream; pull não executado."
        }
    }
    else {
        Write-Warn "SkipGitPull informado — repositório não foi atualizado."
    }

    $report.last_commit = (git log -1 --oneline).Trim()
    Write-Info "Último commit: $($report.last_commit)"
    git status -sb | ForEach-Object { Write-Info $_ }
}
finally {
    Pop-Location
}

# ===========================================================================
# Etapa 3 — Remover instalações antigas
# ===========================================================================
Write-Step "Etapa 3 — Remover instalações antigas"

try {
    $uninstallPip = Invoke-Capture -Label "py -3.12 -m pip uninstall -y local-context-engine" -Script {
        py -3.12 -m pip uninstall -y local-context-engine
    }
    $uninstallPip | ForEach-Object { Write-Info $_ }
    $report.installs_removed += "pip: local-context-engine (py -3.12)"
    Write-Ok "Desinstalação pip concluída (ou pacote já ausente)."
}
catch {
    Write-Warn "pip uninstall: $($_.Exception.Message)"
    $report.unresolved += "Falha parcial ao desinstalar via pip: $($_.Exception.Message)"
}

try {
    $uninstallPipx = Invoke-Capture -Label "pipx uninstall local-context-engine" -Script {
        pipx uninstall local-context-engine
    }
    $uninstallPipx | ForEach-Object { Write-Info $_ }
    $report.installs_removed += "pipx: local-context-engine"
    Write-Ok "Desinstalação pipx concluída (ou pacote já ausente)."
}
catch {
    Write-Warn "pipx uninstall: $($_.Exception.Message)"
}

Write-Info "Verificando resíduos de lce.exe..."
$whereAfter = @(Invoke-Capture -Label "where.exe lce" -Script { where.exe lce })
$whereAfter | ForEach-Object { Write-Info $_ }
$cmdAfter = Invoke-Capture -Label "Get-Command lce -All" -Script { Get-Command lce -All | Format-Table -AutoSize | Out-String }
$cmdAfter | ForEach-Object { Write-Info $_ }

$candidateResiduals = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\Scripts\lce.exe"),
    (Join-Path $env:USERPROFILE ".local\bin\lce.exe")
) | Select-Object -Unique

# Também considera qualquer caminho ainda retornado por where.exe
foreach ($w in $whereAfter) {
    if ($w -and (Test-Path $w)) {
        $candidateResiduals += $w.Trim()
    }
}
$candidateResiduals = @($candidateResiduals | Select-Object -Unique)

foreach ($exe in $candidateResiduals) {
    if (-not (Test-Path $exe)) {
        continue
    }
    # Não apagar se o caminho já for o destino pipx saudável que vamos usar
    if ($exe.TrimEnd("\") -ieq (Join-Path $PipxBinDir "lce.exe").TrimEnd("\")) {
        Write-Info "Mantendo exe no destino pipx alvo: $exe"
        continue
    }

    Write-Info "Candidato residual: $exe"
    if (Test-IsLceResidual -ExePath $exe) {
        # Confirma que pip/pipx não listam mais instalação válida apontando para este exe
        $stillManaged = $false
        $pipxListNow = @(Invoke-Capture -Label "pipx list (recheck)" -Script { pipx list }) -join "`n"
        if ($pipxListNow -match "local-context-engine" -and $exe -match [regex]::Escape($PipxBinDir)) {
            $stillManaged = $true
        }
        if (-not $stillManaged) {
            Remove-Item -LiteralPath $exe -Force
            $report.residual_paths_removed += $exe
            Write-Ok "Resíduo removido: $exe"
        }
        else {
            Write-Warn "Exe ainda parece gerenciado; não removido: $exe"
        }
    }
    else {
        Write-Warn "Arquivo existe mas não foi confirmado como residual LCE; não removido: $exe"
        $report.unresolved += "Exe residual não confirmado/não removido: $exe"
    }
}

# ===========================================================================
# Etapa 4 — Corrigir ambiente pipx
# ===========================================================================
Write-Step "Etapa 4 — Corrigir ambiente pipx"

[Environment]::SetEnvironmentVariable("PIPX_HOME", $PipxHome, "User")
[Environment]::SetEnvironmentVariable("PIPX_BIN_DIR", $PipxBinDir, "User")
$env:PIPX_HOME = $PipxHome
$env:PIPX_BIN_DIR = $PipxBinDir
Write-Ok "PIPX_HOME e PIPX_BIN_DIR configurados (User + sessão)."

New-Item -ItemType Directory -Path $PipxHome -Force | Out-Null
New-Item -ItemType Directory -Path $PipxBinDir -Force | Out-Null

Ensure-UserPathEntry -Entry $PipxBinDir
Ensure-SessionPathEntry -Entry $PipxBinDir

try {
    Invoke-Capture -Label "pipx ensurepath" -Script { pipx ensurepath } | ForEach-Object { Write-Info $_ }
    Write-Ok "pipx ensurepath executado."
}
catch {
    Write-Warn "pipx ensurepath: $($_.Exception.Message)"
    $report.unresolved += "pipx ensurepath falhou: $($_.Exception.Message)"
}

Invoke-Capture -Label "pipx environment" -Script { pipx environment } | ForEach-Object { Write-Info $_ }

# ===========================================================================
# Etapa 5 — Instalar a partir do repositório
# ===========================================================================
Write-Step "Etapa 5 — Instalar via pipx a partir do repositório"

Push-Location $RepoPath
try {
    $installOut = Invoke-Capture -Label "pipx install --force ." -Script { pipx install --force . }
    $installOut | ForEach-Object { Write-Info $_ }
    Write-Ok "pipx install --force . concluído."
}
catch {
    Write-Err "Falha na instalação pipx: $($_.Exception.Message)"
    $report.unresolved += "pipx install falhou: $($_.Exception.Message)"
    throw
}
finally {
    Pop-Location
}

# ===========================================================================
# Etapa 6 — Validar instalação
# ===========================================================================
Write-Step "Etapa 6 — Validar instalação"

# Recarrega PATH da sessão priorizando pipx
Ensure-SessionPathEntry -Entry $PipxBinDir

$finalWhere = @(Invoke-Capture -Label "where.exe lce" -Script { where.exe lce })
$finalWhere | ForEach-Object { Write-Info $_ }
Invoke-Capture -Label "Get-Command lce -All" -Script { Get-Command lce -All | Format-List Source, Path, Definition | Out-String } | ForEach-Object { Write-Info $_ }
Invoke-Capture -Label "pipx list" -Script { pipx list } | ForEach-Object { Write-Info $_ }

$showPkg = @(Invoke-Capture -Label "pipx runpip local-context-engine show local-context-engine" -Script {
    pipx runpip local-context-engine show local-context-engine
})
$showPkg | ForEach-Object { Write-Info $_ }
$versionLine = $showPkg | Where-Object { $_ -match "^Version:\s+" } | Select-Object -First 1
if ($versionLine) {
    $report.installed_version = ($versionLine -replace "^Version:\s+", "").Trim()
}

$expectedExe = Join-Path $PipxBinDir "lce.exe"
if (Test-Path $expectedExe) {
    $report.final_lce_path = $expectedExe
    Write-Ok "lce.exe encontrado em: $expectedExe"
}
else {
    $resolved = Get-Command lce -ErrorAction SilentlyContinue
    if ($resolved) {
        $report.final_lce_path = $resolved.Source
        Write-Warn "lce resolvido em caminho inesperado: $($resolved.Source)"
        $report.unresolved += "lce não está em $expectedExe (resolvido: $($resolved.Source))"
    }
    else {
        $report.unresolved += "Comando lce não encontrado após instalação."
        Write-Err "Comando lce não encontrado."
    }
}

# Garante uso do exe pipx se houver múltiplos
$lceCmd = if (Test-Path $expectedExe) { $expectedExe } else { "lce" }
$helpOut = & $lceCmd --help 2>&1 | Out-String
$report.lce_help = $helpOut.Trim()
Write-Host $helpOut

$requiredCmds = @("init", "scan", "task", "spec", "prompt", "doctor", "update")
$missing = @()
foreach ($c in $requiredCmds) {
    if ($helpOut -notmatch "(?m)^\s+$c\b" -and $helpOut -notmatch "\b$c\b") {
        $missing += $c
    }
}
if ($missing.Count -eq 0) {
    Write-Ok "lce --help contém os comandos esperados."
}
else {
    Write-Warn ("Comandos ausentes no help: {0}" -f ($missing -join ", "))
    $report.unresolved += "Comandos ausentes no lce --help: $($missing -join ', ')"
}

$extraWhere = @($finalWhere | Where-Object { $_ -and ($_ -notmatch [regex]::Escape($PipxBinDir)) })
if ($extraWhere.Count -gt 0) {
    Write-Warn "Ainda existem outros lce.exe no PATH:"
    $extraWhere | ForEach-Object { Write-Warn "  $_" }
    $report.unresolved += "Múltiplos lce.exe ainda visíveis: $($extraWhere -join '; ')"
}

# ===========================================================================
# Etapa 7 — Testes do repositório
# ===========================================================================
Write-Step "Etapa 7 — Testes do repositório"

if ($SkipTests) {
    Write-Warn "SkipTests informado — testes não executados."
    $report.tests = "skipped"
    $report.ruff = "skipped"
}
else {
    Push-Location $RepoPath
    try {
        $venvPath = Join-Path $RepoPath ".venv"
        if (-not (Test-Path (Join-Path $venvPath "Scripts\python.exe"))) {
            Write-Info "Criando .venv isolado..."
            py -3.12 -m venv .venv
        }
        $venvPy = Join-Path $venvPath "Scripts\python.exe"
        & $venvPy -m pip install -U pip
        & $venvPy -m pip install ".[dev]"

        Write-Info "Executando pytest..."
        $pytestOut = & $venvPy -m pytest -q 2>&1 | Out-String
        $pytestCode = $LASTEXITCODE
        Write-Host $pytestOut
        $report.tests = if ($pytestCode -eq 0) { "passed`n$pytestOut".Trim() } else { "failed (exit $pytestCode)`n$pytestOut".Trim() }
        if ($pytestCode -ne 0) {
            $report.unresolved += "pytest falhou com exit code $pytestCode"
        }

        Write-Info "Executando ruff..."
        $ruffOut = & $venvPy -m ruff check . 2>&1 | Out-String
        $ruffCode = $LASTEXITCODE
        Write-Host $ruffOut
        $report.ruff = if ($ruffCode -eq 0) { "passed`n$ruffOut".Trim() } else { "failed (exit $ruffCode)`n$ruffOut".Trim() }
        if ($ruffCode -ne 0) {
            $report.unresolved += "ruff falhou com exit code $ruffCode"
        }
    }
    catch {
        $report.tests = "error: $($_.Exception.Message)"
        $report.unresolved += "Falha na etapa de testes: $($_.Exception.Message)"
        Write-Err $_.Exception.Message
    }
    finally {
        Pop-Location
    }
}

# ===========================================================================
# Etapa 8 — Validar LCE em um projeto com .ai-context
# ===========================================================================
Write-Step "Etapa 8 — Validar lce doctor em projeto existente"

$doctorProject = Find-AiContextProject -Preferred $DoctorProjectPath -RepoRoot $RepoPath
if (-not $doctorProject) {
    Write-Warn "Nenhum projeto com .ai-context encontrado. Pulando doctor/update."
    $report.doctor = "skipped — nenhum projeto .ai-context encontrado"
    $report.unresolved += "Não foi possível localizar projeto com .ai-context para validar lce doctor."
}
else {
    Write-Ok "Projeto para doctor: $doctorProject"
    Push-Location $doctorProject
    try {
        # NÃO executar lce init em projetos que já possuem .ai-context
        $doctorText = & $lceCmd doctor 2>&1 | Out-String
        Write-Host $doctorText
        $doctorJson = & $lceCmd doctor --json 2>&1 | Out-String
        Write-Host $doctorJson
        $report.doctor = @{
            project = $doctorProject
            text = $doctorText.Trim()
            json = $doctorJson.Trim()
        }
        if ($doctorJson -match '"ready_for_hermes"\s*:\s*true') {
            Write-Ok "ready_for_hermes: true"
        }
        else {
            Write-Warn "ready_for_hermes não é true (ou campo ausente)."
            $report.unresolved += "lce doctor --json não indicou ready_for_hermes=true no projeto $doctorProject"
        }

        Write-Info "Executando lce update..."
        $updateOut = & $lceCmd update 2>&1 | Out-String
        Write-Host $updateOut
    }
    catch {
        $report.unresolved += "Falha em doctor/update: $($_.Exception.Message)"
        Write-Err $_.Exception.Message
    }
    finally {
        Pop-Location
    }
}

# ===========================================================================
# Relatório final
# ===========================================================================
Write-Step "Relatório final"

$summary = @"
1. Instalações antigas encontradas:
$(($report.old_installs_found | ForEach-Object { "   - $_" }) -join "`n")

2. Instalações removidas:
$(($report.installs_removed | ForEach-Object { "   - $_" }) -join "`n")

3. Caminhos residuais removidos:
$(if ($report.residual_paths_removed.Count -eq 0) { "   - (nenhum)" } else { ($report.residual_paths_removed | ForEach-Object { "   - $_" }) -join "`n" })

4. Branch e último commit:
   Branch: $($report.branch)
   Commit: $($report.last_commit)

5. Versão declarada pelo projeto:
   pyproject.toml: $($report.declared_version.pyproject)
   lce/__init__.py: $($report.declared_version.package_init)

6. Versão instalada pelo pipx:
   $($report.installed_version)

7. Caminho final do lce.exe:
   $($report.final_lce_path)

8. Resultado do lce --help:
$($report.lce_help)

9. Resultado dos testes:
$($report.tests)

10. Resultado do Ruff:
$($report.ruff)

11. Resultado do lce doctor:
$($report.doctor | Out-String)

12. Problemas não corrigidos:
$(if ($report.unresolved.Count -eq 0) { "   - (nenhum)" } else { ($report.unresolved | ForEach-Object { "   - $_" }) -join "`n" })
"@

Write-Host $summary

$reportPath = Join-Path $RepoPath "scripts\fix-windows-install-report.txt"
$summary | Set-Content -Path $reportPath -Encoding UTF8
Write-Ok "Relatório salvo em: $reportPath"

if ($report.unresolved.Count -gt 0) {
    Write-Warn "Concluído com pendências. Revise o relatório."
    exit 1
}

Write-Ok "Instalação LCE corrigida com sucesso."
exit 0
