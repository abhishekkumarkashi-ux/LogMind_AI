. "$PSScriptRoot\common.ps1"
Assert-Environment
$previous = $env:LOGMIND_DATA_DIR
$previousTarget = $env:VITE_API_TARGET
$previousTest = $env:LOGMIND_BROWSER_TEST
$started = $false
try {
    $env:LOGMIND_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("LogMind-e2e-" + [Guid]::NewGuid())
    $env:VITE_API_TARGET = 'http://127.0.0.1:8011'
    $env:LOGMIND_BROWSER_TEST = 'isolated'
    . "$PSScriptRoot\common.ps1"
    & "$PSScriptRoot\start.ps1"
    $started = $true
    Push-Location $Frontend
    try { Invoke-Checked npm.cmd run e2e } finally { Pop-Location }
} finally {
    try {
        if ($started) { Stop-LogMind }
    } finally {
        $env:LOGMIND_DATA_DIR = $previous
        $env:VITE_API_TARGET = $previousTarget
        $env:LOGMIND_BROWSER_TEST = $previousTest
    }
}
