. "$PSScriptRoot\common.ps1"
$null = Get-Command node.exe,npm.cmd
if (Test-Path "$Runtime\web.json") { throw 'Run scripts\stop.ps1 before reinstalling frontend dependencies.' }
Invoke-Checked node.exe '-e' 'const [m,n]=process.versions.node.split(String.fromCharCode(46)).map(Number);if(!((m===22&&n>=13)||m===24))process.exit(1)'
if (!(Test-Path $Python)) {
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        Invoke-Checked py.exe -3.12 -m venv $Venv
    } else {
        Invoke-Checked python.exe -m venv $Venv
    }
}
Invoke-Checked $Python -c 'import sys; assert sys.version_info[:2]==(3,12)'
foreach ($dir in $Backend,$Frontend) {
    if (!(Test-Path "$dir\.env")) { Copy-Item "$dir\.env.example" "$dir\.env" }
}
Push-Location $Backend
try {
    Invoke-Checked $Python -m pip install -q -r requirements-dev.txt -c constraints.txt
    Invoke-Checked $Python -m pip check
    Invoke-Checked $Python -m alembic upgrade head
    Invoke-Checked $Python -m alembic current
} finally { Pop-Location }
& "$PSScriptRoot\setup-ml.ps1"
Push-Location $Frontend
try {
    if (Test-Path 'package-lock.json') { Invoke-Checked npm.cmd ci --no-fund --no-audit }
    else { Invoke-Checked npm.cmd install --no-fund --no-audit }
} finally { Pop-Location }
Write-Host 'Setup complete. Run scripts\start.ps1.'
