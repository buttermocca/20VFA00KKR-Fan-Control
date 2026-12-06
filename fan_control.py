from __future__ import annotations

import ctypes
import os
import threading
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk
from typing import Any, Callable


APP_TITLE = "ThinkBook 14 G2 ARE Thermal Profiles"
DEVICE_PATH = r"\\.\EnergyDrv"

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

IOCTL_DYTC = 0x8310213C
DYTC_CMD_QUERY = 0
DYTC_CMD_GET = 2

DYTC_QUERY_ENABLE_BIT = 8
DYTC_QUERY_SUBREV_BIT = 16
DYTC_QUERY_REV_BIT = 28

DYTC_FUNCTION_STD = 0
DYTC_FUNCTION_MMC = 11
DYTC_MODE_PERFORMANCE = 2
DYTC_MODE_QUIET = 3
DYTC_MODE_BALANCED = 15
DYTC_CMD_RESET = 0x1FF

DYTC_SET_MMC_PERFORMANCE = 0x0012B001
DYTC_SET_MMC_QUIET = 0x0013B001

PROFILE_NAMES = {
    DYTC_MODE_QUIET: "Quiet / 저소음",
    DYTC_MODE_PERFORMANCE: "Performance / 고성능",
    DYTC_MODE_BALANCED: "Balanced / 균형",
}


def is_admin() -> bool:
    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.IsUserAnAdmin.restype = wintypes.BOOL
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


