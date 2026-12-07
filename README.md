# ThinkBook 14 G2 ARE Fan Control Research

대상 기기는 Lenovo ThinkBook 14 G2 ARE, Machine Type 20VF (예: 20VFA00KKR)입니다. **중요: 현재 `fan_control.py`는 DYTC Quiet / Balanced / Performance 프로파일 전환기일 뿐, 요청하신 수동 팬 RPM/PWM 제어 프로그램이 아닙니다. 0~100% 속도 설정은 구현·검증되지 않았습니다. Lenovo Vantage와 기능이 겹치므로 이 GUI를 수동 팬 제어 목적으로 사용하지 마십시오.**



## 중요 정정: EC fan_mode 값의 의미

Linux 커널 ABI 문서는 Lenovo `fan_mode` 값을 다음과 같이 정의합니다: `0=Super Silent`, `1=Standard`, `2=Dust Cleaning`, `4=Efficient Thermal Dissipation`. 이전 검사기는 공개 FanControl 플러그인의 내부 기준값 명칭을 그대로 가져와 값 0을 `NORMAL`로 표시했지만, 이는 공식 ABI의 모드 이름과 다릅니다. 또한 실기기에서 읽은 값이 이미 0이었으므로 값 0을 다시 쓴 이전 시험은 실제 모드 변경을 입증하지 못했습니다. mode 1 반복 시험도 R_FAN 상태 변화가 없었으며, 물리적인 RPM 변화가 계측되지 않았습니다. 기존 `NORMAL/FAST` 시험을 다시 실행하지 마십시오.

## 현재 확인된 기기 상태 (20VF / FACN33WW V1.16)

사용자가 Windows 11에서 실행한 최초 진단 결과, root\\WMI에는 `LENOVO_UTILITY_DATA` 및 `LENOVO_UTILITY_EVENT`만 Lenovo 관련 클래스로 확인되었고, 이 프로젝트의 최초 프로토타입이 기대한 `LENOVO_OTHER_METHOD`, `LENOVO_CAPABILITY_DATA_00`, `LENOVO_FAN_TEST_DATA`는 존재하지 않았습니다. 따라서 그 WMI 백엔드는 이 펌웨어에서 작동하지 않으며 팬 쓰기 기능은 검증되지 않았습니다.

`LENOVO_UTILITY_DATA` GUID(`CE6C0974-0407-4F50-88BA-4FC3B6559AD8`)는 Linux 커널에서 Lenovo Super Hotkey Utility WMI로 식별됩니다. 공개된 구현은 마이크/오디오 음소거 LED 제어에 사용합니다. 이 GUID의 `SetFeature` / `SetFeatureEx`에 임의 값을 전달해 팬 제어를 시도하지 마십시오. 이 저장소는 확인되지 않은 EC 주소나 WMI 명령을 임의로 호출하지 않습니다.

진단에서 Lenovo Notebook ITS 서비스(`LITSSVC`)와 Lenovo ACPI-Compliant Virtual Power Controller(`ACPIVPC`)가 확인됐습니다. 후자는 `\\.\EnergyDrv` 장치를 제공합니다. `tools/probe_energydrv.py`는 `GENERIC_READ`로 열어 상태 조회(`0x831020C4`)만 전송하는 읽기 전용 검사기입니다. 별도의 DYTC/EC 검사기에서 쓰기 요청을 시험하며, 각 도구의 범위와 실기기 결과는 아래에 구분해 기록합니다.

