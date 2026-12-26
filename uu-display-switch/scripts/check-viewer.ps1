[CmdletBinding()]
param([Parameter(Mandatory)][string]$DeviceName)
$ErrorActionPreference = 'Stop'
$paths = @(Get-Process -Name GameViewer | Where-Object Path | Select-Object -ExpandProperty Path -Unique)
if ($paths.Count -ne 1) { throw 'Identify a single GameViewer installation first.' }
$cli = Join-Path (Split-Path $paths[0]) 'uuyc-cli.exe'
if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) { throw 'No companion CLI. Inspect the device list in UU.' }
$response = & $cli device ls --json | ConvertFrom-Json
if (-not $response.success) { throw 'Device inventory unavailable.' }
$devices = @($response.data.items | Where-Object { $_.deviceName -eq $DeviceName })
if (!$devices.Count) { throw 'No exact name match.' }
foreach ($item in $devices) {
    [pscustomobject]@{
        Viewer = (Get-Item -LiteralPath $paths[0]).VersionInfo.FileVersion
        ListedPlatform = $item.platform
        Online = $item.isOnline
        SameName = $devices.Count
        VerifyInViewer = $true
    }
}
