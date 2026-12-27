$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Local = Join-Path $env:LOCALAPPDATA 'LogMindAI'
$Venv = Join-Path $Local 'venv'
$Python = Join-Path $Venv 'Scripts\python.exe'
$Runtime = Join-Path $Root '.runtime'
$ApiPort = 8010
$WebPort = 5175
if ($env:LOGMIND_BROWSER_TEST -eq 'isolated') {
    $Runtime = Join-Path $Runtime 'e2e'
    $ApiPort = 8011
    $WebPort = 5176
}

function Invoke-Checked {
    param([string]$Program, [Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program $Arguments failed (exit $LASTEXITCODE)" }
}

function Assert-Environment {
    if (!(Test-Path $Python) -or !(Test-Path "$Frontend\node_modules\vite\bin\vite.js")) {
        throw 'Run scripts\setup.ps1 first.'
    }
    $null = Get-Command node.exe,npm.cmd
}

function Get-LogMindIdentity([int]$ProcessId) {
    Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId"
}

function Stop-LogMind {
    $unverified = @()
    foreach ($name in 'web','api') {
        $file = "$Runtime\$name.json"
        if (!(Test-Path $file)) { continue }
        $record = Get-Content $file -Raw | ConvertFrom-Json
        $process = Get-Process -Id $record.id -ErrorAction SilentlyContinue
        if ($process) {
            $identity = Get-LogMindIdentity $process.Id
            if (!$identity.ExecutablePath -or
                $identity.CreationDate.ToUniversalTime().Ticks.ToString() -ne $record.started -or
                $identity.ExecutablePath -ne $record.path -or
                $identity.CommandLine -ne $record.command -or $record.root -ne $Root) {
                $unverified += $name
                continue
            } else {
                if ($name -eq 'api' -and $identity.CommandLine -match '-m app\.serve(\s|$)') {
                    $null = New-Item -ItemType File -Force -Path "$Runtime\stop-$($process.Id)"
                    if (!$process.WaitForExit(30000)) { throw "API still draining. Check .runtime\api.err.log and retry stop." }
                } else {
                    Stop-Process -InputObject $process -ErrorAction Stop
                    if (!$process.WaitForExit(5000)) { throw "$name did not exit" }
                }
                Write-Host "Stopped $name"
            }
        }
        Remove-Item -LiteralPath $file
    }
    if ($unverified.Count) { throw "Could not verify $unverified. Left processes and records intact." }
}