공개 구현은 이 경로를 최저/정상/최고의 세 단계로 추상화하지만 정확한 PWM 퍼센트 제어를 제공하지 않습니다. 일부 ThinkBook 모델은 호환되지 않는다고 보고되어 있어, 20VF에서 동작하는지는 먼저 읽기 전용으로 확인해야 합니다. Lenovo ASD HWM의 `spio.sys`도 조사 후보로 남겨 두되, 파일명만으로 팬 제어 기능을 추정하거나 드라이버를 수동 시작하지 마십시오. 진단 스크립트는 LITSSVC 서비스와 ITS/VPC 드라이버의 경로·버전·서명 정보를 읽기 전용으로 수집합니다. SuperIO는 커널 드라이버이므로 별도 수집기에서 `spio.sys` 파일을 직접 복사하고 메타데이터를 확인합니다. 서비스를 시작하거나 설정을 바꾸지 않습니다.

현재까지 확인된 것은 DYTC 열관리 프로파일과 불연속 EC fan_mode 경로뿐입니다. 수동 RPM/PWM 제어는 미확인 상태입니다. Windows API 덤프는 중복 SSDT를 모두 내보내지 못하므로 Ubuntu Live USB에서 전체 DSDT/SSDT를 확보해 별도의 팬 목표값 ACPI 메서드가 있는지 확인해야 합니다.

## 실기기 진단 결과 (사용자 ThinkBook 20VF / FACN33WW V1.16)

2026-12-07 사용자 노트북에서 읽기 전용으로 확인한 사항:

- BIOS: `FACN33WW(V1.16)`
- Lenovo `LENOVO_OTHER_METHOD`, `LENOVO_CAPABILITY_DATA_00`, `LENOVO_FAN_TEST_DATA`, `LENOVO_GAMEZONE_DATA` 미등록
- `ACPIVPC` (Lenovo ACPI-Compliant Virtual Power Controller) 실행 중, 장치 드라이버 버전 `15.11.30.14`
- `LITSSVC` 실행 중, `LNBITSSvc.exe` 버전 `4.1.21.18`
- `SuperIO` (Lenovo ASD HWM / `spio.sys`)는 설치되어 있으나 진단 시 `Stopped`
- `Win32_Fan`의 "냉각 장치" 인스턴스는 있으나 `DesiredSpeed`와 `VariableSpeed` 값은 비어 있음

DYTC read-only 검사도 실기기에서 성공했습니다.

- QUERY 원시값: `0x50000101` — enabled=1, revision=5, subrevision=0
- GET 원시값: `0x08003B01`
- Linux DYTC 필드 정의에 따른 현재 function/mode: `MMC (desk) / Quiet (low power)`

`tools/probe_energydrv.py`에서 사용한 IOCTL `0x831020C4`의 selector 14는 이 `AcpiVpc.sys` 바이너리에서 EC 명령 `0x2B`로 매핑됩니다. Linux 커널의 Lenovo `ideapad-laptop` 구현은 `0x2B`를 `VPCCMD_R_FAN`으로 정의하고 현재 fan_mode 상태를 읽는 데 사용합니다. 따라서 사용자 노트북에서 반환된 원시값 `0`은 RPM이나 퍼센트가 아니라 EC fan-mode/status 코드 0으로 해석하는 것이 타당합니다.

2026-12-07 과거 시험에서 mode 0을 한 번 재전송했으며, 드라이버는 성공을 반환했고 사후 R_FAN은 0으로 유지됐습니다. 이어서 mode 1을 13회 전송했지만 R_FAN 변화는 관찰되지 않았습니다. mode 0은 공식 ABI상 Super Silent, mode 1은 Standard입니다. 시험 전부터 R_FAN이 0이었기 때문에 mode 0 시험은 모드 변경을 입증하지 못하며, 팬의 물리적 소음/풍량 또는 RPM도 측정하지 않았습니다.

공개 Lenovo 플러그인은 쓰기 IOCTL `0x831020C0`에 mode 0과 1을 반복 전송하며 자체적으로 NORMAL/FAST라고 분류하지만, 이는 공식 ABI 모드 명칭과 다릅니다. 이 프로젝트의 과거 시험에서는 mode 1에도 R_FAN 상태값 변화가 관찰되지 않았습니다. 이 경로는 연속적인 0~100% PWM 제어가 아닙니다.

