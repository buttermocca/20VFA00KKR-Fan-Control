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

- 드라이버는 12바이트 입력을 요구하며 selector 6을 EC 명령 `0x22`(W_FAN)로 매핑합니다.
- 공개된 Lenovo 팬 유틸리티는 이 IOCTL에 `[6, 1, mode]` 형태를 전달합니다. 다만 해당 프로젝트의 NORMAL/FAST 명칭은 Linux ABI의 공식 fan_mode 상태 이름과 다릅니다.
- 이 IOCTL은 불연속 fan_mode 값 쓰기이며, 지속적인 임의 PWM 퍼센트 또는 목표 RPM 설정 인터페이스로 확인된 것이 아닙니다.
- 20VF 실기기에서 과거 mode 0 및 mode 1 쓰기 요청을 시험했지만, R_FAN 상태는 계속 0이었고 실제 팬 RPM 변화는 측정하지 않았습니다. 따라서 실기기 동작은 검증되지 않았습니다.
- 오해를 유발한 과거 쓰기 시험 도구는 저장소에서 제거했으며, 추가 쓰기 시험은 진행하지 않습니다.

### 2.3 IOCTL 0x8310213C — DYTC

정적 디스어셈블리에서 이 분기는 4바이트 입력값을 받아 내부 헬퍼를 호출합니다. 헬퍼가 Windows ACPI 평가 요청(`IOCTL_ACPI_EVAL_METHOD`)에 `DYTC` 메서드 이름과 전달받은 정수 인수를 넣는 것이 확인됩니다.

따라서 이 요청은 팬 듀티를 직접 쓰는 PWM 인터페이스가 아니라 Lenovo DYTC(Dynamic Thermal Control) ACPI 경로입니다. Linux 커널의 Lenovo 플랫폼 프로파일 구현은 DYTC 명령 0을 기능/리비전 조회, 1을 설정, 2를 현재 function/mode 조회, 0x1FF를 기본값 복원으로 정의합니다. QUERY 응답의 bit 8은 활성화 여부, bits 16–27은 subrevision, bits 28–31은 revision입니다. QUERY 응답의 나머지 하위 비트에 대해서는 이 구현이 별도 의미를 정의하지 않습니다. 실제 20VF에서 어떤 프로파일 값이 유효한지는 별도 펌웨어 검증이 필요합니다.

사용자 실기기 QUERY 결과는 `0x50000101`입니다. 정의된 필드만 해석하면 DYTC 활성화(bit 8=1), revision 5(bits 28–31), subrevision 0(bits 16–27)입니다. revision 5는 Linux 드라이버가 플랫폼 프로파일 초기화를 허용하는 최소 버전 조건(5 이상)을 만족합니다. 하위 바이트 `0x01`은 해당 Linux 정의에서 별도 의미가 부여되지 않으므로 현재 해석하지 않습니다. 이것은 팬 속도나 PWM 값이 아닙니다.

### 2.4 IOCTL 0x83102138 — GSBI

이 분기는 4바이트 입력과 최소 0x53바이트 출력 버퍼를 요구합니다. 드라이버의 ACPI 평가 인자 생성 코드에서 메서드 이름 `GSBI`가 확인됩니다. 현재 분석 자료만으로 이 메서드의 전체 반환 구조와 팬 제어 관련성을 해석하지 않습니다.

### 2.5 IOCTL 0x83102140 — ITHC

이 분기는 4바이트 입력과 4바이트 출력 버퍼를 요구하며, ACPI 평가 메서드 이름 `ITHC`를 전달합니다. `LNBITSSvc.exe`에는 `ITHC DeviceIoControl input/output`, `ITHC Method error`, `CB ITHC GetTemp error` 문자열이 있어 Lenovo ITS 서비스의 온도 취득 경로와 관련될 가능성이 큽니다. 다만 현재 자료만으로 반환값의 단위·센서 매핑이나 팬 제어와의 연결은 확정하지 않습니다.

이 두 IOCTL은 이름과 구조를 확인한 것일 뿐, 팬 목표 RPM/PWM을 쓰는 경로로 검증된 것은 아닙니다.

