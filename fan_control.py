from __future__ import annotations

import ctypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable


APP_TITLE = "ThinkBook 14 G2 ARE Fan Control"
ROOT = Path(__file__).resolve().parent
BRIDGE = ROOT / "tools" / "wmi_bridge.ps1"
WATCHDOG = ROOT / "tools" / "failsafe_watchdog.py"
POLL_MS = 5000


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def effective_rpm_range(minimum: int, maximum: int) -> tuple[int, int]:
    """Return the hardware-reported RPM range aligned to 100 RPM steps."""
    low = int(math.ceil(minimum / 100.0) * 100)
    high = int(math.floor(maximum / 100.0) * 100)
    if minimum <= 0 or maximum <= minimum or high <= low:
        raise ValueError("펌웨어가 제공한 팬 RPM 범위가 유효하지 않습니다.")
    return low, high


def percent_to_rpm(percent: int, minimum: int, maximum: int) -> int:
    """Map 1..100% to target RPM. 0 means firmware automatic mode."""
    percent = max(0, min(100, int(percent)))
    if percent == 0:
        return 0
    low, high = effective_rpm_range(minimum, maximum)
    desired = low + (high - low) * percent / 100.0
    rpm = int(desired // 100) * 100
    return max(low, min(high, rpm))


class FanApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("560x430")
        self.root.minsize(500, 390)

        self.admin = is_admin()
        self.supported = False
        self.busy = False
        self.closing_requested = False
        self.closing = False
        self.manual_active = False
        self.read_errors = 0
        self.minimum = 0
        self.maximum = 0
        self.current_percent = 0

        self.status_var = tk.StringVar(value="Lenovo 펌웨어 인터페이스 확인 중...")
        self.device_var = tk.StringVar(value="장치 정보 확인 중")
        self.rpm_var = tk.StringVar(value="현재 팬 속도: -- RPM")
        self.range_var = tk.StringVar(value="팬 RPM 범위: --")
        self.preview_var = tk.StringVar(value="선택: 0% (BIOS 자동 제어)")
        self.admin_var = tk.StringVar(
            value="관리자 권한으로 실행됨" if self.admin else
            "읽기 전용: run_as_admin.bat로 관리자 권한 실행 필요"
        )

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._run_async("probe", self._on_probe)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text=APP_TITLE, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="Lenovo WMI 기반 목표 RPM 제어 · Fan 1",
            foreground="#555555",
        ).pack(anchor="w", pady=(2, 14))

        info = ttk.LabelFrame(outer, text="장치 상태", padding=12)
        info.pack(fill="x")
        ttk.Label(info, textvariable=self.device_var).pack(anchor="w")
        ttk.Label(info, textvariable=self.rpm_var, font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(8, 2)
        )
        ttk.Label(info, textvariable=self.range_var).pack(anchor="w")
        ttk.Label(info, textvariable=self.admin_var, foreground="#555555").pack(
            anchor="w", pady=(6, 0)
        )

        control = ttk.LabelFrame(outer, text="팬 목표 속도", padding=12)
        control.pack(fill="x", pady=(14, 10))

        self.scale = ttk.Scale(
            control, from_=0, to=100, orient="horizontal",
            command=self._on_slider, state="disabled"
        )
        self.scale.pack(fill="x", padx=4, pady=(4, 8))
        ttk.Label(control, textvariable=self.preview_var).pack(anchor="w")

        buttons = ttk.Frame(control)
        buttons.pack(fill="x", pady=(10, 0))
        self.auto_button = ttk.Button(
            buttons, text="자동 제어 복원 (0%)", command=self.set_auto, state="disabled"
        )
        self.auto_button.pack(side="left")
        self.apply_button = ttk.Button(
            buttons, text="선택한 속도 적용", command=self.apply_speed, state="disabled"
        )
        self.apply_button.pack(side="right")

        ttk.Label(
            outer,
            text=(
                "주의: 0%는 팬 정지가 아닌 BIOS 자동 제어입니다. "
                "1~100%는 펌웨어가 제공한 최소~최대 RPM 범위에 매핑됩니다. "
                "냉각을 위해 낮은 속도를 장시간 사용하지 마십시오."
            ),
            wraplength=510,
            foreground="#8A3B12",
        ).pack(anchor="w", pady=(4, 8))

        ttk.Label(
            outer,
            textvariable=self.status_var,
            wraplength=510,
            foreground="#333333",
        ).pack(anchor="w", pady=(4, 0))

    def _run_powershell(self, action: str, value: int | None = None) -> dict[str, Any]:
        if not BRIDGE.exists():
            raise RuntimeError(f"WMI 브리지 파일을 찾을 수 없습니다: {BRIDGE}")
        command = [
            "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-File", str(BRIDGE),
            "-Action", action,
        ]
        if value is not None:
            command.extend(["-Value", str(int(value))])

        completed = subprocess.run(
            command,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )

        lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
        payload: dict[str, Any] | None = None
        for line in reversed(lines):
            try:
                parsed = json.loads(line)
                if isinstance(parsed, dict) and ("ok" in parsed or "supported" in parsed):
                    payload = parsed
                    break
            except json.JSONDecodeError:
                continue

        if payload is None:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(detail or f"PowerShell 실행 실패 (exit {completed.returncode})")
        if not payload.get("ok", False):
            raise RuntimeError(str(payload.get("error", "WMI 명령 실패")))
        return payload

    def _run_async(
        self,
        action: str,
        callback: Callable[[dict[str, Any] | None, Exception | None], None],
        value: int | None = None,
    ) -> None:
        if self.busy or self.closing:
            return
        self.busy = True
        self._refresh_controls()

        def worker() -> None:
            result: dict[str, Any] | None = None
            error: Exception | None = None
            try:
                result = self._run_powershell(action, value)
            except Exception as exc:
                error = exc

            def finish() -> None:
                self.busy = False
                if self.closing_requested and not self.closing:
                    self.closing_requested = False
                    self.on_close()
                    return
                self._refresh_controls()
                callback(result, error)

            try:
                self.root.after(0, finish)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_controls(self) -> None:
        enabled = self.supported and self.admin and not self.busy and not self.closing
        state = "normal" if enabled else "disabled"
        self.scale.configure(state=state)
        self.auto_button.configure(state=state)
        self.apply_button.configure(state=state)

    def _on_probe(
        self, result: dict[str, Any] | None, error: Exception | None
    ) -> None:
        if error:
            self.status_var.set(f"하드웨어 진단 실패: {error}")
            return
        assert result is not None
        if not result.get("supported"):
            self.device_var.set(str(result.get("device", "Lenovo 장치")))
            self.status_var.set(
                "수동 팬 제어를 사용할 수 없습니다. " +
                str(result.get("reason", "필수 WMI 기능 또는 RPM 정보가 없습니다."))
            )
            return

        self.minimum = int(result["min_rpm"])
        self.maximum = int(result["max_rpm"])
        self.supported = True
        self.device_var.set(
            f"모델: {result.get('model', '20VF')}  |  BIOS: {result.get('bios', '확인 불가')}"
        )
        self.range_var.set(f"펌웨어 Fan 1 범위: {self.minimum:,}~{self.maximum:,} RPM")
        self.rpm_var.set(f"현재 팬 속도: {int(result.get('current_rpm', 0)):,} RPM")
        self.status_var.set("Fan 1 제어 기능 확인 완료. 시작 시 자동 제어를 적용합니다.")
        self._spawn_watchdog()

        if not self.admin:
            self.status_var.set(
                "팬 제어 인터페이스는 지원됩니다. 실제 설정은 관리자 권한이 필요합니다. "
                "run_as_admin.bat를 실행하십시오."
            )
            self._refresh_controls()
            self.root.after(POLL_MS, self._poll)
            return

        self._run_async("set", self._on_startup_auto, value=0)

    def _on_startup_auto(
        self, result: dict[str, Any] | None, error: Exception | None
    ) -> None:
        if error:
            self.supported = False
            self.status_var.set(f"자동 모드 초기화 실패. 수동 제어를 잠급니다: {error}")
            self._refresh_controls()
            return
        self.manual_active = False
        self.status_var.set("준비 완료: BIOS 자동 팬 제어 상태입니다.")
        self._refresh_controls()
        self.root.after(POLL_MS, self._poll)

    def _spawn_watchdog(self) -> None:
        if not self.admin or not WATCHDOG.exists():
            return
        try:
            subprocess.Popen(
                [sys.executable, str(WATCHDOG), str(os.getpid()), str(BRIDGE)],
                cwd=str(ROOT),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True,
            )
        except Exception as exc:
            self.status_var.set(f"주의: 종료 감시 프로세스를 시작하지 못했습니다: {exc}")

    def _poll(self) -> None:
        if self.closing:
            return
        if self.supported and self.admin and not self.busy:
            self._run_async("read", self._on_read)
        self.root.after(POLL_MS, self._poll)

    def _on_read(
        self, result: dict[str, Any] | None, error: Exception | None
    ) -> None:
        if error:
            self.read_errors += 1
            self.status_var.set(f"팬 RPM 조회 오류 ({self.read_errors}/2): {error}")
            if self.read_errors >= 2 and self.manual_active and self.admin:
                self.status_var.set("RPM 조회가 반복 실패하여 자동 팬 제어로 복귀합니다.")
                self.set_auto()
            return
        assert result is not None
        self.read_errors = 0
        rpm = int(result.get("current_rpm", 0))
        self.rpm_var.set(f"현재 팬 속도: {rpm:,} RPM")

    def _on_slider(self, value: str) -> None:
        percent = max(0, min(100, int(round(float(value)))))
        self.current_percent = percent
        if percent == 0:
            self.preview_var.set("선택: 0% · BIOS/EC 자동 제어")
        elif self.minimum and self.maximum:
            rpm = percent_to_rpm(percent, self.minimum, self.maximum)
            self.preview_var.set(f"선택: {percent}% · 목표 약 {rpm:,} RPM")
        else:
            self.preview_var.set(f"선택: {percent}%")

    def apply_speed(self) -> None:
        if not self.supported or not self.admin or self.busy:
            return
        percent = int(round(float(self.scale.get())))
        rpm = percent_to_rpm(percent, self.minimum, self.maximum)
        self.status_var.set(
            "자동 팬 제어 적용 중..." if rpm == 0 else f"목표 {rpm:,} RPM 적용 중..."
        )
        self._run_async("set", self._on_speed_applied, value=rpm)

    def _on_speed_applied(
        self, result: dict[str, Any] | None, error: Exception | None
    ) -> None:
        if error:
            self.status_var.set(f"팬 속도 적용 실패: {error} · 자동 모드 복원을 시도합니다.")
            self._run_async("set", self._on_auto_applied, value=0)
            return
        percent = int(round(float(self.scale.get())))
        self.manual_active = percent > 0
        rpm = int(result.get("target_rpm", 0)) if result else 0
        if rpm == 0:
            self.status_var.set("BIOS/EC 자동 팬 제어로 복귀했습니다.")
        else:
            self.status_var.set(f"목표 팬 속도 {rpm:,} RPM ({percent}%)을 적용했습니다.")

    def set_auto(self) -> None:
        if not self.supported or not self.admin or self.busy:
            return
        self.scale.set(0)
        self._on_slider("0")
        self.status_var.set("BIOS/EC 자동 팬 제어 복원 중...")
        self._run_async("set", self._on_auto_applied, value=0)

    def _on_auto_applied(
        self, result: dict[str, Any] | None, error: Exception | None
    ) -> None:
        if error:
            self.status_var.set(f"자동 팬 제어 복원 실패: {error}")
            return
        self.manual_active = False
        self.status_var.set("BIOS/EC 자동 팬 제어로 복귀했습니다.")

    def on_close(self) -> None:
        if self.closing:
            return
        if self.busy:
            self.closing_requested = True
            self.status_var.set("현재 작업이 끝나면 자동 팬 제어를 복원하고 종료합니다.")
            return
        if self.supported and self.admin:
            self.closing = True
            self.status_var.set("종료 전 자동 팬 제어 복원 중...")
            self._refresh_controls()

            def done(_result: dict[str, Any] | None, _error: Exception | None) -> None:
                self.root.destroy()

            self.closing = False
            self._run_async("set", done, value=0)
            self.closing = True
        else:
            self.root.destroy()


def main() -> int:
    if os.name != "nt":
        print("이 프로그램은 Windows 11 전용입니다.")
        return 1
    root = tk.Tk()
    FanApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