별도의 LOQ 대상 공개 프로젝트에서 EnergyDrv 전원 모드 프리셋 요청을 사용하는 사례도 있지만, 그 구현의 검증 대상은 LOQ이며 ThinkBook 20VF 지원 증거는 없습니다. 따라서 이 모델에서 임의로 프리셋 쓰기를 시도하지 않습니다.

### Windows ACPI 추출물의 한계

사용자가 올린 Windows ACPI ZIP에는 38개 테이블 ID가 열거되어 있고 `SSDT` 서명이 21회 나타납니다. 하지만 Microsoft의 `GetSystemFirmwareTable` API는 같은 서명의 테이블을 모두 열거하면서도 실제 데이터 조회는 첫 번째 것만 반환합니다. 따라서 ZIP에는 `SSDT.aml` 하나만 들어 있고, DSDT 및 나머지 SSDT는 포함되지 않았습니다.

포함된 `SSDT.aml`은 OEM Table ID가 `CB-01`이며 문자열에 UCSI/USB Type-C 장치와 메서드가 나타납니다. 현재 자료만으로 팬 제어 ACPI 메서드를 확인할 수 없습니다. 팬 제어 코드가 없다고 단정할 수는 없습니다.

## 추가 확인: EC fan_mode 상태 읽기

Linux 커널의 [Lenovo ideapad-laptop 구현](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/%2B/482deed9dfa065cf3f68372dadac857541c7d504/drivers/platform/x86/ideapad-laptop.c)은 `VPCCMD_R_FAN=0x2B`로 fan_mode를 읽고 `VPCCMD_W_FAN=0x22`로 값을 기록합니다. 쓰기 가능한 숫자 상태는 0, 1, 2, 4이며 3은 거부됩니다. Linux 드라이버는 이 값을 RPM이나 PWM 퍼센트로 취급하지 않습니다.

현재 upstream Linux 드라이버는 `R_FAN` 읽기 요청이 성공할 때 `features.fan_mode`를 활성화하고 sysfs `fan_mode` 속성을 노출합니다. 이 ThinkBook에서도 Windows를 통한 대응 R_FAN 읽기가 성공했으므로 Linux에서도 지원 속성이 노출될 가능성이 있습니다. 다만 실제 20VF에서 Linux로 부팅해 확인한 결과는 아직 없습니다.

이 ThinkBook의 `AcpiVpc.sys`는 read IOCTL `0x831020C4`에서 selector 14를 EC 명령 `0x2B`로 변환합니다. 이전 실기기 출력 `Raw state value: 0`은 이에 따라 **fan_mode 코드 0**으로 해석할 수 있습니다. `0x831020C0`에 후보 NORMAL 입력 `[6, 1, 0]`을 전송한 시험은 드라이버 성공 및 사후 읽기값 0을 확인했습니다. mode 1 입력 `[6, 1, 1]`을 13회 전송한 과거 시험에서는 R_FAN 값이 바뀌지 않았고 mode 0 재전송 후에도 0이었습니다. 실제 팬 소음/풍량 변화는 별도로 확인되지 않았으며, 상태 2/4도 시험하지 않았습니다. 0~100% 수동 PWM 제어와는 별개의 기능입니다.

## 과거 EC fan_mode 쓰기 시험 기록 (참고만, 재실행 금지)

2026-12-07의 과거 실기기 시험은 mode 0을 다시 썼고, mode 1을 제한적으로 반복 전송했습니다. 두 경우 모두 `R_FAN`은 0으로 유지됐고 실제 팬 RPM은 계측하지 않았습니다. 당시 시험기의 `NORMAL/FAST` 표기는 공개 플러그인의 내부 enum에서 가져온 것으로, 공식 Linux ABI의 실제 모드 명칭과 다릅니다. 따라서 이 기록은 팬 속도 제어가 작동했다는 증거가 아닙니다.

