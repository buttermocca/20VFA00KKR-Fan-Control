# Read-only inspection of the Windows ACPI Embedded Controller device.
# This script does not open the EC, invoke ACPI methods, or write registers.

$ErrorActionPreference = 'Continue'

Write-Host '=== ACPI Embedded Controller (PNP0C09) ===' -ForegroundColor Cyan
$devices = @(Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'ACPI\PNP0C09*'
})

if ($devices.Count -eq 0) {
    Write-Host 'No present ACPI\PNP0C09 device was returned by Get-PnpDevice.'
    Write-Host 'No hardware settings were changed.'
    exit 0
}

foreach ($device in $devices) {
    Write-Host ''
    $device | Format-List Status, Class, FriendlyName, InstanceId

    $propertyNames = @(
        'DEVPKEY_Device_Service',
        'DEVPKEY_Device_UpperFilters',
        'DEVPKEY_Device_LowerFilters',
        'DEVPKEY_Device_Parent',
        'DEVPKEY_Device_LocationPaths',
        'DEVPKEY_Device_HardwareIds',
        'DEVPKEY_Device_ProblemCode'
    )

    $properties = foreach ($propertyName in $propertyNames) {
        try {
            $property = Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName $propertyName -ErrorAction Stop
            [pscustomobject]@{
                Property = $propertyName
                Data     = ($property.Data -join '; ')
            }
        } catch {
            [pscustomobject]@{
                Property = $propertyName
                Data     = "<unavailable: $($_.Exception.Message)>"
            }
        }
    }
    $properties | Format-Table -Wrap -AutoSize

    Write-Host '--- Matching signed driver ---'
    try {
        Get-CimInstance Win32_PnPSignedDriver |
            Where-Object { $_.DeviceID -eq $device.InstanceId } |
            Select-Object DeviceName, DriverProviderName, DriverVersion, DriverDate, InfName, IsSigned |
            Format-List
    } catch {
        Write-Host $_.Exception.Message
    }
}

Write-Host ''
Write-Host 'Read-only inspection complete. No ACPI method or EC register was accessed.'
