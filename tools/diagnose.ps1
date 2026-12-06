$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

function Write-Section([string]$Title) {
    Write-Output ""
    Write-Output ("=== {0} ===" -f $Title)
}

Write-Output "ThinkBook 14 G2 ARE / 20VF read-only diagnostics"
$computer = Get-CimInstance -ClassName Win32_ComputerSystem
$bios = Get-CimInstance -ClassName Win32_BIOS
Write-Output ("Manufacturer : {0}" -f $computer.Manufacturer)
Write-Output ("Model        : {0}" -f $computer.Model)
Write-Output ("System SKU   : {0}" -f $computer.SystemSKUNumber)
Write-Output ("Family       : {0}" -f $computer.SystemFamily)
Write-Output ("BIOS         : {0}" -f $bios.SMBIOSBIOSVersion)

Write-Section "root\WMI Lenovo-related classes and method signatures"
try {
    $classes = @(Get-CimClass -Namespace "root/WMI" | Where-Object { $_.CimClassName -match "LENOVO|Lenovo" })
    if ($classes.Count -eq 0) {
        Write-Output "No Lenovo-named CIM classes found in root/WMI."
    }

    foreach ($class in $classes) {
        $guid = "(GUID qualifier not exposed)"
        try {
            $guidQualifier = $class.CimClassQualifiers | Where-Object { $_.Name -ieq "Guid" } | Select-Object -First 1
            if ($guidQualifier) { $guid = [string]$guidQualifier.Value }
        } catch {}
        Write-Output ("CLASS: {0}  GUID: {1}" -f $class.CimClassName, $guid)

        foreach ($method in @($class.CimClassMethods)) {
            $parameters = @()
            $methodId = "?"
            try {
                foreach ($parameter in @($method.Parameters)) {
                    $parameters += ("{0}:{1}" -f $parameter.Name, $parameter.CimType)
                }
                $idQualifier = $method.Qualifiers | Where-Object { $_.Name -ieq "WmiMethodId" } | Select-Object -First 1
                if ($idQualifier) { $methodId = [string]$idQualifier.Value }
            } catch {}
            Write-Output ("  METHOD: {0} [WmiMethodId={1}] ({2})" -f $method.Name, $methodId, ($parameters -join ", "))
        }

        if ($class.CimClassName -eq "LENOVO_UTILITY_DATA") {
            try {
                $instances = @(Get-CimInstance -Namespace "root/WMI" -ClassName "LENOVO_UTILITY_DATA")
                Write-Output ("  INSTANCE COUNT: {0}" -f $instances.Count)
                foreach ($instance in $instances) {
                    Write-Output ("  Active: {0}" -f $instance.Active)
                }
            } catch {
                Write-Output ("  Instance query failed: {0}" -f $_.Exception.Message)
            }
        }
    }
}
catch {
    Write-Output ("CIM class enumeration failed: {0}" -f $_.Exception.Message)
}

Write-Section "known Lenovo fan WMI interfaces (presence only; no methods invoked)"
$fanClassNames = @(
    "LENOVO_OTHER_METHOD",
    "LENOVO_CAPABILITY_DATA_00",
    "LENOVO_FAN_TEST_DATA",
    "LENOVO_FAN_METHOD",
    "LENOVO_FAN_TABLE_DATA",
    "LENOVO_GAMEZONE_DATA",
    "LENOVO_UTILITY_DATA"
)
foreach ($name in $fanClassNames) {
    $found = $false
    try {
        $null = Get-CimClass -Namespace "root/WMI" -ClassName $name -ErrorAction Stop
        $found = $true
    } catch {}
    Write-Output ("{0}: {1}" -f $name, $(if ($found) { "PRESENT" } else { "not present" }))
}

Write-Section "Lenovo / ACPI / thermal / fan Plug and Play devices"
try {
    Get-CimInstance -ClassName Win32_PnPEntity |
        Where-Object { $_.Name -match "Lenovo|ACPI|thermal|fan|power management|hotkey|ENE|KB9022" } |
        Sort-Object Name |
        Select-Object -First 100 Name, PNPClass, Manufacturer, Status |
        Format-Table -AutoSize | Out-String -Width 220 | Write-Output
} catch {
    Write-Output ("PnP query failed: {0}" -f $_.Exception.Message)
}

