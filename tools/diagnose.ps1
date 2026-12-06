$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

Write-Output "=== ThinkBook Fan Control: read-only WMI diagnostics ==="
$computer = Get-WmiObject -Class Win32_ComputerSystem
$bios = Get-WmiObject -Class Win32_BIOS
Write-Output ("Manufacturer : {0}" -f $computer.Manufacturer)
Write-Output ("Model        : {0}" -f $computer.Model)
Write-Output ("System SKU   : {0}" -f $computer.SystemSKUNumber)
Write-Output ("Family       : {0}" -f $computer.SystemFamily)
Write-Output ("BIOS         : {0}" -f $bios.SMBIOSBIOSVersion)

Write-Output ""
Write-Output "=== Lenovo WMI classes ==="
Get-WmiObject -Namespace "root\WMI" -List |
    Where-Object { $_.Name -like "LENOVO_*" } |
    Select-Object -ExpandProperty Name |
    Sort-Object |
    ForEach-Object { Write-Output $_ }

Write-Output ""
Write-Output "=== LENOVO_OTHER_METHOD methods ==="
try {
    $methodClass = Get-WmiObject -Namespace "root\WMI" -List -Class "LENOVO_OTHER_METHOD"
    $methodClass.Methods | ForEach-Object {
        Write-Output ("{0} | In: {1} | Out: {2}" -f $_.Name, $_.InParameters, $_.OutParameters)
    }
}
catch {
    Write-Output ("LENOVO_OTHER_METHOD unavailable: {0}" -f $_.Exception.Message)
}

Write-Output ""
Write-Output "=== Fan 1 capability (ID 0x04030001) ==="
try {
    $fanId = [uint32]0x04030001
    $capRows = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_CAPABILITY_DATA_00" | Where-Object { [uint32]$_.IDs -eq $fanId })
    if ($capRows.Count -eq 0) {
        Write-Output "No Fan 1 capability row"
    }
    else {
        $capRows | Select-Object IDs, Capability, DefaultValue | Format-List | Out-String | Write-Output
        $flags = [uint32]$capRows[0].Capability
        Write-Output ("Valid/Get/Set flags: 0x{0:X8} (expected low bits 0x7)" -f $flags)
    }
}
catch {
    Write-Output ("Capability data unavailable: {0}" -f $_.Exception.Message)
}

Write-Output ""
Write-Output "=== Fan test RPM data ==="
try {
    $fanRows = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_FAN_TEST_DATA")
    if ($fanRows.Count -eq 0) {
        Write-Output "LENOVO_FAN_TEST_DATA unavailable"
    }
    else {
        foreach ($row in $fanRows) {
            Write-Output ("NumOfFans: {0}" -f $row.NumOfFans)
            Write-Output ("FanId: {0}" -f (@($row.FanId) -join ", "))
            Write-Output ("FanMinSpeed: {0}" -f (@($row.FanMinSpeed) -join ", "))
            Write-Output ("FanMaxSpeed: {0}" -f (@($row.FanMaxSpeed) -join ", "))
        }
    }
}
catch {
    Write-Output ("Fan test data unavailable: {0}" -f $_.Exception.Message)
}

Write-Output ""
Write-Output "=== Read-only current RPM query ==="
try {
    $other = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_OTHER_METHOD")
    if ($other.Count -eq 0) {
        Write-Output "LENOVO_OTHER_METHOD has no instances"
    }
    else {
        $inputParameters = $other[0].GetMethodParameters("GetFeatureValue")
        $inputParameters.IDs = [uint32]0x04030001
        $current = $other[0].InvokeMethod("GetFeatureValue", $inputParameters, $null)
        Write-Output ("GetFeatureValue(0x04030001): {0}" -f $current)
    }
}
catch {
    Write-Output ("GetFeatureValue failed: {0}" -f $_.Exception.Message)
}

Write-Output ""
Write-Output "Diagnostics complete. No fan settings were changed."
