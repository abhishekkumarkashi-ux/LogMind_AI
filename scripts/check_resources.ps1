# Read-only. Never display process arguments (may include credentials).
$os = Get-CimInstance Win32_OperatingSystem
$machine = Get-CimInstance Win32_ComputerSystem
$installed = (Get-CimInstance Win32_PhysicalMemory | Measure-Object Capacity -Sum).Sum
[pscustomobject]@{
    Model = $machine.Model
    InstalledMiB = [math]::Round($installed / 1MB)
    UsableMiB = [math]::Round($os.TotalVisibleMemorySize / 1024)
    AvailableMiB = [math]::Round($os.FreePhysicalMemory / 1024)
    LoadPercent = [math]::Round(100 * (1 - $os.FreePhysicalMemory/$os.TotalVisibleMemorySize),1)
    AutomaticPageFile = $machine.AutomaticManagedPagefile
} | Format-List
$processes = Get-Process | Select-Object Id,Name,
    @{n='RSSMiB';e={[math]::Round($_.WorkingSet64/1MB,1)}},
    @{n='PrivateMiB';e={[math]::Round($_.PrivateMemorySize64/1MB,1)}}
'Largest working sets (shared pages may overlap)'
$processes | Sort-Object RSSMiB -Descending | Select-Object -First 15 | Format-Table
'Python and Node'
$processes | Where-Object { $_.Name -match '^(python.*|node|esbuild)$' } | Format-Table
'Project launcher records'
foreach ($role in 'api','web') {
    $path = Join-Path $PSScriptRoot "../.runtime/$role.json"
    if (Test-Path -LiteralPath $path) {
        $record = Get-Content -Raw -LiteralPath $path | ConvertFrom-Json
        $processes | Where-Object Id -eq $record.id | Select-Object @{n='Role';e={$role}},* | Format-Table
    }
}
'Fixed disks'
Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,
    @{n='FreeGiB';e={[math]::Round($_.FreeSpace/1GB,1)}} | Format-Table
'Page file settings and usage (MiB)'
Get-CimInstance Win32_PageFileSetting | Select-Object Name,InitialSize,MaximumSize | Format-Table
Get-CimInstance Win32_PageFileUsage | Select-Object Name,AllocatedBaseSize,CurrentUsage,PeakUsage | Format-Table
'Project listeners'
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Where-Object LocalPort -in 8010,5175 |
    Select-Object LocalAddress,LocalPort,OwningProcess | Format-Table
