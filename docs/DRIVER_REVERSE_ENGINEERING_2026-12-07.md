# Lenovo 20VF 드라이버 정적 분석 메모

분석일: 2026-12-07  
대상 장치: ThinkBook 14 G2 ARE / 20VF / FACN33WW V1.16  
근거: 사용자가 업로드한 `Lenovo_20VF_DriverDump_20261207_010130.zip`의 바이너리·INF 및 Windows 진단 결과

## 1. 덤프 파일 식별

| 파일 | 크기 | SHA-256 | 확인 내용 |
|---|---:|---|---|
| `AcpiVpc.sys` | 52,800 B | `c02b879e601c1689425bdd71ec6fc2ccf66d75436e973ab4f209d45473e58c95` | Lenovo ACPI Virtual Power Controller, 버전 15.11.30.14 |
| `LNBITSSvc.exe` | 1,831,672 B | `5f1756f0244292e59655229ca986fbc3912d29f7f1bad4540018e9ef525b0915` | Lenovo Notebook ITS Service, 버전 4.1.21.18 |
| `spio.sys` | 11,848 B | `cbc20b73f9591d7c89b9c8220fc1a80cbb3bee64b9e1f980f79ba9f267f419a7` | Lenovo ASD HWM driver, 현재 장치에서는 Stopped |
| `oem130.inf` | 3,152 B | `f6947dad3150f4222f76e8c9de53023010ee65b91682eb104689c65189b1b17c` | ACPIVPC 드라이버 설치 INF |
| `oem24.inf` | 1,767 B | `d13610a87cada05b42bbbb139fd7356e72740cd897bd8e2eeeef363f65f8da9c` | LNBITS/ITS 설치 INF |

모든 분석은 바이너리의 정적 문자열·PE import·x64 분기 코드를 확인하는 방식으로 진행했습니다. 장치에 IOCTL을 추가 전송하거나 드라이버를 시작·중지하지 않았습니다.

## 2. ACPIVPC / EnergyDrv 인터페이스

`AcpiVpc.sys`에는 `\\Device\\EnergyDrv`와 `\\DosDevices\\EnergyDrv`가 존재합니다. 드라이버는 `DeviceIoControl` 요청을 다수의 IOCTL 분기로 처리합니다. 단순히 팬 상태만 읽는 전용 장치는 아닙니다.

### 2.1 IOCTL 0x831020C4

- 4바이트 입력값을 받아 EC/VPC 명령으로 변환한 뒤 결과 DWORD를 반환하는 분기가 확인됩니다.
- 기존 실기기 진단에서 입력값 14를 전달했을 때 IOCTL 자체는 성공하고 4바이트 원시값 0을 반환했습니다.
- 이 원시값을 RPM, 퍼센트, 팬 정지, 정상 모드로 해석할 근거는 아직 없습니다.
- 이 요청은 읽기 진단 용도로만 사용합니다.

### 2.2 IOCTL 0x831020C0

- 드라이버는 12바이트 입력을 요구하며 입력 명령 ID 일부를 VPC/EC 명령으로 매핑합니다.
- 공개된 Lenovo 팬 유틸리티는 이 IOCTL에 `[6, 1, mode]` 형태를 전달해 NORMAL/FAST 동작을 시도합니다.
- 해당 공개 프로젝트의 설명상 고속 팬 동작은 약 9초 작동 후 약 2초 멈추는 Dust Removal 사이클을 반복하는 방식입니다.
- 따라서 이것은 지속적인 임의 PWM 퍼센트 제어로 간주할 수 없습니다.
- 이 프로젝트는 20VF에서 이 IOCTL을 실험적으로 호출하지 않습니다.

### 2.3 IOCTL 0x8310213C — DYTC

정적 디스어셈블리에서 이 분기는 4바이트 입력값을 받아 내부 헬퍼를 호출합니다. 헬퍼가 Windows ACPI 평가 요청(`IOCTL_ACPI_EVAL_METHOD`)에 `DYTC` 메서드 이름과 전달받은 정수 인수를 넣는 것이 확인됩니다.