## 3. LITSSVC의 역할에 대한 정황

`LNBITSSvc.exe`에서 다음 문자열이 확인됩니다.

- `DYTC_CMD_SET`
- `Set Intelligent Cooling Mode`
- `cooling boost`
- `AcpiVpc`
- `ITHC GetTemp`

바이너리에는 0x8310213C(DYTC) 및 0x83102140(ITHC ACPI 메서드) 호출 경로와 ITHC 온도 취득 관련 문자열이 확인됩니다. 별도로 0x83102138은 GSBI ACPI 요청입니다. ITS 서비스가 DYTC로 열관리 모드를 선택하고 ITHC 경로를 사용한다는 정황은 있지만, 이 코드들에서 팬 PWM/목표 RPM을 직접 설정한다는 증거는 확인되지 않았습니다.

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

같은 `AcpiVpc.sys`의 `0x831020C0` 분기는 12바이트 입력을 받고 selector 6을 EC 명령 `0x22`로 매핑합니다. 공개 [FanControl Lenovo 플러그인](https://github.com/jiarandiana0307/FanControl.LenovoPlugin/blob/master/LenovoFanControlSensor.cs)은 이 IOCTL에 `[6, 1, mode]` 형태를 보냅니다. 다만 이 플러그인의 `NORMAL/FAST` 명칭은 자체 기준값 분류이며 Linux 커널 ABI의 공식 모드 명칭과 다릅니다. 공식 ABI는 mode 0=Super Silent, 1=Standard, 2=Dust Cleaning, 4=Efficient Thermal Dissipation으로 정의합니다. 따라서 플러그인의 enum 이름을 이 20VF EC 상태의 실측 동작으로 간주하면 안 됩니다.

이는 ThinkBook 20VF의 EnergyDrv에 불연속 EC fan_mode 쓰기 경로가 존재한다는 정적 증거입니다. 그러나 실기기 시험은 R_FAN 값 0이 이미 읽힌 상태에서 mode 0을 재전송했고, mode 1을 13회 전송해도 R_FAN이 바뀌지 않았습니다. 팬 RPM도 계측하지 않았으므로 이 모델에서 어느 모드가 어떤 팬 동작을 내는지 검증되지 않았습니다. 이 경로는 0~100% 연속 PWM/목표 RPM 설정이 아닙니다.

참고: [Linux ideapad-laptop fan_mode 구현](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/%2B/482deed9dfa065cf3f68372dadac857541c7d504/drivers/platform/x86/ideapad-laptop.c) — `VPCCMD_R_FAN/W_FAN`, `fan_mode_show/store`, `ideapad_check_features` 참조.



## 5.1 중요 정정: Linux fan_mode ABI와 기존 시험기 명칭

Linux 커널의 공식 ABI 문서는 `fan_mode` 값을 다음과 같이 명시합니다: `0=Super Silent Mode`, `1=Standard Mode`, `2=Dust Cleaning`, `4=Efficient Thermal Dissipation Mode`. 이 정의는 [Linux kernel ABI 문서](https://android.googlesource.com/kernel/common/+/dce5b0bdeec61bdbee56121ceb1d014151d5cab1/Documentation/ABI/testing/sysfs-platform-ideapad-laptop)에 기록돼 있습니다.

따라서 이전 테스트 스크립트가 공개 FanControl 플러그인의 내부 enum을 따라 `mode=0`을 NORMAL, `mode=1`을 FAST라고 표시한 것은 하드웨어 ABI의 실제 모드 명칭으로 사용하면 안 됩니다. 해당 플러그인은 먼저 0을 써서 기준값을 저장한 뒤 읽기값이 기준값과 다른지를 NORMAL/FAST로 분류합니다. 이는 공식 ABI 이름과 일치한다고 보장되지 않습니다.

이 ThinkBook에서 R_FAN은 시험 전부터 0이었고, mode 0 재전송 후에도 0이었습니다. mode 1을 13회 쓴 과거 시험도 R_FAN은 계속 0이었습니다. 그러므로 이 결과로는 모드 변경, 팬 RPM 변경, PWM 제어를 입증할 수 없습니다. 과거 스크립트의 NORMAL/FAST 명칭은 정정하며, 동일한 쓰기/펄스 시험은 반복하지 않습니다.

## 6. 과거 mode 0 쓰기 시험의 실기기 결과 (2026-12-07)

사용자가 당시의 제한 시험에서 mode 0 쓰기를 실행했습니다.

- 사전 `R_FAN` 값: 0
- 전송: IOCTL `0x831020C0`, payload `[6, 1, 0]` (Linux ABI상 Super Silent)
- DeviceIoControl 결과: 성공
- 사후 `R_FAN` 값: 0
- 과거 시험기의 출력: `PASS` (드라이버 요청/읽기값 일치만 판정)

이 결과는 드라이버가 mode 0 쓰기 요청을 오류 없이 처리했고 EC 읽기값이 0으로 유지됐음을 보여 줍니다. 쓰기 전부터 값이 0이었으므로 모드 전환은 확인되지 않았으며, mode 0은 공식 ABI상 Super Silent입니다. 실제 팬 RPM 또는 물리적 회전 변화도 측정하지 않았습니다.

## 7. 과거 mode 1 제한 쓰기 시험 결과

과거 시험에서는 mode 1을 1초 이내에 13회 전송했습니다. 사전 R_FAN은 0이었고, 시험 중에도 값은 0으로 유지됐습니다. 마지막에 mode 0을 다시 전송하고 R_FAN=0을 확인했지만, 이 복귀는 읽기값 일치 확인일 뿐 팬 RPM 또는 물리적인 회전 상태를 입증하지 않습니다.

mode 1은 공식 ABI상 Standard이며 공개 플러그인의 FAST enum과 같은 의미라고 볼 근거가 없습니다. 이 시험의 물리적 팬 반응은 기록되지 않았습니다. 과거 쓰기 시험기는 명칭 오류와 검증 한계 때문에 저장소에서 제거했으며, 동일한 쓰기 시험을 반복하지 않습니다.

## 8. W_FAN IOCTL 구조에 대한 정적 분석

실제 `AcpiVpc.sys` x64 디스어셈블리에서 `0x831020C0` 분기는 입력 버퍼 길이 12바이트를 확인하고 첫 DWORD의 selector 6을 내부 EC 명령 `0x22`로 매핑합니다. 입력 버퍼 offset +8의 첫 바이트가 EC 데이터 값으로 전달됩니다. 공개 플러그인의 3-DWORD `[6, 1, mode]` 구조와 일치합니다.

이것은 드라이버에 불연속 `fan_mode` 쓰기 기능이 있다는 뜻이지, 20VF 펌웨어가 모든 상태값을 실제로 구현했다거나 RPM/PWM 목표치를 지원한다는 뜻은 아닙니다. 과거 실기기 mode 0/1 시험은 모드 전환과 물리적인 팬 반응을 확인하지 못했으므로, 이 저장소는 추가 W_FAN 쓰기 절차를 제공하지 않습니다.

## 9. 현재 결론

1. 이 노트북에서 ACPIVPC/EnergyDrv는 실제로 설치되어 동작하며, R_FAN 상태 조회 요청에 응답합니다.
2. DYTC QUERY와 GET이 성공했고, MMC/Quiet(11/3), MMC/Performance(11/2), STD/Balanced(0/15) 세 프로파일의 실기기 상태값을 확인했습니다.
3. Quiet→Performance→Quiet 전환이 성공했고, Quiet에서 DYTC RESET을 호출한 뒤 STD/Balanced(0/15)가 반환됐으며, Quiet 복귀도 확인됐습니다.
4. 과거 W_FAN mode 0 요청은 사전 R_FAN=0인 상태에서 전송됐고, 사후에도 0이었습니다. 따라서 모드 전환이나 실제 팬 회전 변화는 입증되지 않았습니다.
5. 과거 mode 1 반복 쓰기 시험 13회 후에도 R_FAN은 0으로 유지됐고, mode 0 복귀 후에도 0으로 확인됐습니다. 팬의 물리적 반응 여부는 별도로 관찰되지 않았습니다.
6. Lenovo ITS 서비스에는 DYTC 및 ITHC 호출 경로와 ITHC 온도 취득 관련 문자열이 확인됩니다. ACPIVPC에는 GSBI와 ITHC 요청 분기가 별도로 존재하지만, 이것들이 팬 RPM/PWM을 설정한다는 증거는 없습니다.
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

다음 단계는 Windows API에서 빠진 DSDT 및 중복 SSDT 전체를 Ubuntu Live USB에서 확보한 뒤, 이 모델에 직접 팬 목표값 또는 PWM을 설정하는 ACPI 메서드가 있는지 정적으로 분석하는 것입니다. 추가 W_FAN 쓰기나 상태 2/4 임의 입력은 수행하지 않습니다.

가장 중요한 미확인 자료는 Windows에서 빠진 DSDT와 중복 SSDT의 전체 목록입니다. Ubuntu Live USB에서 노트북을 직접 부팅해 `tools/dump_linux_acpi.sh`로 전체 AML을 수집해야 합니다. ACPI AML에 팬 장치, EC operation region, 팬 제어 메서드 또는 열영역이 나타나는지 확인한 뒤에만 추가 백엔드 구현을 판단합니다.

현재 `fan_control.py`는 Quiet/Balanced/Performance DYTC 프로파일 전환기일 뿐, 사용자가 처음 요청한 수동 팬 속도 조절 프로그램이 아닙니다. GUI가 PWM/RPM 슬라이더를 제공한다고 표시하거나 Lenovo Vantage의 대체품이라고 설명하지 않습니다. 직접 팬 목표값 인터페이스가 AML에서 확인되고 실기기에서 안전하게 검증되기 전에는 0~100% 수동 제어를 구현했다고 주장하지 않습니다.

## 참고 자료

- [Lenovo ThinkBook 14 G2 ARE 지원 페이지](https://pcsupport.lenovo.com/us/en/products/laptops-and-netbooks/thinkbook-series/thinkbook-14-g2-are/20vf/downloads)
- [Lenovo Intelligent Cooling 기능 안내](https://download.lenovo.com/pccbbs/mobiles_pdf/tp_how_to_use_lenovo_intelligent_cooling_feature.pdf)
- [Linux kernel Lenovo DYTC / 플랫폼 프로파일 코드](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/ideapad-laptop.c)
- [공개 EnergyDrv 팬 제어 구현](https://github.com/jiarandiana0307/FanControl.LenovoPlugin)


## 15. 전체 ACPI 덤프 분석: FANG / FANW 발견 (2026-12-07)

사용자가 Windows 레지스트리 기반 추출 스크립트로 제공한 전체 ACPI ZIP을 분석했습니다. 포함된 AML 테이블은 DSDT 1개와 SSDT 21개이며 MANIFEST의 크기/체크섬을 확인했습니다.

DSDT의 `\_SB.PCI0.LPC0.EC0`(PNP0C09 EC 장치) 안에서 다음 메서드가 확인됩니다.

```asl
Mutex (FAMX, 0)
Method (FANG, 1, NotSerialized)
{
    Acquire (FAMX, 0xFFFF)
    Store (Arg0, ERIB)
    Store (ERBD, Local0)
    Release (FAMX)
    Return (Local0)
}
Method (FANW, 2, NotSerialized)
{
    Acquire (FAMX, 0xFFFF)
    Store (Arg0, ERIB)
    Store (Arg1, ERBD)
    Release (FAMX)
    Return (Arg1)
}
```

AML Field 정의상 `ERIB`는 `ECMM` SystemMemory 영역의 offset 0x5D에 놓인 16-bit 인덱스 필드이고, `ERBD`는 `ERAM` EmbeddedControl 영역의 offset 0x5F에 놓인 8-bit 데이터 필드입니다. 따라서 메서드 동작은 다음과 같습니다.

- `FANG(index)`: 인덱스를 설정한 뒤 해당 EC 인덱스의 1바이트 데이터를 읽어 반환
- `FANW(index, value)`: 인덱스를 설정한 뒤 해당 EC 인덱스에 1바이트 값을 기록

이것은 단순한 DYTC 열관리 프로파일과 별개로, ACPI를 통해 EC의 인덱스 데이터에 접근하는 직접 경로입니다. 다만 이 메서드가 존재한다는 사실만으로 특정 인덱스가 팬 PWM 또는 RPM이라고 확정할 수는 없습니다.

### 15.1 공개 구현과의 유사성

Linux upstream `thinkpad_acpi.c`의 ThinkPad Edge E531 경로도 동일한 `FANG` / `FANW` 메서드 명칭을 사용합니다. 해당 드라이버 주석과 구현에서는 `FANG(0x8100)`을 제어 모드, `FANG(0x8102)`를 팬 속도 백분율(0~100), `FANW(0x8106, 0x45)` 및 `FANW(0x8100, 0xFF)`를 수동 제어 진입, `FANW(0x8102, percentage)`를 목표 속도 설정으로 사용합니다. 자동 모드 복귀는 `FANW(0x8106, 0x05)` 및 `FANW(0x8100, 0x00)` 순서입니다.

참고:
- [Linux upstream thinkpad_acpi.c: FANG/FANW 설명 및 FANG 읽기](https://code.googlesource.com/linux/torvalds/linux/+/8bfab832ad6905ba70e69bad87a78f6d90cce64a/drivers/platform/x86/lenovo/thinkpad_acpi.c)
- [Linux upstream thinkpad_acpi.c: FANW 수동/자동 제어](https://code.googlesource.com/linux/torvalds/linux/+/8bfab832ad6905ba70e69bad87a78f6d90cce64a/drivers/platform/x86/lenovo/thinkpad_acpi.c)
- [E531 지원 패치 설명](https://lkml.iu.edu/2408.1/06685.html)

중요 제한: 이 Linux 코드는 ThinkPad Edge E531에서 시험된 구현입니다. ThinkBook 14 G2 ARE / 20VF에서 동일한 EC 주소 매핑 및 쓰기 값이 실제로 작동한다는 뜻은 아닙니다. 이 프로젝트에서는 0x8100/0x8102/0x8106 값을 아직 실기기에 전송하지 않았으며, FANW 쓰기는 보류합니다.

### 15.2 Windows에서 안전하게 읽는 경로

Windows 공식 ACPI 인터페이스는 `IOCTL_ACPI_EVAL_METHOD_EX`를 통해 하위 장치의 ACPI 메서드를 평가할 수 있지만, Microsoft 문서상 호출 주체는 WDM/KMDF 드라이버 또는 Windows 8 이후 UMDF 사용자 모드 드라이버입니다. 일반 PowerShell 스크립트나 평범한 Win32 프로그램에서 이 IOCTL을 임의의 장치 핸들에 직접 보내는 방법으로 문서화되어 있지 않습니다.

따라서 다음 단계는 EC PNP0C09 장치의 실제 Windows 드라이버/장치 인스턴스를 확인하고, FANW 쓰기 없이 `FANG(0x8100)`, `FANG(0x8102)`, `FANG(0x8106)`만 호출해 값을 읽는 합법적인 ACPI 평가 경로를 마련하는 것입니다. 읽기 결과가 E531 프로토콜과 일치하는지 검증하기 전까지 수동 쓰기 버튼이나 RPM 슬라이더를 만들지 않습니다.

참고: [Microsoft: Evaluating ACPI Control Methods Synchronously](https://learn.microsoft.com/en-us/windows-hardware/drivers/acpi/evaluating-acpi-control-methods-synchronously), [IOCTL_ACPI_EVAL_METHOD_EX](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/acpiioct/ni-acpiioct-ioctl_acpi_eval_method_ex).



## 16. Windows PnP 장치 스택 확인 결과 (2026-12-07)

사용자가 실행한 `pnputil /enum-devices` 결과:

### EC0: `ACPI\\PNP0C09\\4&2cc38e7b&0`

- 상태: Started / ProblemCode 0
- 장치 PDO 이름: `\\Device\\00000048`
- 드라이버 스택: `\\Driver\\ACPI`
- BIOS 장치 이름: `\\_SB.PCI0.LPC0.EC0`
- 자식: `ACPI\\VPC2004\\0`, `ACPI\\IDEA2004\\5&34fdda09&0`

### VPC0: `ACPI\\VPC2004\\0`

- 상태: Started / ProblemCode 0
- 서비스: `ACPIVPC`
- 드라이버: Lenovo `AcpiVpc.sys` 15.11.30.14, INF `oem130.inf`
- 장치 PDO 이름: `\\Device\\0000004c`
- 드라이버 스택: `\\Driver\\ACPIVPC` → `\\Driver\\ACPI`
- BIOS 장치 이름: `\\_SB.PCI0.LPC0.EC0.VPC0`
- `pnputil /interfaces` 결과에 별도 device-interface 항목은 표시되지 않았습니다. ACPIVPC가 제공하는 `\\.\\EnergyDrv` symbolic link는 별도 드라이버 생성 장치 경로이므로 이 출력과 구별합니다.

### ITSD: `ACPI\\IDEA2004\\5&34fdda09&0`

- 상태: Stopped / ProblemCode 0
- 드라이버: Lenovo Notebook ITS 4.1.21.18, INF `oem24.inf`
- BIOS 장치 이름: `\\_SB.PCI0.LPC0.EC0.ITSD`
- 장치 스택에는 ACPI만 표시됩니다. 이 PnP 상태는 이전에 조회한 Win32 서비스 `LITSSVC`의 서비스 실행 상태와 별개로 해석해야 합니다.

### FANG 평가 경로에 대한 의미

DSDT에서 `FANG` / `FANW`는 `\\_SB.PCI0.LPC0.EC0` 장치의 메서드입니다. 즉 EC0의 immediate child control methods입니다. 반면 Lenovo `ACPIVPC` function driver는 child device `VPC0`의 stack에 연결되어 있습니다. Microsoft ACPI 문서상 `IOCTL_ACPI_EVAL_METHOD`는 요청을 보낸 PDO의 immediate child method를 평가하며, `IOCTL_ACPI_EVAL_METHOD_EX`는 그 PDO의 descendant child method를 평가합니다. VPC0 PDO에서 EC0의 sibling method인 FANG을 호출할 수 있다고 가정해서는 안 됩니다.

따라서 정합한 Windows 구현 경로는 EC0 / PNP0C09 stack에 한정된 UMDF 2 또는 KMDF device-specific upper filter를 두고, 그 필터가 자신의 다음 ACPI stack target으로 `IOCTL_ACPI_EVAL_METHOD`를 보내는 방식입니다. 사용자 모드 GUI는 해당 필터의 전용 device interface로 읽기 전용 FANG 요청을 보내도록 구성할 수 있습니다. UMDF 필터는 기존 장치 스택의 I/O를 적절히 pass-through 해야 하므로, 설치 패키지와 rollback 절차 없이 EC0 필터를 먼저 설치하지 않습니다.

참고:
- [Microsoft: Evaluating ACPI Control Methods Synchronously](https://learn.microsoft.com/en-us/windows-hardware/drivers/acpi/evaluating-acpi-control-methods-synchronously)
- [Microsoft: Installing a UMDF Filter Driver](https://learn.microsoft.com/en-us/windows-hardware/drivers/wdf/installing-a-umdf-filter-driver)
- [Microsoft: Device Stacks for an ACPI Device](https://learn.microsoft.com/en-us/windows-hardware/drivers/acpi/device-stacks-for-an-acpi-device)

현재 단계에서는 추가 EC 쓰기, ACPI override, filter driver 설치를 수행하지 않았습니다. 먼저 WDK 기반 읽기 전용 FANG probe/driver package를 별도로 준비하고, 테스트 서명·Secure Boot 상태와 복구 경로를 검토한 후에만 EC0 stack에 연결하는 것이 안전합니다.