오해를 유발하고 불필요한 EC 쓰기를 반복하지 않도록 과거 쓰기 시험기 `tools/test_fan_mode.py`와 `tools/test_fast_pulse.py`는 저장소에서 제거했습니다. 현재 남겨 둔 `tools/probe_energydrv.py`는 읽기 전용입니다.

## FAST 펄스 실기기 시험 결과 (2026-12-07)

사용자가 현재 저장소에서 제거된 과거 mode 1 반복 쓰기 시험기를 실행했습니다.

- 사전 `R_FAN`: 0
- mode 1 쓰기 `[6, 1, 1]`: 13회
- 시험 구간 중 `R_FAN` 변화: 없음, 계속 0
- mode 0 복귀 쓰기 `[6, 1, 0]`: 성공
- 복귀 후 `R_FAN`: 0
- 도구의 복귀 검증: PASS

해석: IOCTL 요청은 드라이버 오류 없이 처리되었고 NORMAL 복귀 후 읽기값도 원래 값과 일치했습니다. 하지만 FAST 구간에서 EC fan_mode 상태 전환은 관찰되지 않았습니다. EC가 팬 회전 변화를 해당 상태값에 표시하지 않을 수도 있으므로 물리적 팬 반응이 없었다고 단정하지 않지만, 이 모델에서 FAST 모드가 실제 전환됐다고 확인할 수도 없습니다. 동일한 반복 시험이나 상태값 2/4 쓰기를 임의로 재실행하지 않습니다.

## 추가 분석: 2026-12-07 Lenovo 드라이버 덤프

업로드된 `AcpiVpc.sys`, `LNBITSSvc.exe`, `spio.sys`를 정적으로 분석했습니다. ACPIVPC에는 DYTC ACPI 요청(`0x8310213C`), GSBI 요청(`0x83102138`), ITHC 요청(`0x83102140`)이 확인됩니다. Lenovo ITS 서비스에는 DYTC/ITHC 호출 및 ITHC 온도 취득 관련 문자열이 있습니다. 이들에서 팬 목표 RPM/PWM을 직접 설정하는 경로는 아직 확인되지 않았습니다. `0x831020C0`는 EC fan_mode 쓰기 경로지만, 연속적인 0~100% PWM 제어로 확인된 것은 아닙니다. `spio.sys`는 포트/메모리 읽기·쓰기 IOCTL을 포함하지만 팬 레지스터 주소는 확인되지 않았습니다.

상세한 IOCTL 분기, 바이너리 SHA-256, 정적 분석 근거 및 다음 단계를 [드라이버 분석 보고서](docs/DRIVER_REVERSE_ENGINEERING_2026-12-07.md)에 정리했습니다.

## 구현 상태

기존 WMI 기반 0~100% 팬 슬라이더는 이 모델에서 필요한 WMI 클래스가 없어 작동하지 않습니다. 과거 W_FAN mode 0/1 시험은 모드 변경과 물리적 팬 반응을 입증하지 못했습니다. DYTC Quiet/Performance/Balanced 열관리 프로파일 전환은 실기기에서 확인됐지만, 이는 사용자가 요구한 수동 RPM/PWM 제어가 아닙니다. 따라서 현재 GUI는 요청한 결과물을 제공하지 못한 상태입니다.

현재 메인 `fan_control.py`는 DYTC QUERY/GET으로 현재 프로파일을 읽고, MMC(11)/Quiet(3), MMC(11)/Performance(2), STD(0)/Balanced(15)의 검증된 상태 조합을 표시합니다. Quiet/Performance는 각 SET 명령, Balanced는 RESET(0x1FF)을 사용하고 GET으로 결과를 재확인합니다. 변경 오류가 발생하면 직전의 검증된 프로파일로 복구를 시도합니다. 관리자 권한이 없으면 읽기 전용으로 동작합니다.