따라서 이 요청은 팬 듀티를 직접 쓰는 PWM 인터페이스가 아니라 Lenovo DYTC(Dynamic Thermal Control) ACPI 경로입니다. Linux 커널의 Lenovo 플랫폼 프로파일 구현은 DYTC 명령 0을 기능/리비전 조회, 1을 설정, 2를 현재 function/mode 조회, 0x1FF를 기본값 복원으로 정의합니다. QUERY 응답의 bit 8은 활성화 여부, bits 16–27은 subrevision, bits 28–31은 revision입니다. QUERY 응답의 나머지 하위 비트에 대해서는 이 구현이 별도 의미를 정의하지 않습니다. 실제 20VF에서 어떤 프로파일 값이 유효한지는 별도 펌웨어 검증이 필요합니다.

사용자 실기기 QUERY 결과는 `0x50000101`입니다. 정의된 필드만 해석하면 DYTC 활성화(bit 8=1), revision 5(bits 28–31), subrevision 0(bits 16–27)입니다. revision 5는 Linux 드라이버가 플랫폼 프로파일 초기화를 허용하는 최소 버전 조건(5 이상)을 만족합니다. 하위 바이트 `0x01`은 해당 Linux 정의에서 별도 의미가 부여되지 않으므로 현재 해석하지 않습니다. 이것은 팬 속도나 PWM 값이 아닙니다.

### 2.4 IOCTL 0x83102138 — ITHC

이 분기는 4바이트 입력과 최소 0x53바이트 출력 버퍼를 요구합니다. 내부 ACPI 평가 요청에 `ITHC` 메서드 이름과 입력 정수를 전달합니다. 즉 ACPIVPC 드라이버에는 별도의 ITHC ACPI 요청 경로가 포함되어 있습니다.

`LNBITSSvc.exe`에는 `ITHC DeviceIoControl input/output`, `ITHC Method error`, `CB ITHC GetTemp error` 로그 문자열이 나타납니다. 다만 서비스 바이너리에서 확인된 IOCTL 상수는 `0x8310213C`와 `0x83102140`이며, `0x83102138`을 직접 호출하는 코드 연결은 확인하지 못했습니다. 따라서 ITHC가 이 서비스의 온도 취득에 실제로 사용되는지는 아직 확정하지 않습니다. ITHC 요청 자체도 팬 속도 쓰기 기능으로 해석할 근거는 없습니다.

### 2.5 IOCTL 0x83102140 — SMTF (목적 미확인)

이것은 ITHC와 별개의 IOCTL 분기입니다. 4바이트 입력과 4바이트 출력 버퍼를 요구하며, ACPI 평가 요청에 전달하는 메서드 식별자는 리틀엔디언 바이트 기준 `SMTF`로 확인됩니다. 이 메서드의 기능적 의미와 입력값 정의는 현재 자료만으로 확인되지 않았습니다.

`LNBITSSvc.exe`는 `0x83102140`을 호출하는 코드 경로를 포함하지만, 이 사실만으로 해당 요청이 팬 제어 또는 온도 취득용이라고 단정하지 않습니다. 추가 AML 및 펌웨어 분석 전까지 미분류 ACPI 요청으로 취급합니다.

## 3. LITSSVC의 역할에 대한 정황

`LNBITSSvc.exe`에서 다음 문자열이 확인됩니다.

- `DYTC_CMD_SET`
- `Set Intelligent Cooling Mode`
- `cooling boost`
- `AcpiVpc`
- `ITHC GetTemp`

바이너리는 0x8310213C(DYTC) 및 0x83102140(SMTF ACPI 메서드) 호출 경로를 포함합니다. 또한 ITHC 관련 로그 문자열이 있지만, 서비스 바이너리에서 드라이버의 0x83102138 ITHC 분기를 직접 호출하는 연결은 아직 확인되지 않았습니다. ITS 서비스가 DYTC를 통한 열관리 모드 선택을 다룬다는 점은 코드로 확인되지만, 팬 PWM 레지스터를 직접 설정한다는 증거는 아닙니다.

