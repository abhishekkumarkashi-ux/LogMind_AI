. "$PSScriptRoot\common.ps1"
foreach ($url in 'http://127.0.0.1:8010/health','http://localhost:5175/health','http://localhost:5175/health/ready') {
    $result = Invoke-RestMethod $url -TimeoutSec 5
    Write-Host "$url $($result.status) $($result.installed_at)"
}
$api = (Get-Content "$Runtime\api.json" -Raw | ConvertFrom-Json).id
$web = (Get-Content "$Runtime\web.json" -Raw | ConvertFrom-Json).id
$launcher = (Get-CimInstance Win32_Process -Filter "ProcessId=$api").ParentProcessId
$children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$web AND Name='esbuild.exe'"
$ids = @($api,$web)
if ((Get-Process -Id $launcher -ErrorAction SilentlyContinue).Path -eq $Python) { $ids += $launcher }
foreach ($child in $children) { $ids += $child.ProcessId }
Get-Process -Id $ids | Select-Object Name,Id,@{Name='WorkingSetMiB';Expression={[Math]::Round($_.WorkingSet64/1MB,1)}}
Write-Host "SQLite file bytes: $((Get-Item "$Local\data\logmind.sqlite3").Length)"