현재 후속 작업은 Ubuntu Live USB에서 전체 DSDT/SSDT를 확보해 이 모델에 직접 팬 목표 RPM/PWM을 지정하는 ACPI 메서드가 있는지 확인하는 것입니다. 과거 W_FAN 쓰기 시험은 재실행하지 않습니다.

## 중요한 하드웨어 제한

현재 ThinkBook 20VF에서는 DYTC 프로파일 전환만 실기기에서 검증됐습니다. EC fan_mode 시험은 RPM/PWM 제어 또는 실제 팬 회전 변화를 입증하지 못했습니다. 수동 RPM/PWM 직접 제어는 아직 확인되지 않았습니다.

이 프로젝트는 임의 EC 주소, 미확인 WMI 명령, 팬 PWM을 직접 조절한다고 입증되지 않은 IOCTL을 사용하지 않습니다. 프로파일 변경은 Lenovo 펌웨어의 열관리 정책에 따라 팬과 CPU 전력/성능 동작을 함께 바꿀 수 있습니다. 앱은 팬 RPM을 측정하지 않습니다. 전원 차단이나 강제 종료 시점에 프로파일 복구를 보장하지 않으므로, 현재 선택한 프로파일은 앱을 닫아도 유지됩니다. 필요하면 GUI 또는 Lenovo Vantage에서 Quiet, Balanced, Performance 중 원하는 프로파일로 되돌리십시오.

## 실행

1. Windows 11 x64에 Python 3.10 이상 설치
2. 최신 저장소 ZIP을 내려받아 압축 해제
3. `run_as_admin.bat` 실행
4. UAC 관리자 권한 요청 승인
5. GUI에서 현재 DYTC 프로파일을 확인하고 Quiet, Balanced 또는 Performance를 선택

직접 실행하려면 프로젝트 폴더에서 다음 명령을 사용합니다.

    py -3 .\\fan_control.py

관리자 권한이 없으면 현재 상태만 읽을 수 있고 프로파일 변경 버튼은 비활성화됩니다. 이 앱은 팬 RPM/PWM 슬라이더를 제공하지 않습니다. 프로파일 변경은 현재 선택 상태로 유지되며 GUI를 닫을 때 자동으로 Quiet으로 돌아가지는 않습니다.

DYTC 필드 및 설정 상수의 단위 테스트:

    py -3 -m unittest discover -s tests -v

외부 Python 패키지는 필요하지 않습니다. GUI는 Tkinter와 Windows `EnergyDrv` DeviceIoControl을 사용합니다.

## 추가 진단

관리자 PowerShell에서 Lenovo WMI 클래스, 메서드 서명, 관련 PnP 장치·드라이버·서비스 및 ACPI 열영역을 읽기 전용으로 수집하십시오.

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\diagnose.ps1

ACPI 테이블 Windows API 덤프 (동일 서명은 첫 테이블만 가져옴):

    py -3 .\tools\dump_acpi.py

Ubuntu Live USB에서 Lenovo Linux 드라이버의 실제 지원 여부를 읽기 전용으로 확인할 수 있습니다. 먼저 다음 명령으로 upstream 드라이버를 로드한 다음 프로젝트의 검사 스크립트를 실행하십시오.

    sudo modprobe ideapad_laptop
    bash ./tools/probe_linux_controls.sh

이 스크립트는 sysfs의 `fan_mode`와 `platform_profile` 값 및 선택지를 읽기만 합니다. 팬 모드나 프로파일을 변경하지 않습니다. `fan_mode`가 노출되면 Linux 드라이버가 R_FAN 읽기 경로를 지원한다고 판정했다는 뜻입니다.

전체 DSDT/SSDT 수집은 Ubuntu Live USB로 노트북을 직접 부팅한 후 (WSL이 아님) 다음 스크립트를 실행하십시오.

    bash ./tools/dump_linux_acpi.sh