Lenovo의 Intelligent Cooling 안내도 Quiet/Balanced/Performance 모드를 팬 동작과 성능을 함께 조정하는 열관리 프리셋으로 설명합니다. 프리셋 선택과 0~100% 수동 팬 제어는 구분해야 합니다.

## 4. SuperIO(spio.sys) 주의

`spio.sys` 문자열에는 다음과 같은 요청 이름이 있습니다.

- `IOCTL_SPIO_READPORTUCHAR/USHORT/ULONG`
- `IOCTL_SPIO_WRITEPORTUCHAR/USHORT/ULONG`
- `IOCTL_SPIO_READMEMUCHAR/USHORT/ULONG`
- `IOCTL_SPIO_WRITEMEMUCHAR/USHORT/ULONG`

즉 포트 및 메모리 영역에 대한 저수준 읽기/쓰기 경로를 포함합니다. 그러나 이 문자열만으로 ThinkBook 20VF의 EC 주소, 팬 PWM 주소 또는 쓰기 안전성을 알 수 없습니다. 현재 서비스 상태도 Stopped입니다. 확인되지 않은 주소에 쓰거나 시험 삼아 이 드라이버를 시작하지 않습니다.

## 5. Lenovo EC fan_mode 경로와 기존 원시값 재해석

Linux 커널의 `ideapad-laptop` 구현에서 다음 EC 명령이 확인됩니다.

- `VPCCMD_R_FAN = 0x2B`: 현재 fan-mode 값을 읽음
- `VPCCMD_W_FAN = 0x22`: fan-mode 값을 기록
- 읽기 기능은 `fan_mode_show()`에서 숫자 상태를 그대로 반환합니다.
- 쓰기 기능은 `fan_mode_store()`에서 상태값 0, 1, 2, 4를 허용하고 3은 거부합니다.
- 이 기능은 `VPCCMD_R_FAN` 읽기가 성공한 모델에만 노출됩니다.

업로드된 이 노트북의 `AcpiVpc.sys` IOCTL 분기를 정적으로 확인하면 `0x831020C4` 요청의 selector 14가 EC 명령 `0x2B`로 변환됩니다. `tools/probe_energydrv.py`가 사용하던 selector가 바로 14입니다. 따라서 앞서 이 실기기에서 읽힌 원시값 `0`은 RPM이나 PWM 비율이 아니라, Linux의 `VPCCMD_R_FAN`와 대응하는 **EC fan-mode/status 값 0**으로 해석하는 것이 타당합니다. 다만 공개 플러그인은 먼저 NORMAL 쓰기 명령을 전송한 뒤 반환값을 정상 기준값으로 저장합니다. 따라서 이 모델에서 쓰기 전 읽은 0을 무조건 NORMAL이라고 단정하지는 않습니다.

