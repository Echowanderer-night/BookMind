$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
foreach ($task in 'offline.prepare','offline.cold','offline.optimize','offline.selection','offline.audit','offline.warm') {
    Write-Host "Running $task"
    python -u -m $task
    if ($LASTEXITCODE) { throw "$task failed" }
}