생성되는 `ThinkBook_20VF_ACPI_Linux_*.tar.gz`에는 Linux가 노출한 DSDT와 모든 SSDT 파일이 포함됩니다.

Lenovo VPC, SuperIO 및 ITS 드라이버 파일 수집 (읽기 전용):

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\collect_lenovo_drivers.ps1

생성되는 `Lenovo_20VF_DriverDump_*.zip`에는 `AcpiVpc.sys`, `spio.sys`, `LNBITSSvc.exe`, 관련 INF 파일의 복사본과 버전/서명/SHA-256 정보가 포함됩니다. 드라이버를 시작하거나 중지하지 않습니다.

Lenovo ACPI Virtual Power Controller의 EnergyDrv 읽기 전용 확인:

    py -3 .\tools\probe_energydrv.py

이 명령은 장치 핸들 오픈 및 읽기 요청(IOCTL 0x831020C4, selector 14)만 수행합니다. 해당 selector는 EC `VPCCMD_R_FAN`(0x2B)로 매핑되므로 반환값은 숫자 fan_mode 코드이며 RPM이나 PWM 퍼센트가 아닙니다. 어떠한 쓰기 IOCTL도 호출하지 않습니다.

현재 열관리 프로파일 조회 (읽기 전용):

    py -3 .\tools\probe_dytc_mode.py

이 검사는 DYTC GET 명령값 2만 전송해 현재 function/mode 필드를 읽습니다. SET 및 RESET 명령은 전송하지 않습니다. Linux 커널의 DYTC 필드 정의에 따라 function은 STD/CQL/MMC, mode는 Performance/Quiet/Balanced로 표시합니다. 출력이 Unknown이면 임의로 매핑하지 말고 원시값을 공유하십시오.

## 임시 DYTC Performance 프로파일 시험

실기기에서 확인된 현재 DYTC 상태는 `MMC (desk) / Quiet`입니다. 최신 Linux Lenovo 드라이버의 플랫폼 프로파일 구현은 이 function을 유지하면서 DYTC SET 명령으로 Performance 또는 Quiet을 설정하고, Balanced로 복귀할 때는 RESET 명령을 사용합니다. 이 프로젝트는 현재값이 정확히 MMC/Quiet일 때만 시험하도록 제한한 `tools/test_dytc_performance.py`를 추가했습니다.

실기기 결과(2026-12-07):
- 사전 GET: `0x08003B01` → MMC / Quiet (11 / 3)
- Performance SET: `0x0012B001` → 사후 GET `0x08002B01`, MMC / Performance (11 / 2)
- Quiet 복귀 SET: `0x0013B001` → 복귀 GET `0x08003B01`, MMC / Quiet (11 / 3)
- Quiet 복귀 검증: PASS

따라서 이 모델에서 DYTC 프로파일 변경과 복귀가 실제로 확인됐습니다. 다만 RPM/PWM 값이나 팬의 물리적 소음·풍량 변화는 이 로그에 포함되지 않았으므로 수동 팬 속도 제어가 입증된 것은 아닙니다.

관리자 PowerShell에서 다음 명령을 실행하면 Performance 프로파일을 잠시 적용한 뒤 원래 Quiet으로 복구합니다.

    py -3 .\\tools\\test_dytc_performance.py --test-performance --confirm

기본 관찰 시간은 10초이며 `--seconds 1`부터 `--seconds 20`까지 지정할 수 있습니다. 사전 GET 결과가 MMC/Quiet(11/3)가 아니면 아무것도 변경하지 않습니다. Performance 명령 후 GET으로 MMC/Performance(11/2)를 확인하고, 시험 종료·Ctrl+C·일반 예외 경로에서 MMC/Quiet으로 복구한 뒤 GET으로 재확인합니다.