class LenovoDytc:
    """Minimal EnergyDrv DYTC client for the verified MMC profile path."""

    @staticmethod
    def _open(access: int):
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        create_file = kernel32.CreateFileW
        create_file.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        create_file.restype = wintypes.HANDLE

        device_io_control = kernel32.DeviceIoControl
        device_io_control.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        device_io_control.restype = wintypes.BOOL

        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL

        handle = create_file(
            DEVICE_PATH,
            access,
            0,
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
        if handle == ctypes.c_void_p(-1).value:
            code = ctypes.get_last_error()
            raise OSError(code, ctypes.FormatError(code).strip())

        return kernel32, handle, device_io_control, close_handle

    @staticmethod
    def _call(device_io_control, handle, command: int) -> int:
        request = wintypes.DWORD(command)
        response = wintypes.DWORD(0)
        returned = wintypes.DWORD(0)

        ok = device_io_control(
            handle,
            IOCTL_DYTC,
            ctypes.byref(request),
            ctypes.sizeof(request),
            ctypes.byref(response),
            ctypes.sizeof(response),
            ctypes.byref(returned),
            None,
        )
        if not ok:
            code = ctypes.get_last_error()
            raise OSError(
                code,
                f"DYTC 0x{command:08X}: {ctypes.FormatError(code).strip()}",
            )
        if returned.value != 4:
            raise RuntimeError(
                f"DYTC 0x{command:08X}: {returned.value} bytes returned; expected 4"
            )
        return response.value

    @staticmethod
    def _decode(raw: int) -> tuple[int, int]:
        function = (raw >> 8) & 0xF
        mode = (raw >> 12) & 0xF
        return function, mode

    def read_status(self) -> dict[str, Any]:
        library, handle, ioctl, close = self._open(GENERIC_READ)
        try:
            query = self._call(ioctl, handle, DYTC_CMD_QUERY)
            enabled = bool((query >> DYTC_QUERY_ENABLE_BIT) & 1)
            revision = (query >> DYTC_QUERY_REV_BIT) & 0xF
            subrevision = (query >> DYTC_QUERY_SUBREV_BIT) & 0xFFF
            if not enabled:
                raise RuntimeError("DYTC 기능이 펌웨어에서 비활성화되어 있습니다.")
            if revision < 5:
                raise RuntimeError(
                    f"확인된 DYTC 리비전은 {revision}입니다. 이 앱은 리비전 5 이상만 지원합니다."
                )

            raw = self._call(ioctl, handle, DYTC_CMD_GET)
            function, mode = self._decode(raw)
            valid_profile = (
                (function == DYTC_FUNCTION_MMC and mode in (DYTC_MODE_QUIET, DYTC_MODE_PERFORMANCE))
                or (function == DYTC_FUNCTION_STD and mode == DYTC_MODE_BALANCED)
            )
            profile = (
                PROFILE_NAMES[mode]
                if valid_profile
                else f"확인되지 않은 상태 (function {function}, mode {mode})"
            )
            return {
                "query_raw": query,
                "enabled": enabled,
                "revision": revision,
                "subrevision": subrevision,
                "raw": raw,
                "function": function,
                "mode": mode,
                "profile": profile,
            }
        finally:
            close(handle)

    def apply_profile(self, target_mode: int) -> dict[str, Any]:
        commands = {
            DYTC_MODE_QUIET: DYTC_SET_MMC_QUIET,
            DYTC_MODE_PERFORMANCE: DYTC_SET_MMC_PERFORMANCE,
        }
        if target_mode not in (*commands.keys(), DYTC_MODE_BALANCED):
            raise ValueError("지원하지 않는 DYTC 프로파일입니다.")

        library, handle, ioctl, close = self._open(GENERIC_READ | GENERIC_WRITE)
        previous_function: int | None = None
        previous_mode: int | None = None
        write_attempted = False
        rollback_attempted = False
        try:
            query = self._call(ioctl, handle, DYTC_CMD_QUERY)
            enabled = bool((query >> DYTC_QUERY_ENABLE_BIT) & 1)
            revision = (query >> DYTC_QUERY_REV_BIT) & 0xF
            if not enabled or revision < 5:
                raise RuntimeError("DYTC QUERY 기능 또는 리비전 확인에 실패했습니다.")

            before_raw = self._call(ioctl, handle, DYTC_CMD_GET)
            previous_function, previous_mode = self._decode(before_raw)
            previous_state_valid = (
                previous_function == DYTC_FUNCTION_MMC
                and previous_mode in (DYTC_MODE_QUIET, DYTC_MODE_PERFORMANCE)
            ) or (
                previous_function == DYTC_FUNCTION_STD
                and previous_mode == DYTC_MODE_BALANCED
            )
            if not previous_state_valid:
                raise RuntimeError(
                    f"현재 DYTC 상태 function={previous_function}, mode={previous_mode}입니다. "
                    "검증된 MMC/Quiet, MMC/Performance, STD/Balanced 상태가 아니므로 변경하지 않았습니다."
                )
            target_function = (
                DYTC_FUNCTION_STD
                if target_mode == DYTC_MODE_BALANCED
                else DYTC_FUNCTION_MMC
            )
            if previous_function == target_function and previous_mode == target_mode:
                return {
                    "before_raw": before_raw,
                    "after_raw": before_raw,
                    "mode": previous_mode,
                    "unchanged": True,
                    "restored": True,
                }

            target_command = (
                DYTC_CMD_RESET
                if target_mode == DYTC_MODE_BALANCED
                else commands[target_mode]
            )
            write_attempted = True
            self._call(ioctl, handle, target_command)
            time.sleep(0.35)

            after_raw = self._call(ioctl, handle, DYTC_CMD_GET)
            after_function, after_mode = self._decode(after_raw)
            if after_function == target_function and after_mode == target_mode:
                return {
                    "before_raw": before_raw,
                    "after_raw": after_raw,
                    "mode": after_mode,
                    "unchanged": False,
                    "restored": True,
                }

            # Roll back only to the exact previous profile, both of which
            # have already been successfully tested on this user's machine.
            rollback_command = (
                DYTC_CMD_RESET
                if previous_function == DYTC_FUNCTION_STD and previous_mode == DYTC_MODE_BALANCED
                else commands[previous_mode]
            )
            rollback_error = None
            rollback_attempted = True
            try:
                self._call(ioctl, handle, rollback_command)
                time.sleep(0.35)
                rollback_raw = self._call(ioctl, handle, DYTC_CMD_GET)
                rollback_function, rollback_mode = self._decode(rollback_raw)
                if (
                    rollback_function == previous_function
                    and rollback_mode == previous_mode
                ):
                    rollback_error = None
                else:
                    rollback_error = (
                        f"이전 프로파일 복귀 확인 실패: 0x{rollback_raw:08X}"
                    )
            except Exception as exc:
                rollback_error = str(exc)

            detail = (
                f"요청한 프로파일을 확인하지 못했습니다. "
                f"사후 GET=0x{after_raw:08X}."
            )
            if rollback_error:
                detail += f" 이전 프로파일 복구도 확인되지 않았습니다: {rollback_error}"
            else:
                detail += " 이전 프로파일로 복구한 것을 확인했습니다."
            raise RuntimeError(detail)

        except Exception:
            # If a SET was sent but later communication failed, make one
            # best-effort restore to the previously verified Quiet/Performance.
            # Do not issue an unverified RESET or an EC fan-mode write here.
            if (
                write_attempted
                and not rollback_attempted
                and previous_function is not None
                and previous_mode is not None
                and (
                    (previous_function == DYTC_FUNCTION_MMC and previous_mode in (DYTC_MODE_QUIET, DYTC_MODE_PERFORMANCE))
                    or (previous_function == DYTC_FUNCTION_STD and previous_mode == DYTC_MODE_BALANCED)
                )
            ):
                try:
                    restore_command = (
                        DYTC_CMD_RESET
                        if previous_function == DYTC_FUNCTION_STD and previous_mode == DYTC_MODE_BALANCED
                        else commands[previous_mode]
                    )
                    self._call(ioctl, handle, restore_command)
                    time.sleep(0.35)
                    restored_raw = self._call(ioctl, handle, DYTC_CMD_GET)
                    restored_function, restored_mode = self._decode(restored_raw)
                    if (
                        restored_function != previous_function
                        or restored_mode != previous_mode
                    ):
                        raise RuntimeError(
                            f"restore GET mismatch: 0x{restored_raw:08X}"
                        )
                except Exception as restore_exc:
                    raise RuntimeError(
                        f"DYTC 설정 중 오류가 발생했고 이전 상태 복구도 확인되지 않았습니다: "
                        f"{restore_exc}"
                    )
            raise
        finally:
            close(handle)


class ProfileApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("560x420")
        self.root.minsize(500, 380)

        self.backend = LenovoDytc()
        self.admin = is_admin()
        self.busy = False
        self.supported = False
        self.current_function: int | None = None
        self.current_mode: int | None = None

        self.profile_var = tk.StringVar(value="DYTC 상태 확인 중...")
        self.raw_var = tk.StringVar(value="원시 상태: --")
        self.firmware_var = tk.StringVar(value="DYTC 리비전: --")
        self.permission_var = tk.StringVar(
            value=(
                "관리자 권한으로 실행됨"
                if self.admin
                else "읽기 전용: 설정 변경에는 관리자 권한이 필요합니다."
            )
        )
        self.status_var = tk.StringVar(value="EnergyDrv / DYTC 확인 중...")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self.refresh()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text=APP_TITLE, font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Lenovo EnergyDrv · DYTC 열관리 프로파일",
            foreground="#555555",
        ).pack(anchor="w", pady=(3, 14))

        info = ttk.LabelFrame(outer, text="ThinkBook 14 G2 ARE · 20VF", padding=12)
        info.pack(fill="x")
        ttk.Label(
            info,
            textvariable=self.profile_var,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w")
        ttk.Label(info, textvariable=self.raw_var).pack(anchor="w", pady=(7, 0))
        ttk.Label(info, textvariable=self.firmware_var).pack(anchor="w", pady=(3, 0))
        ttk.Label(
            info, textvariable=self.permission_var, foreground="#555555"
        ).pack(anchor="w", pady=(7, 0))

        control = ttk.LabelFrame(outer, text="열관리 프로파일", padding=12)
        control.pack(fill="x", pady=(14, 10))

        buttons = ttk.Frame(control)
        buttons.pack(fill="x")
        self.quiet_button = ttk.Button(
            buttons,
            text="Quiet · 저소음",
            command=lambda: self.apply(DYTC_MODE_QUIET),
            state="disabled",
        )
        self.quiet_button.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.performance_button = ttk.Button(
            buttons,
            text="Performance · 고성능",
            command=lambda: self.apply(DYTC_MODE_PERFORMANCE),
            state="disabled",
        )
        self.performance_button.pack(side="left", fill="x", expand=True, padx=3)
        self.balanced_button = ttk.Button(
            buttons,
            text="Balanced · 균형",
            command=lambda: self.apply(DYTC_MODE_BALANCED),
            state="disabled",
        )
        self.balanced_button.pack(side="left", fill="x", expand=True, padx=(3, 0))

        self.refresh_button = ttk.Button(
            control, text="현재 프로파일 다시 읽기", command=self.refresh
        )
        self.refresh_button.pack(fill="x", pady=(10, 0))

        note = (
            "이 기능은 Lenovo 펌웨어의 Quiet/Performance 프로파일을 전환합니다. "
            "팬 RPM이나 PWM 듀티를 직접 지정하지 않으며, 실제 팬 동작은 온도·부하·펌웨어 "
            "정책에 따라 달라집니다. 이 앱은 팬 PWM/RPM을 직접 설정하지 않습니다."
        )
        ttk.Label(
            outer,
            text=note,
            wraplength=510,
            foreground="#8A3B12",
        ).pack(anchor="w", pady=(6, 10))

        ttk.Label(
            outer, textvariable=self.status_var, wraplength=510
        ).pack(anchor="w")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.refresh_button.configure(state="disabled" if busy else "normal")
        can_write = (
            self.supported
            and self.admin
            and not busy
            and (
                (self.current_function == DYTC_FUNCTION_MMC and self.current_mode in (DYTC_MODE_QUIET, DYTC_MODE_PERFORMANCE))
                or (self.current_function == DYTC_FUNCTION_STD and self.current_mode == DYTC_MODE_BALANCED)
            )
        )
        state = "normal" if can_write else "disabled"
        self.quiet_button.configure(state=state)
        self.performance_button.configure(state=state)
        self.balanced_button.configure(state=state)

    def _run_async(
        self,
        work: Callable[[], dict[str, Any]],
        callback: Callable[[dict[str, Any] | None, Exception | None], None],
    ) -> None:
        if self.busy:
            return
        self._set_busy(True)

        def worker() -> None:
            result = None
            error = None
            try:
                result = work()
            except Exception as exc:
                error = exc

            def finish() -> None:
                self._set_busy(False)
                callback(result, error)

            try:
                self.root.after(0, finish)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def refresh(self) -> None:
        self.status_var.set("DYTC QUERY/GET 읽기 중...")
        self._run_async(self.backend.read_status, self._on_refresh)

    def _on_refresh(
        self,
        result: dict[str, Any] | None,
        error: Exception | None,
    ) -> None:
        if error:
            self.supported = False
            self.current_function = None
            self.current_mode = None
            self.profile_var.set("DYTC 상태 확인 실패")
            self.raw_var.set("원시 상태: --")
            self.firmware_var.set("DYTC 리비전: --")
            self.status_var.set(str(error))
            self._set_busy(False)
            return

        assert result is not None
        self.supported = True
        self.current_function = int(result["function"])
        self.current_mode = int(result["mode"])
        self.profile_var.set(str(result["profile"]))
        self.raw_var.set(f"GET 원시값: 0x{int(result['raw']):08X}")
        self.firmware_var.set(
            f"DYTC revision {result['revision']} · subrevision {result['subrevision']} · "
            f"function {result['function']}"
        )

        if self.current_function != DYTC_FUNCTION_MMC:
            self.status_var.set(
                f"현재 function={self.current_function}입니다. "
                "검증된 MMC 경로가 아니므로 프로파일 쓰기를 잠급니다."
            )
        elif not (
            (self.current_function == DYTC_FUNCTION_MMC and self.current_mode in (DYTC_MODE_QUIET, DYTC_MODE_PERFORMANCE))
            or (self.current_function == DYTC_FUNCTION_STD and self.current_mode == DYTC_MODE_BALANCED)
        ):
            self.status_var.set(
                f"현재 function={self.current_function}, mode={self.current_mode}입니다. "
                "검증되지 않은 DYTC 상태이므로 설정을 잠급니다."
            )
        else:
            self.status_var.set(
                "현재 펌웨어 프로파일을 읽었습니다. Quiet 또는 Performance를 선택할 수 있습니다."
                if self.admin
                else "현재 프로파일을 읽었습니다. 변경하려면 run_as_admin.bat로 관리자 실행하세요."
            )
        self._set_busy(False)

    def apply(self, target_mode: int) -> None:
        if not self.admin:
            self.status_var.set("설정 변경에는 관리자 권한이 필요합니다.")
            return
        target_name = PROFILE_NAMES[target_mode]
        self.status_var.set(f"{target_name} 프로파일 적용 중...")

        def work() -> dict[str, Any]:
            return self.backend.apply_profile(target_mode)

        self._run_async(work, self._on_apply)

    def _on_apply(
        self,
        result: dict[str, Any] | None,
        error: Exception | None,
    ) -> None:
        if error:
            self.status_var.set(f"프로파일 적용 실패: {error}")
            self.refresh()
            return
        assert result is not None
        if result.get("unchanged"):
            self.status_var.set("이미 해당 프로파일이 적용되어 있습니다.")
        else:
            self.status_var.set(
                "프로파일 변경 및 GET 확인 성공. 팬 RPM/PWM 값은 측정하지 않았습니다."
            )
        self.refresh()


def main() -> int:
    if os.name != "nt":
        print("이 프로그램은 Windows 전용입니다.")
        return 1
    root = tk.Tk()
    ProfileApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
