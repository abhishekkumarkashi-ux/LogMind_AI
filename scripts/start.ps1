. "$PSScriptRoot\common.ps1"
Assert-Environment
$null = New-Item -ItemType Directory -Force $Runtime
foreach ($listener in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()) {
    if ($listener.Port -in $ApiPort,$WebPort) { throw "Port $($listener.Port) busy. Check the listener before starting." }
}
function Start-LogMindProcess($name,$exe,$params,$dir) {
    $p = Start-Process -FilePath $exe -ArgumentList $params -WorkingDirectory $dir -WindowStyle Hidden -PassThru -RedirectStandardError "$Runtime\$name.err.log" -RedirectStandardOutput "$Runtime\$name.out.log"
    # Windows venv launchers delegate to a child interpreter.
    if ($name -eq 'api') {
        for ($i=0; $i -lt 20 -and !$p.HasExited; $i++) {
            Start-Sleep -Milliseconds 150
            $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id) AND Name='python.exe'" | Select-Object -First 1
            if ($child) { $p = Get-Process -Id $child.ProcessId; break }
        }
    }
    if ($p.HasExited) { throw "$name exited. See $Runtime\$name.err.log" }
    # Use the same Windows process provider at both ends of the lifecycle.
    $identity = Get-LogMindIdentity $p.Id
    if (!$identity.ExecutablePath) { throw "Cannot confirm executable for $name" }
    @{
        id=$p.Id
        started=$identity.CreationDate.ToUniversalTime().Ticks.ToString()
        path=$identity.ExecutablePath
        command=$identity.CommandLine
        root=$Root
    } | ConvertTo-Json | Set-Content "$Runtime\$name.json"
}
function Wait-Ready($url) {
    for ($i=0; $i -lt 30; $i++) {
        try {
            if ((Invoke-RestMethod $url -TimeoutSec 3).status -eq 'ready') { return }
        } catch { $reason = $_.Exception.Message }
        Start-Sleep -Milliseconds 500
    }
    throw "Readiness failed at $url. $reason Check $Runtime logs and run setup."
}
Push-Location $Backend
try { Invoke-Checked $Python -m alembic upgrade head } finally { Pop-Location }
try {
    Start-LogMindProcess api $Python '-m app.serve' $Backend
    Wait-Ready "http://127.0.0.1:$ApiPort/health/ready"
    Start-LogMindProcess web (Get-Command node.exe).Source ('"' + $Frontend + '\node_modules\vite\bin\vite.js" --port ' + $WebPort) $Frontend
    Wait-Ready "http://localhost:$WebPort/health/ready"
    Write-Host "Ready at http://localhost:$WebPort and http://127.0.0.1:$ApiPort/docs"
} catch { Stop-LogMind; throw }