이 시험은 DYTC 열관리 프로파일을 일시 전환할 뿐 팬 PWM/RPM을 직접 지정하지 않습니다. Performance 상태에서 팬 소음이나 풍량이 늘어나는지는 별도로 관찰해야 합니다. 전원 차단이나 강제 프로세스 종료 때 자동 복구는 보장되지 않습니다. Lenovo Vantage에서 모드를 동시에 바꾸지 마십시오. 2026-12-07 실기기에서 Quiet→Performance→Quiet 전환과 Quiet 복귀 검증 PASS를 확인했습니다.

## DYTC Balanced 프로파일 실기기 확인

Linux upstream Lenovo 드라이버는 Balanced 기본 모드를 `DYTC_MODE_BALANCE=0xF`로 정의하고, RESET 요청(`0x1FF`)으로 기본 프로파일에 복귀합니다. 이때 GET의 function 필드는 `STD=0`, mode 필드는 `15`로 반환됩니다. Balanced가 MMC function(11)을 유지하는 것은 아니므로 function/mode 쌍을 구분해 판독해야 합니다. [Linux upstream 구현](https://github.com/torvalds/linux/blob/d14d00a5fea1ee2540be6a2238314b7ba1e41f86/drivers/platform/x86/lenovo/ideapad-laptop.c)

사용자가 실행한 결과(2026-12-07):
- 사전 상태: `0x08003B01` → MMC / Quiet (11 / 3)
- DYTC RESET: `0x000001FF`
- RESET 후 상태: `0x0001F001` → STD / Balanced (0 / 15)
- Quiet 복원 요청: `0x0013B001`
- 복원 후 상태: `0x08013B01` → MMC / Quiet (11 / 3)
- Quiet 복원 확인: PASS

처음 검사기는 Balanced가 MMC/15일 것으로 잘못 가정해 “미확인”을 출력했지만, 실제 값은 Linux 정의와 일치하는 STD/15입니다. 따라서 **Balanced 전환도 성공했고 Quiet 복귀도 확인됐습니다.** GET 응답의 function/mode 필드 외 추가 비트의 의미는 이 분석에서 해석하지 않습니다.

관리자 PowerShell에서 재검증할 때:

    py -3 .\\tools\\test_dytc_balanced.py --test-balanced --confirm

수정된 검사기는 STD(0)/Balanced(15)를 정상 성공으로 판정합니다. 관찰 시간은 기본 10초, 1~20초입니다. 이 시험도 열관리 프로파일만 변경하며 팬 PWM/RPM을 직접 설정하지 않습니다.

Lenovo DYTC 기능/버전 조회 (읽기 전용):

    py -3 .\tools\probe_dytc.py

이 명령은 EnergyDrv의 IOCTL 0x8310213C에 DYTC QUERY 명령값 0만 전달합니다. Linux Lenovo DYTC 구현에서 QUERY(0)는 기능 활성화 및 프로토콜 버전 확인용이며 SET/RESET 명령을 전송하지 않습니다. 20VF 실기기에서는 `0x50000101`을 반환해 enabled=1, revision=5, subrevision=0으로 확인됐습니다.

저장소 루트에 생성되는 `ThinkBook_20VF_ACPI_*.zip`을 공유하면 AML의 WMI/ACPI 메서드를 분석할 수 있습니다. 덤프 도구는 Windows ACPI 테이블 조회 API만 사용하며 EC 레지스터에 접근하거나 쓰지 않습니다. Windows가 같은 서명의 여러 SSDT를 모두 제공하지 않을 수 있다는 점은 덤프 안에 기록됩니다.

진단 스크립트와 덤프 도구는 사용자 시리얼 번호를 출력하거나 수집하지 않습니다.

## 기술 참고

- Lenovo Linux kernel WMI Other Mode 문서: https://docs.kernel.org/7.1/wmi/devices/lenovo-wmi-other.html
- Lenovo WMI Other Mode 드라이버: https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/wmi-other.c
- Lenovo WMI Capability Data 드라이버: https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/wmi-capdata.c
- ThinkBook 14 G2 ARE 지원 페이지: https://pcsupport.lenovo.com/us/en/products/laptops-and-netbooks/thinkbook-series/thinkbook-14-g2-are/20vf/downloads

이 프로젝트는 Lenovo 공식 소프트웨어가 아닙니다. Lenovo 제품 또는 펌웨어와 관련된 보증을 제공하지 않습니다.


## 2026-12-07 ACPI 덤프에서 발견한 팬 제어 메서드

전체 DSDT 1개와 SSDT 21개를 분석하는 과정에서 `\_SB.PCI0.LPC0.EC0` 아래에 `FANG(1 인수)` 및 `FANW(2 인수)`가 확인됐습니다. 두 메서드는 Mutex로 보호되는 인덱스 기반 EC 데이터 읽기/쓰기 래퍼입니다. 이 발견은 수동 팬 제어를 위한 중요한 후보 경로입니다.

Linux upstream `thinkpad_acpi`의 E531 구현도 동일한 메서드 이름을 사용하고 `0x8100`, `0x8102`, `0x8106`을 읽거나 써서 0~100% 팬 설정을 구현합니다. 그러나 해당 값 매핑은 E531에서 검증된 것이며 ThinkBook 20VF에서 검증된 것은 아닙니다. 현재 이 프로젝트는 이 인덱스를 실제 노트북에 쓰지 않았습니다. 먼저 `FANG` 읽기만으로 값을 비교할 수 있는 합법적인 Windows ACPI 평가 경로를 확보해야 합니다. 자세한 내용은 [드라이버 역공학 보고서](docs/DRIVER_REVERSE_ENGINEERING_2026-12-07.md)의 15절을 참조하십시오.

EC 장치의 Windows PnP 정보만 읽는 진단 스크립트:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\tools\\inspect_acpi_ec.ps1

이 도구는 `ACPI\\PNP0C09` 장치의 인스턴스 ID, 서비스, 필터 및 서명 드라이버 정보를 조회합니다. ACPI 메서드나 EC 레지스터를 호출하지 않습니다.


## Windows 장치 스택 확인 결과 (2026-12-07)

- `ACPI\\PNP0C09\\4&2cc38e7b&0` / BIOS path `\\_SB.PCI0.LPC0.EC0`: Started, ACPI driver stack, ProblemCode 0.
- `ACPI\\VPC2004\\0` / BIOS path `\\_SB.PCI0.LPC0.EC0.VPC0`: Started, Lenovo `ACPIVPC` service, `AcpiVpc.sys` 15.11.30.14, stack ACPIVPC → ACPI. This is the existing `EnergyDrv` path.
- `ACPI\\IDEA2004\\5&34fdda09&0` / BIOS path `\\_SB.PCI0.LPC0.EC0.ITSD`: PnP device state Stopped, Lenovo Notebook ITS 4.1.21.18. Do not start or alter it just for fan testing.

DSDT places `FANG` / `FANW` directly under EC0, while ACPIVPC is attached to the child VPC0 stack. Windows `IOCTL_ACPI_EVAL_METHOD` evaluates immediate child methods of the PDO targeted by a device-stack driver; `IOCTL_ACPI_EVAL_METHOD_EX` evaluates descendants. Therefore the VPC0 EnergyDrv path is not assumed to be able to invoke its parent EC0's FANG method. A dedicated, device-specific UMDF 2 or KMDF filter on the EC0 / PNP0C09 stack is the documented route to evaluate FANG from that stack. Such a filter must safely pass through all unrelated I/O. No filter has been installed and no FANG/FANW runtime call has been made yet.

Microsoft references: [synchronous ACPI method evaluation](https://learn.microsoft.com/en-us/windows-hardware/drivers/acpi/evaluating-acpi-control-methods-synchronously), [UMDF filter installation](https://learn.microsoft.com/en-us/windows-hardware/drivers/wdf/installing-a-umdf-filter-driver).