Write-Section "Lenovo / thermal / fan related system drivers"
try {
    Get-CimInstance -ClassName Win32_SystemDriver |
        Where-Object { $_.Name -match "Lenovo|thermal|fan|ACPI|ENE|KB9022" -or $_.DisplayName -match "Lenovo|thermal|fan|ACPI|ENE|KB9022" } |
        Sort-Object Name |
        Select-Object Name, DisplayName, State, StartMode, PathName |
        Format-Table -AutoSize | Out-String -Width 240 | Write-Output
} catch {
    Write-Output ("Driver query failed: {0}" -f $_.Exception.Message)
}

Write-Section "Lenovo / thermal / fan related services"
try {
    Get-CimInstance -ClassName Win32_Service |
        Where-Object { $_.Name -match "Lenovo|thermal|fan|Vantage|ImController" -or $_.DisplayName -match "Lenovo|thermal|fan|Vantage|Intelligent Thermal" } |
        Sort-Object Name |
        Select-Object Name, DisplayName, State, StartMode |
        Format-Table -AutoSize | Out-String -Width 220 | Write-Output
} catch {
    Write-Output ("Service query failed: {0}" -f $_.Exception.Message)
}

Write-Section "ITS and SuperIO exact service configuration / file metadata (read only)"
try {
    $targetServices = @(Get-CimInstance -ClassName Win32_Service |
        Where-Object { $_.Name -in @("LITSSVC", "SuperIO") })
    foreach ($service in $targetServices) {
        $service | Select-Object Name, DisplayName, State, StartMode, StartName, PathName |
            Format-List | Out-String | Write-Output

        $servicePath = [string]$service.PathName
        if ($servicePath -match '^"([^"]+)"') {
            $binaryPath = $Matches[1]
        } elseif ($servicePath -match '^(.+?\.exe|.+?\.sys)(?:\s|$)') {
            $binaryPath = $Matches[1]
        } else {
            $binaryPath = $servicePath
        }

        if ($binaryPath -and (Test-Path -LiteralPath $binaryPath -PathType Leaf)) {
            $file = Get-Item -LiteralPath $binaryPath
            $file.VersionInfo | Select-Object FileName, FileDescription, CompanyName, FileVersion, ProductVersion |
                Format-List | Out-String | Write-Output
            Get-AuthenticodeSignature -FilePath $binaryPath |
                Select-Object Status, StatusMessage, SignerCertificate |
                Format-List | Out-String | Write-Output
        }
    }
} catch {
    Write-Output ("Service binary metadata query failed: {0}" -f $_.Exception.Message)
}

Write-Section "Signed driver metadata for ITS / Virtual Power Controller (read only)"
try {
    Get-CimInstance -ClassName Win32_PnPSignedDriver |
        Where-Object { $_.DeviceName -match "Notebook ITS|Virtual Power Controller" } |
        Select-Object DeviceName, DeviceID, DriverProviderName, DriverVersion, DriverDate, InfName, IsSigned |
        Format-List | Out-String -Width 240 | Write-Output
} catch {
    Write-Output ("Signed driver metadata query failed: {0}" -f $_.Exception.Message)
}

Write-Section "standard Win32_Fan sensors (read only)"
try {
    $fans = @(Get-CimInstance -ClassName Win32_Fan)
    if ($fans.Count -eq 0) { Write-Output "Win32_Fan returned no instances." }
    else { $fans | Select-Object Name, Status, DesiredSpeed, VariableSpeed | Format-List | Out-String | Write-Output }
} catch {
    Write-Output ("Win32_Fan query failed: {0}" -f $_.Exception.Message)
}

Write-Section "ACPI thermal zones (read only)"
try {
    $zones = @(Get-CimInstance -Namespace "root/WMI" -ClassName "MSAcpi_ThermalZoneTemperature")
    if ($zones.Count -eq 0) { Write-Output "No MSAcpi_ThermalZoneTemperature instances." }
    else {
        foreach ($zone in $zones) {
            $celsius = [math]::Round(($zone.CurrentTemperature / 10.0) - 273.15, 1)
            Write-Output ("Instance={0}  Current={1} C  Critical={2}" -f $zone.InstanceName, $celsius, $zone.CriticalTripPoint)
        }
    }
} catch {
    Write-Output ("Thermal-zone query failed: {0}" -f $_.Exception.Message)
}

Write-Output ""
Write-Output "Diagnostic complete. No WMI method, EC register, or fan setting was written."
