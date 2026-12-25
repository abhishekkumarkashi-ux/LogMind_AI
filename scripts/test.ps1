. "$PSScriptRoot\common.ps1"
Assert-Environment
Push-Location $Backend
try {
    Invoke-Checked $Python -m ruff check .
    Invoke-Checked $Python -m ruff format --check .
    Invoke-Checked $Python -m pytest -q
} finally { Pop-Location }
Push-Location (Join-Path $Root 'sdk\python')
try {
    Invoke-Checked $Python -m ruff check logmind_sdk tests examples
    Invoke-Checked $Python -m ruff format --check logmind_sdk tests examples
    Invoke-Checked $Python -m pytest -q
} finally { Pop-Location }
Push-Location $Frontend
try {
    Invoke-Checked npm.cmd run lint
    Invoke-Checked npm.cmd test
    Invoke-Checked npm.cmd run build
} finally { Pop-Location }
