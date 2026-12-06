param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("probe", "read", "set")]
    [string]$Action,

    [int]$Value = 0
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

$FanWmiId = [uint32]0x04030001
$RequiredCapabilities = [uint32]0x7

function Send-Json([hashtable]$Data) {
    $json = ConvertTo-Json -InputObject $Data -Compress -Depth 5
    [Console]::Out.WriteLine($json)
}

function Invoke-LenovoMethod(
    [object]$WmiObject,
    [string]$MethodName,
    [hashtable]$Arguments,
    [string]$OutputProperty
) {
    $inParams = $WmiObject.GetMethodParameters($MethodName)
    if ($null -eq $inParams) {
        throw "WMI 메서드 입력 매개변수를 가져오지 못했습니다: $MethodName"
    }

    foreach ($key in $Arguments.Keys) {
        $inParams[$key] = $Arguments[$key]
    }

    $result = $WmiObject.InvokeMethod($MethodName, $inParams, $null)

    if ($OutputProperty) {
        if ($result -is [System.Management.ManagementBaseObject]) {
            $property = $result.Properties[$OutputProperty]
            if ($null -ne $property -and $null -ne $property.Value) {
                return [uint32]$property.Value
            }
        }
        if ($null -ne $result) {
            return [uint32]$result
        }
        throw "WMI 메서드가 $OutputProperty 값을 반환하지 않았습니다."
    }

    if ($result -is [System.Management.ManagementBaseObject]) {
        $returnProperty = $result.Properties["ReturnValue"]
        if ($null -ne $returnProperty -and $null -ne $returnProperty.Value) {
            return [uint32]$returnProperty.Value
        }
        return [uint32]0
    }
    if ($null -ne $result) {
        return [uint32]$result
    }
    return [uint32]0
}

function Get-ValidatedFanDevice {
    $computer = Get-WmiObject -Class Win32_ComputerSystem
    $biosInfo = Get-WmiObject -Class Win32_BIOS
    $model = [string]$computer.Model
    $sku = [string]$computer.SystemSKUNumber
    $family = [string]$computer.SystemFamily
    $manufacturer = [string]$computer.Manufacturer
    $biosVersion = [string]$biosInfo.SMBIOSBIOSVersion
    $identity = "$model $sku $family"

    if ($manufacturer -notmatch "Lenovo" -or
        ($identity -notmatch "20VF" -and $identity -notmatch "ThinkBook 14 G2 ARE")) {
        throw "지원 대상은 Lenovo ThinkBook 14 G2 ARE (Machine Type 20VF)입니다. 감지된 정보: $manufacturer / $identity"
    }

    $otherRows = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_OTHER_METHOD")
    if ($otherRows.Count -lt 1) {
        throw "LENOVO_OTHER_METHOD WMI 인터페이스가 없습니다."
    }

    $capRows = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_CAPABILITY_DATA_00" | Where-Object { [uint32]$_.IDs -eq $FanWmiId })
    if ($capRows.Count -lt 1) {
        throw "Fan 1의 LENOVO_CAPABILITY_DATA_00 항목을 찾을 수 없습니다."
    }

    $capability = [uint32]$capRows[0].Capability
    if (($capability -band $RequiredCapabilities) -ne $RequiredCapabilities) {
        throw ("Fan 1 WMI 기능이 읽기/쓰기 모두 지원되지 않습니다. Capability=0x{0:X8}" -f $capability)
    }

    $testRows = @(Get-WmiObject -Namespace "root\WMI" -Class "LENOVO_FAN_TEST_DATA")
    if ($testRows.Count -lt 1) {
        throw "펌웨어의 LENOVO_FAN_TEST_DATA가 없습니다. 안전한 RPM 범위를 확인할 수 없습니다."
    }

    $test = $testRows[0]
    $fanIds = @($test.FanId)
    $maxSpeeds = @($test.FanMaxSpeed)
    $minSpeeds = @($test.FanMinSpeed)
    $index = -1

    for ($i = 0; $i -lt $fanIds.Count; $i++) {
        if ([int]$fanIds[$i] -eq 1) {
            $index = $i
            break
        }
    }

    if ($index -lt 0 -or $index -ge $maxSpeeds.Count -or $index -ge $minSpeeds.Count) {
        throw "Fan Test Data에서 Fan ID 1의 RPM 범위를 찾을 수 없습니다."
    }

    $minRpm = [int]$minSpeeds[$index]
    $maxRpm = [int]$maxSpeeds[$index]
    if ($minRpm -le 0 -or $maxRpm -le $minRpm -or $maxRpm -gt 20000) {
        throw "펌웨어가 제공한 Fan 1 RPM 범위가 비정상입니다: $minRpm~$maxRpm"
    }

    return @{
        Wmi = $otherRows[0]
        Model = $model
        Bios = $biosVersion
        MinRpm = $minRpm
        MaxRpm = $maxRpm
        Capability = $capability
    }
}

try {
    switch ($Action) {
        "probe" {
            try {
                $device = Get-ValidatedFanDevice
                $currentRpm = Invoke-LenovoMethod -WmiObject $device.Wmi -MethodName "GetFeatureValue" -Arguments @{ IDs = $FanWmiId } -OutputProperty "value"

                if ($currentRpm -gt 20000) {
                    throw "펌웨어 RPM 조회 값이 비정상입니다: $currentRpm"
                }

                Send-Json @{
                    ok = $true
                    supported = $true
                    model = $device.Model
                    bios = $device.Bios
                    min_rpm = $device.MinRpm
                    max_rpm = $device.MaxRpm
                    current_rpm = $currentRpm
                    capability = $device.Capability
                }
                exit 0
            }
            catch {
                $computer = Get-WmiObject -Class Win32_ComputerSystem -ErrorAction SilentlyContinue
                $deviceName = if ($computer) { "$($computer.Manufacturer) $($computer.Model)" } else { "Lenovo 장치" }
                Send-Json @{
                    ok = $true
                    supported = $false
                    device = $deviceName
                    reason = $_.Exception.Message
                }
                exit 0
            }
        }

        "read" {
            $device = Get-ValidatedFanDevice
            $currentRpm = Invoke-LenovoMethod -WmiObject $device.Wmi -MethodName "GetFeatureValue" -Arguments @{ IDs = $FanWmiId } -OutputProperty "value"
            if ($currentRpm -gt 20000) {
                throw "펌웨어 RPM 조회 값이 비정상입니다: $currentRpm"
            }
            Send-Json @{ ok = $true; current_rpm = $currentRpm }
            exit 0
        }

        "set" {
            $device = Get-ValidatedFanDevice
            if ($Value -ne 0) {
                if ($Value -lt $device.MinRpm -or $Value -gt $device.MaxRpm) {
                    throw "설정 RPM이 펌웨어의 허용 범위를 벗어났습니다."
                }
                if (($Value % 100) -ne 0) {
                    throw "팬 목표 RPM은 100 RPM 단위여야 합니다."
                }
            }

            $returnCode = Invoke-LenovoMethod -WmiObject $device.Wmi -MethodName "SetFeatureValue" -Arguments @{ IDs = $FanWmiId; value = [uint32]$Value } -OutputProperty $null

            if ($returnCode -notin @(0, 1)) {
                throw ("Lenovo 펌웨어가 팬 설정을 거부했습니다. 반환 코드: $returnCode")
            }

            Send-Json @{ ok = $true; target_rpm = $Value; firmware_result = $returnCode }
            exit 0
        }
    }
}
catch {
    Send-Json @{ ok = $false; error = $_.Exception.Message }
    exit 1
}
