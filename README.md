# ThinkBook 14 G2 ARE Fan Control

Windows 11용 단일 팬 수동 속도 제어 GUI입니다. 대상 기기는 Lenovo ThinkBook 14 G2 ARE, Machine Type 20VF (예: 20VFA00KKR)입니다.

## 현재 확인된 기기 상태 (20VF / FACN33WW V1.16)

사용자가 Windows 11에서 실행한 최초 진단 결과, root\\WMI에는 `LENOVO_UTILITY_DATA` 및 `LENOVO_UTILITY_EVENT`만 Lenovo 관련 클래스로 확인되었고, 이 프로젝트의 최초 프로토타입이 기대한 `LENOVO_OTHER_METHOD`, `LENOVO_CAPABILITY_DATA_00`, `LENOVO_FAN_TEST_DATA`는 존재하지 않았습니다. 따라서 그 WMI 백엔드는 이 펌웨어에서 작동하지 않으며 팬 쓰기 기능은 검증되지 않았습니다.

`LENOVO_UTILITY_DATA`는 Lenovo Utility 키/기능 인터페이스로 보이며, 팬 제어 명령이라는 증거가 없습니다. 해당 클래스의 `SetFeature` / `SetFeatureEx`에 추측한 값을 전달하지 마십시오. 이 저장소는 확인되지 않은 EC 주소나 WMI 명령을 임의로 호출하지 않습니다.

다음 조사 단계는 이 모델의 실제 DSDT/SSDT ACPI 메서드와 설치된 Lenovo 열관리 드라이버를 읽기 전용으로 확인하는 것입니다. 진단 스크립트가 확장되었으며 ACPI 테이블 추출 도구도 추가했습니다.

## 기능

- Lenovo WMI의 팬 목표 RPM 제어 기능을 런타임에 탐지합니다.
- 실제 펌웨어가 제공하는 Fan 1의 최소/최대 RPM 범위를 읽습니다.
- 0%는 팬 정지가 아니라 **BIOS/EC 자동 제어(목표 RPM 0)** 입니다.
- 1~100%는 확인된 최소~최대 RPM 사이의 목표 RPM으로 환산합니다.
- 현재 팬 RPM을 주기적으로 표시합니다.
- 정상 종료 시 자동 제어로 복귀합니다.
- 별도 감시 프로세스가 앱 종료/비정상 종료를 감지하면 자동 제어 복원을 시도합니다.

## 중요한 하드웨어 제한

이 앱은 임의의 EC 주소나 미확인 WMI 명령을 쓰지 않습니다. 다음 조건을 모두 확인해야 수동 조절을 허용합니다.

1. Lenovo 20VF 시스템인지 확인
2. root\WMI의 LENOVO_OTHER_METHOD 인터페이스 존재
3. LENOVO_CAPABILITY_DATA_00에서 Fan 1 기능이 유효하고 읽기/쓰기를 지원하는지 확인
4. LENOVO_FAN_TEST_DATA에서 Fan 1의 최소/최대 RPM 확인
5. 펌웨어에서 현재 팬 RPM 조회 성공

조건 중 하나라도 충족하지 않으면 슬라이더를 잠그고 읽기 전용/미지원 상태로 표시합니다. 이 경우 미확인 EC 레지스터에 강제로 쓰는 기능은 제공하지 않습니다.

**0%는 팬 끄기가 아닙니다.** 팬을 완전히 정지시키는 명령은 제공하지 않습니다. 낮은 목표 RPM은 냉각 성능을 저하시킬 수 있으므로 온도와 부하를 확인하면서 사용하십시오. Lenovo Vantage의 열 관리 모드와 BIOS/EC 보호 동작이 수동 목표에 영향을 줄 수도 있습니다.

감시 프로세스는 앱 프로세스가 종료되면 자동 모드 복원을 시도합니다. 강제 종료, Windows 종료, 절전/복귀, WMI 서비스 오류 등 모든 상황에서 복원이 보장되는 것은 아닙니다. 앱을 장시간 실행하지 않을 때는 자동 모드를 사용하십시오.

## 실행

1. Windows 11 x64에 Python 3.10 이상 설치
2. 저장소를 다운로드하거나 복제
3. run_as_admin.bat 실행
4. UAC 권한 요청 승인
5. 자동으로 하드웨어 지원 여부를 확인한 뒤, 지원되는 경우에만 조절

외부 Python 패키지는 필요하지 않습니다. GUI는 Tkinter, WMI 호출은 Windows PowerShell 5.1의 WMI API를 사용합니다. RPM 환산 로직의 단위 테스트는 `py -3 -m unittest discover -s tests`로 실행할 수 있습니다.

## 진단 보고서

수동 제어가 비활성화되면 tools\diagnose.ps1을 관리자 PowerShell에서 실행하십시오.

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\diagnose.ps1

출력에는 모델/BIOS 정보, 관련 Lenovo WMI 클래스, Fan 1 기능 지원 플래그, 팬 최소/최대 RPM 및 읽기 전용 현재 RPM 조회 결과가 포함됩니다. 시리얼 번호는 수집하지 않습니다. 결과를 이슈에 첨부하면 해당 펌웨어에서 지원되는 경로인지 추가로 확인할 수 있습니다.

## 기술 참고

- Lenovo Linux kernel WMI Other Mode 문서: https://docs.kernel.org/7.1/wmi/devices/lenovo-wmi-other.html
- Lenovo WMI Other Mode 드라이버: https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/wmi-other.c
- Lenovo WMI Capability Data 드라이버: https://github.com/torvalds/linux/blob/master/drivers/platform/x86/lenovo/wmi-capdata.c
- ThinkBook 14 G2 ARE 지원 페이지: https://pcsupport.lenovo.com/us/en/products/laptops-and-netbooks/thinkbook-series/thinkbook-14-g2-are/20vf/downloads

이 프로젝트는 Lenovo 공식 소프트웨어가 아닙니다. Lenovo 제품 또는 펌웨어와 관련된 보증을 제공하지 않습니다.
