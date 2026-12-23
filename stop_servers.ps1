# Stops this project's dev servers that are still running, so start.bat can start fresh ones (STEP 36).
# An old backend left on 8000 makes the new one fail to start, and the page then talks to the OLD code
# (no chat, no map). An old Vite left on 5173 made the new one move to 5174.
#
# Only this project's servers are stopped: uvicorn app.main:app started from backend\venv, and Vite from
# frontend\. Each one is stopped with its whole tree, up to the window start.bat opened for it.
# The Selenium tests' servers (8001, 5180) are never touched.
# Exit code 1: a port the app needs is held by another program (nothing of it is stopped).
# -DryRun: only says what it would stop.

param([switch]$DryRun)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path $PSScriptRoot).Path.TrimEnd('\')
$needed = @(8000, 5173)
$drifted = 5174..5179   # where an older Vite may have moved to

function Get-Proc([int]$id) { Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue }

function Test-Ours($p) {
    if (-not $p) { return $false }
    $cmd = [string]$p.CommandLine
    if ($cmd -like "*$root\frontend\*vite*") { return $true }
    if ($cmd -like '*uvicorn app.main:app*') {
        # the venv's python.exe starts the real interpreter as its child: one of the two is in backend\venv
        $parent = Get-Proc $p.ParentProcessId
        return ([string]$p.ExecutablePath -like "$root\*") -or ($parent -and [string]$parent.ExecutablePath -like "$root\*")
    }
    return $false
}

function Test-Part($p) {
    # a process of the same server: the launcher, npm, the window start.bat opened for it
    if (-not $p) { return $false }
    $cmd = [string]$p.CommandLine
    return ($cmd -like '*uvicorn app.main:app*') -or ($cmd -like '*vite*') -or ($cmd -like '*npm*run dev*')
}

$failed = $false
foreach ($port in ($needed + $drifted)) {
    $ids = @(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
             Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($id in $ids) {
        $p = Get-Proc $id
        if (-not (Test-Ours $p)) {
            if ($needed -contains $port) {
                Write-Host "Porti $port eshte i zene nga nje program tjeter (PID $id, $($p.Name)). Mbylle ate dhe provo perseri."
                $failed = $true
            }
            continue
        }
        # up to the top of this server's tree (e.g. the "Backend - 8000" window)
        $top = $p
        $parent = Get-Proc $top.ParentProcessId
        while (Test-Part $parent) { $top = $parent; $parent = Get-Proc $top.ParentProcessId }
        Write-Host "Ndalet serveri i vjeter ne portin $port (PID $($top.ProcessId))."
        if ($DryRun) { continue }
        & taskkill.exe /T /F /PID $top.ProcessId | Out-Null
    }
}
if ($failed) { exit 1 }
if ($DryRun) { exit 0 }

# wait until the ports are really free (Windows frees them a moment after the process ends)
foreach ($i in 1..20) {
    $busy = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $needed -contains $_.LocalPort })
    if (-not $busy) { exit 0 }
    Start-Sleep -Milliseconds 250
}
Write-Host "Portet 8000 / 5173 nuk u liruan."
exit 1
