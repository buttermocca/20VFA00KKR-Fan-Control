param(
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutputDirectory = Join-Path (Split-Path -Parent $PSScriptRoot) "Lenovo_20VF_DriverDump_$stamp"
}

New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$manifest = New-Object System.Collections.Generic.List[string]
$manifest.Add("ThinkBook 14 G2 ARE / 20VF driver sample collection")
$manifest.Add(("Created: {0}" -f (Get-Date).ToString("o")))
$manifest.Add("Read-only file collection. No service was started/stopped and no device IOCTL was sent.")
$manifest.Add("")

function Resolve-DriverImagePath([string]$PathName) {
    if ([string]::IsNullOrWhiteSpace($PathName)) { return $null }
    $candidate = [Environment]::ExpandEnvironmentVariables($PathName.Trim())

    if ($candidate -match '^"([^"]+)"') {
        $candidate = $Matches[1]
    } else {
        $candidate = ($candidate -split '\s+', 2)[0]
    }

    if ($candidate.StartsWith("\SystemRoot\", [System.StringComparison]::OrdinalIgnoreCase)) {
        $candidate = Join-Path $env:SystemRoot $candidate.Substring(12)
    } elseif ($candidate.StartsWith("\??\", [System.StringComparison]::OrdinalIgnoreCase)) {
        $candidate = $candidate.Substring(4)
    } elseif ($candidate.StartsWith("System32\", [System.StringComparison]::OrdinalIgnoreCase)) {
        $candidate = Join-Path $env:SystemRoot $candidate
    }

    return $candidate
}

function Add-SampleFile([string]$Source, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Source) -or -not (Test-Path -LiteralPath $Source -PathType Leaf)) {
        $manifest.Add(("MISSING: {0} -> {1}" -f $Label, $Source))
        return
    }

    try {
        $destination = Join-Path $OutputDirectory ([IO.Path]::GetFileName($Source))
        Copy-Item -LiteralPath $Source -Destination $destination -Force
        $item = Get-Item -LiteralPath $Source
        $hash = Get-FileHash -LiteralPath $Source -Algorithm SHA256
        $signature = Get-AuthenticodeSignature -FilePath $Source
        $manifest.Add(("FILE: {0}" -f $Label))
        $manifest.Add(("  Source: {0}" -f $Source))
        $manifest.Add(("  Saved: {0}" -f $destination))
        $manifest.Add(("  Size: {0}" -f $item.Length))
        $manifest.Add(("  SHA256: {0}" -f $hash.Hash))
        $manifest.Add(("  Company: {0}" -f $item.VersionInfo.CompanyName))
        $manifest.Add(("  Description: {0}" -f $item.VersionInfo.FileDescription))
        $manifest.Add(("  FileVersion: {0}" -f $item.VersionInfo.FileVersion))
        $manifest.Add(("  ProductVersion: {0}" -f $item.VersionInfo.ProductVersion))
        $manifest.Add(("  Signature: {0}" -f $signature.Status))
        if ($signature.SignerCertificate) {
            $manifest.Add(("  Signer: {0}" -f $signature.SignerCertificate.Subject))
        }
        $manifest.Add("")
    } catch {
        $manifest.Add(("ERROR copying {0}: {1}" -f $Label, $_.Exception.Message))
        $manifest.Add("")
    }
}

Write-Output "Collecting Lenovo VPC, SuperIO, and ITS files (read only)..."

$systemDrivers = @(Get-CimInstance -ClassName Win32_SystemDriver -ErrorAction SilentlyContinue)
foreach ($name in @("ACPIVPC", "SuperIO")) {
    $row = $systemDrivers | Where-Object { $_.Name -ieq $name } | Select-Object -First 1
    if ($null -eq $row) {
        $manifest.Add(("SYSTEM DRIVER NOT FOUND: {0}" -f $name))
        continue
    }
    $manifest.Add(("SYSTEM DRIVER: {0}" -f $name))
    $manifest.Add(("  DisplayName: {0}" -f $row.DisplayName))
    $manifest.Add(("  State: {0}" -f $row.State))
    $manifest.Add(("  StartMode: {0}" -f $row.StartMode))
    $manifest.Add(("  PathName: {0}" -f $row.PathName))
    $imagePath = Resolve-DriverImagePath ([string]$row.PathName)
    Add-SampleFile $imagePath $name
}

$its = Get-CimInstance -ClassName Win32_Service -Filter "Name='LITSSVC'" -ErrorAction SilentlyContinue
if ($its) {
    $manifest.Add("SERVICE: LITSSVC")
    $manifest.Add(("  State: {0}" -f $its.State))
    $manifest.Add(("  StartMode: {0}" -f $its.StartMode))
    $manifest.Add(("  PathName: {0}" -f $its.PathName))
    Add-SampleFile (Resolve-DriverImagePath ([string]$its.PathName)) "LITSSVC"
} else {
    $manifest.Add("SERVICE NOT FOUND: LITSSVC")
}

$signedDrivers = @(Get-CimInstance -ClassName Win32_PnPSignedDriver -ErrorAction SilentlyContinue)
foreach ($devicePattern in @("Virtual Power Controller", "Notebook ITS")) {
    $entry = $signedDrivers | Where-Object { $_.DeviceName -like "*$devicePattern*" } | Select-Object -First 1
    if ($entry) {
        $manifest.Add(("PNP DRIVER: {0}" -f $entry.DeviceName))
        $manifest.Add(("  DeviceID: {0}" -f $entry.DeviceID))
        $manifest.Add(("  Provider: {0}" -f $entry.DriverProviderName))
        $manifest.Add(("  DriverVersion: {0}" -f $entry.DriverVersion))
        $manifest.Add(("  DriverDate: {0}" -f $entry.DriverDate))
        $manifest.Add(("  INF: {0}" -f $entry.InfName))
        $infPath = Join-Path (Join-Path $env:WINDIR "INF") $entry.InfName
        Add-SampleFile $infPath ("INF " + $entry.InfName)
    }
}

$manifest | Set-Content -LiteralPath (Join-Path $OutputDirectory "MANIFEST.txt") -Encoding UTF8

$zipPath = "$OutputDirectory.zip"
try {
    Compress-Archive -Path (Join-Path $OutputDirectory "*") -DestinationPath $zipPath -Force
    Write-Output "Collection complete:"
    Write-Output $zipPath
} catch {
    Write-Output ("Files saved to {0}; ZIP creation failed: {1}" -f $OutputDirectory, $_.Exception.Message)
}

Write-Output "No drivers were started/stopped, no WMI method was invoked, and no fan settings were changed."