같은 `AcpiVpc.sys`의 `0x831020C0` 분기는 12바이트 입력을 받고 selector 6을 EC 명령 `0x22`로 매핑합니다. 공개 [FanControl Lenovo 플러그인](https://github.com/jiarandiana0307/FanControl.LenovoPlugin/blob/master/LenovoFanControlSensor.cs)은 이 IOCTL에 `[6, 1, mode]` 형태를 보내며 `mode=0`을 NORMAL, `mode=1`을 FAST로 정의합니다. 이 플러그인은 FAST를 약 8.98초 유지하고 NORMAL로 되돌리는 반복 루프를 사용합니다. 따라서 이 방식은 지속적인 임의 PWM 조정이 아니라 Lenovo EC의 불연속 fan-mode/boost 기능입니다.

Linux 커널의 구현도 `VPCCMD_W_FAN=0x22`를 fan_mode 쓰기 명령으로 정의하고, 숫자 상태 0, 1, 2, 4를 허용하며 3은 거부합니다. Linux 코드와 공개 플러그인 모두 각 숫자 상태가 모든 모델에서 어떤 실제 팬 회전 동작에 해당하는지는 공통 이름으로 정의하지 않습니다. 따라서 상태 2와 4의 의미를 임의로 추정하지 않습니다.

이는 ThinkBook 20VF에 불연속 fan_mode 인터페이스가 있을 가능성을 크게 높입니다. 그러나 Windows 쓰기 요청의 모델별 동작과 복구 절차는 아직 이 노트북에서 검증되지 않았습니다. 팬 관련 쓰기 IOCTL을 실기기에서 시험하기 전까지 읽기 전용 상태로 유지합니다. 특히 이 인터페이스는 0~100% 연속 PWM 제어가 아닙니다.

참고: [Linux ideapad-laptop fan_mode 구현](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/%2B/482deed9dfa065cf3f68372dadac857541c7d504/drivers/platform/x86/ideapad-laptop.c) — `VPCCMD_R_FAN/W_FAN`, `fan_mode_show/store`, `ideapad_check_features` 참조.



## 5.1 중요 정정: Linux fan_mode ABI와 기존 시험기 명칭

Linux 커널의 공식 ABI 문서는 `fan_mode` 값을 다음과 같이 명시합니다: `0=Super Silent Mode`, `1=Standard Mode`, `2=Dust Cleaning`, `4=Efficient Thermal Dissipation Mode`. 이 정의는 [Linux kernel ABI 문서](https://android.googlesource.com/kernel/common/+/dce5b0bdeec61bdbee56121ceb1d014151d5cab1/Documentation/ABI/testing/sysfs-platform-ideapad-laptop)에 기록돼 있습니다.

따라서 이전 테스트 스크립트가 공개 FanControl 플러그인의 내부 enum을 따라 `mode=0`을 NORMAL, `mode=1`을 FAST라고 표시한 것은 하드웨어 ABI의 실제 모드 명칭으로 사용하면 안 됩니다. 해당 플러그인은 먼저 0을 써서 기준값을 저장한 뒤 읽기값이 기준값과 다른지를 NORMAL/FAST로 분류합니다. 이는 공식 ABI 이름과 일치한다고 보장되지 않습니다.

이 ThinkBook에서 R_FAN은 시험 전부터 0이었고, mode 0 재전송 후에도 0이었습니다. mode 1을 13회 쓴 과거 시험도 R_FAN은 계속 0이었습니다. 그러므로 이 결과로는 모드 변경, 팬 RPM 변경, PWM 제어를 입증할 수 없습니다. 과거 스크립트의 NORMAL/FAST 명칭은 정정하며, 동일한 쓰기/펄스 시험은 반복하지 않습니다.

## 6. 과거 mode 0 쓰기 시험의 실기기 결과 (2026-12-07)

사용자가 과거 시험기에서 mode 0 쓰기를 실행했습니다.

- 사전 `R_FAN` 값: 0
- 전송: IOCTL `0x831020C0`, payload `[6, 1, 0]` (Linux ABI상 Super Silent)
- DeviceIoControl 결과: 성공
- 사후 `R_FAN` 값: 0
- 도구 출력: `PASS`

이 결과는 드라이버가 mode 0 쓰기 요청을 오류 없이 처리했고 EC 읽기값이 0으로 유지됐음을 보여 줍니다. 쓰기 전부터 값이 0이었으므로 모드 전환은 확인되지 않았으며, mode 0은 공식 ABI상 Super Silent입니다. 실제 팬 RPM 또는 물리적 회전 변화도 측정하지 않았습니다.

## 7. 과거 mode 1 반복 쓰기 시험기

`tools/test_fast_pulse.py`는 공개 플러그인의 FAST 후보값 1을 사용하되, 실행 시간과 쓰기 반복 횟수를 제한하고 항상 NORMAL 후보값 0으로 복귀를 시도하도록 구성했습니다.

- 실행 명령은 `--pulse-fast --confirm` 두 인수를 모두 요구합니다.
- 관리자 권한을 확인합니다.
- 쓰기 전 R_FAN 값이 0이 아니면 쓰지 않고 종료합니다.
- FAST 요청은 최대 1초 동안 50ms 간격으로 반복하며, R_FAN이 기준값에서 바뀌면 추가 FAST 요청을 멈춥니다.
- 상태 변화가 확인되면 최대 0.8초 추가 유지 후 복귀합니다.
- FAST 쓰기를 한 번이라도 시도한 뒤에는 정상 흐름, 예외, Ctrl+C 경로에서 `[6, 1, 0]` NORMAL 복귀를 시도하고 R_FAN을 재조회합니다.
- 복귀 확인 실패 시 테스트를 반복하지 말고 Lenovo Vantage/Windows 냉각 제어를 사용하도록 안내합니다.

사용자가 2026-12-07 실기기에서 과거 mode 1 반복 쓰기를 실행한 결과:
- 사전 R_FAN: 0
- mode 1 요청: 13회 전송
- 1초의 제한된 시험 중 R_FAN 상태 변화: 없음 (계속 0)
- NORMAL 복귀 요청: 성공
- 복귀 후 R_FAN: 0
- 도구 출력: `NORMAL restore verification: PASS`

이 시험은 mode 1 IOCTL 요청이 드라이버 오류 없이 처리됐지만, R_FAN 읽기값의 변화를 일으키지 않았음을 보여 줍니다. mode 1은 Linux ABI상 Standard이며 FAST라고 단정할 근거가 없습니다. EC가 실제 팬 회전 변화를 해당 상태값에 반영하지 않을 수 있으므로 물리적인 팬 반응이 없었다고 단정할 수 없습니다. 반대로 이 출력만으로 FAST 팬 전환이 성공했다고도 말할 수 없습니다. 같은 13회 반복 시험을 그대로 재실행하지 말고, 먼저 팬의 소음/풍량 반응 여부와 ACPI 테이블을 추가 확인합니다.

자동 복귀는 정상적인 Python 예외와 Ctrl+C 상황에서만 시도할 수 있으며 전원 차단이나 강제 프로세스 종료 시 보장되지 않습니다. 물리적인 RPM/PWM 제어를 제공하는 도구가 아니라 불연속 EC 팬 모드 후보를 짧게 확인하는 시험기입니다.

## 8. Windows W_FAN 쓰기 IOCTL의 입력 구조

실제 `AcpiVpc.sys` x64 디스어셈블리에서 `0x831020C0` 분기는 입력 버퍼 길이가 최소 12바이트인지 확인한 후 첫 DWORD의 selector를 비교합니다. selector 6은 내부 EC 명령 `0x22`로 매핑됩니다. 이후 입력 버퍼 offset +8의 첫 바이트를 EC 데이터로 전달합니다. 공개 Lenovo 플러그인이 사용하는 3-DWORD 구조 `[6, 1, mode]`와 일치합니다.

따라서 첫 시험은 공개 플러그인에서 NORMAL로 사용하는 mode 값 0을 단 한 번 보내고, 직후 `R_FAN` 상태를 재조회하는 방식으로 구성했습니다. `tools/test_fan_mode.py`는 다음 조건을 강제합니다.

- 기본 실행은 읽기 전용입니다.
- 쓰기는 `--set-normal --confirm`을 모두 지정해야 합니다.
- 쓰기 전 사전 상태가 이전 실기기 결과와 같은 0일 때만 실행합니다. 다른 값이면 쓰지 않고 중단합니다.
- 쓰기 버퍼는 정확히 12바이트 `[6, 1, 0]`입니다.
- 쓰기 후 `R_FAN`을 읽습니다. 값이 다르거나 읽기에 실패하면 사전값 0을 다시 요청하고 읽기 복구를 시도합니다.
- 이 첫 단계에는 FAST 값 1이나 상태 2/4를 보내는 코드가 없습니다.

이 도구는 2026-12-07 ThinkBook 실기기에서 실행됐습니다. 사용자가 보고한 결과는 사전값 0, IOCTL 성공, 사후값 0으로 `PASS`였습니다. 이는 명령 처리와 상태값 유지에 대한 증거일 뿐, 물리적인 팬 회전 변화나 PWM 제어를 입증하지 않습니다. 복구는 최선의 시도이며 시스템 강제 종료/전원 차단 상황까지 보장하지 않습니다.

## 9. 현재 결론

1. 이 노트북에서 ACPIVPC/EnergyDrv는 실제로 설치되어 동작하며, R_FAN 상태 조회 요청에 응답합니다.
2. DYTC QUERY와 GET이 성공했고, MMC/Quiet(11/3), MMC/Performance(11/2), STD/Balanced(0/15) 세 프로파일의 실기기 상태값을 확인했습니다.
3. Quiet→Performance→Quiet 전환이 성공했고, Quiet에서 DYTC RESET을 호출한 뒤 STD/Balanced(0/15)가 반환됐으며, Quiet 복귀도 확인됐습니다.
4. NORMAL 후보 W_FAN 요청 `[6, 1, 0]`은 실기기에서 성공 응답을 반환했고 R_FAN 값은 0으로 유지됐습니다. 실제 회전 변화가 있었는지는 입증되지 않았습니다.
5. 과거 mode 1 반복 쓰기 시험 13회 후에도 R_FAN은 0으로 유지됐고, mode 0 복귀 후에도 0으로 확인됐습니다. 팬의 물리적 반응 여부는 별도로 관찰되지 않았습니다.
6. Lenovo ITS 서비스에는 DYTC 모드 설정 및 SMTF ACPI 요청 코드가 들어 있습니다. ACPIVPC에는 별도로 ITHC 요청 분기가 있지만, 서비스의 호출 여부는 아직 확인되지 않았습니다.
7. DYTC는 Quiet/Balanced/Performance 열관리 프로파일을 설정하지만 직접적인 0~100% PWM 명령으로 확인된 것이 아닙니다. EC fan_mode 역시 불연속 모드 인터페이스입니다.
8. SuperIO는 저수준 I/O 쓰기 기능을 포함하지만, 현재 팬 제어에 사용할 수 있다는 근거가 없습니다.

## 10. DYTC Performance 전환 실기기 결과 (2026-12-07)

사용자가 `tools/test_dytc_performance.py --test-performance --confirm`을 실행했습니다.

- 사전 GET: `0x08003B01` → function 11 (MMC), mode 3 (Quiet)
- Performance SET 요청: `0x0012B001`
- SET 이후 GET: `0x08002B01` → function 11 (MMC), mode 2 (Performance)
- Quiet 복귀 요청: `0x0013B001`
- 복귀 이후 GET: `0x08003B01` → function 11 (MMC), mode 3 (Quiet)
- 복귀 검증: PASS

이것은 ThinkBook 20VF / FACN33WW V1.16에서 Windows `EnergyDrv`를 통해 DYTC 열관리 프로파일이 실제로 변경되고 원래 상태로 복귀했음을 확인한 결과입니다. DYTC GET 응답이 SET 이후 실제 모드 필드를 변경했으므로, 단순 IOCTL 수락만 확인된 것은 아닙니다.

다만 이 로그는 팬 RPM, PWM duty 또는 팬의 물리적 소음/풍량 변화를 측정하지 않았습니다. 확정된 기능은 Quiet/Performance 열관리 프로파일 전환이며, 수동 팬 속도 제어는 아닙니다.

## 11. DYTC Balanced 기본 모드 시험기와 실기기 결과 (2026-12-07)

DYTC GET에서 MMC/Quiet(11/3)가 확인된 상태에서 Linux upstream `dytc_profile_set`은 Balanced 요청에 `DYTC_CMD_RESET = 0x1FF`를 사용합니다. 이 명령을 20VF 실기기에서 확인하기 위해 `tools/test_dytc_balanced.py`를 추가했습니다.

사용자가 실행한 결과:
- 사전 GET: `0x08003B01` → MMC / Quiet (11 / 3)
- DYTC RESET: `0x000001FF`
- RESET 후 GET: `0x0001F001` → STD / Balanced (0 / 15)
- Quiet 복귀 SET: `0x0013B001`
- 복귀 후 GET: `0x08013B01` → MMC / Quiet (11 / 3)
- Quiet 복귀 검증: PASS

첫 검사기는 Balanced를 MMC(11)/mode 15로 잘못 가정하여 “Balanced profile was not confirmed”를 출력했습니다. 그러나 upstream Linux 정의는 function STD=0, mode BALANCE=0xF(15)이며 RESET 후 반환값 `0x0001F001`은 이 정의와 정확히 일치합니다. 따라서 **Balanced 전환은 성공한 것으로 판독하며 Quiet 복귀도 확인됐습니다.**

수정된 검사기는 STD(0)/Balanced(15)를 정상 결과로 판정합니다. 실행은 `py -3 tools/test_dytc_balanced.py --test-balanced --confirm`이며, 사전 상태가 MMC/Quiet(11/3)가 아니면 쓰지 않습니다. 시험은 기본 10초, 1~20초 관찰 후 이미 검증된 MMC/Quiet 명령으로 복구합니다. 이 기능은 열관리 프로파일 전환이지 팬 PWM/RPM 조절은 아닙니다.

## 12. GUI 통합 상태

2026-12-07 `fan_control.py`의 기존 WMI 기반 RPM 슬라이더를 제거하고, 실기기에서 검증된 DYTC Quiet/Performance/Balanced 프로파일 GUI로 교체했습니다.

- 시작 시 DYTC QUERY/GET으로 기능 활성화, revision 및 현재 function/mode를 조회합니다.
- MMC(11)/Quiet(3), MMC(11)/Performance(2), STD(0)/Balanced(15)의 검증된 조합만 정상 프로파일로 인식합니다.
- 관리자 권한이 없으면 읽기 전용으로 표시합니다.
- Quiet/Performance 선택은 각 MMC SET 명령, Balanced 선택은 DYTC RESET(0x1FF)을 사용하고 GET으로 결과를 검증합니다.
- 설정 오류 또는 사후 상태 불일치가 있으면 직전의 검증된 프로파일로 복귀를 시도합니다.
- 앱을 닫을 때 자동으로 프로파일을 덮어쓰지 않습니다. 현재 선택된 열관리 프로파일은 유지됩니다.

GUI는 팬 RPM 또는 PWM 듀티를 측정·설정하지 않습니다. 테스트 파일도 이전 RPM 슬라이더 매핑 테스트를 제거하고, 실기기에서 관찰된 DYTC raw 상태 및 명령 상수 검증으로 바꿨습니다. Windows GitHub Actions workflow의 첫 실행(`034b723f`)에서 Python 소스 `compileall`과 `unittest` 단계가 모두 성공했습니다. 이는 Windows CI 환경에서의 컴파일 및 단위 테스트 통과를 뜻하며, 실기기에서의 별도 검증을 대체하지 않습니다.

## 13. Linux upstream 구현과 추가 검증 경로

현재 upstream Linux `ideapad-laptop.c`는 초기화 중 `read_ec_data(handle, VPCCMD_R_FAN, &val)` 호출이 성공하면 `priv->features.fan_mode = true`로 표시하고 sysfs `fan_mode` 속성을 노출합니다. 이 ThinkBook Windows 진단에서는 대응되는 `R_FAN` 읽기가 성공하므로 Linux 드라이버가 같은 EC 프로토콜을 사용할 수 있을 가능성이 있습니다. 다만 실제 ThinkBook 20VF의 Linux 부팅 및 sysfs 노출 여부는 아직 시험하지 않았습니다.

같은 upstream 드라이버의 DYTC 프로파일 설정은 현재 function이 MMC인 경우 다음 명령을 사용합니다.

- Performance: `DYTC_SET_COMMAND(MMC=11, mode=2, on=1) = 0x0012B001`
- Quiet: `DYTC_SET_COMMAND(MMC=11, mode=3, on=1) = 0x0013B001`
- Balanced: `DYTC_CMD_RESET = 0x000001FF`

사용자 실기기 GET은 MMC/Quiet(11/3)를 반환했습니다. `tools/test_dytc_performance.py`는 해당 상태에서 Performance를 설정하고 원래 Quiet으로 복구하도록 했으며, 2026-12-07 실기기 시험에서 GET 상태가 Quiet→Performance→Quiet으로 바뀌는 것을 확인했습니다. 이 시험은 PWM 또는 RPM 설정이 아니라 Lenovo DYTC 열관리 프로파일을 통한 자동 냉각 동작 확인입니다.

upstream 소스는 ThinkBook 2024년 이후 일부 모델에서 EC를 지나치게 자주 폴링하면 EC 상태기계가 깨져 강제 종료가 발생할 수 있다고 경고합니다. 사용자 20VF는 2020 세대 모델이므로 해당 경고의 예시 세대와는 다르지만, 반복적인 고빈도 EC 요청을 피하고 필요한 경우에만 짧게 검사합니다.

참고: [upstream ideapad-laptop.c](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/ideapad-laptop.c) — `ideapad_check_features`, `fan_mode_show/store`, `dytc_profile_set`, EC polling 주의 주석.

## 14. 다음 조사

다음 단계는 (1) Quiet/Performance/Balanced 각 프로파일의 실제 팬 소음/풍량 및 온도 반응을 관찰하고, (2) Ubuntu Live USB에서 DSDT 및 모든 SSDT를 확보해 이 모델의 실제 fan-mode ACPI/EC 메서드를 확인하는 것입니다. 같은 FAST 반복 시험을 다시 수행하거나 상태 2/4를 임의로 쓰지 않습니다. 최신 Linux Lenovo 드라이버는 R_FAN(0x2B) 읽기가 성공하면 fan_mode 기능을 노출하지만, 이 기능이 노출된다는 사실은 W_FAN 쓰기가 펌웨어에서 실질적인 동작을 한다는 보증이 아닙니다.

가장 중요한 미확인 자료는 Windows에서 빠진 DSDT와 중복 SSDT의 전체 목록입니다. Ubuntu Live USB에서 노트북을 직접 부팅해 `tools/dump_linux_acpi.sh`로 전체 AML을 수집해야 합니다. ACPI AML에 팬 장치, EC operation region, 팬 제어 메서드 또는 열영역이 나타나는지 확인한 뒤에만 추가 백엔드 구현을 판단합니다.

실제 팬 제어 기능을 확인하기 전까지 GUI에 PWM 슬라이더나 0~100% 목표를 표시하지 않습니다. 현재 GUI는 검증된 Quiet/Balanced/Performance 열관리 프로파일만 제공합니다.

## 참고 자료

- [Lenovo ThinkBook 14 G2 ARE 지원 페이지](https://pcsupport.lenovo.com/us/en/products/laptops-and-netbooks/thinkbook-series/thinkbook-14-g2-are/20vf/downloads)
- [Lenovo Intelligent Cooling 기능 안내](https://download.lenovo.com/pccbbs/mobiles_pdf/tp_how_to_use_lenovo_intelligent_cooling_feature.pdf)
- [Linux kernel Lenovo DYTC / 플랫폼 프로파일 코드](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/ideapad-laptop.c)
- [공개 EnergyDrv 팬 제어 구현](https://github.com/jiarandiana0307/FanControl.LenovoPlugin)
