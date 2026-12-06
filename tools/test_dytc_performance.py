from __future__ import annotations

import argparse
import ctypes
import sys
import time
from ctypes import wintypes


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

IOCTL_DYTC = 0x8310213C

DYTC_CMD_GET = 2
DYTC_FUNCTION_MMC = 11
DYTC_MODE_PERFORMANCE = 2
DYTC_MODE_QUIET = 3

# Linux Lenovo ideapad-laptop.c defines:
# DYTC_SET_COMMAND(function, mode, on) =
#   DYTC_CMD_SET | function<<12 | mode<<16 | on<<20
# These preserve the currently reported MMC (desk) function.
DYTC_SET_MMC_PERFORMANCE = 0x0012B001
DYTC_SET_MMC_QUIET = 0x0013B001

DEFAULT_TEST_SECONDS = 10
MAX_TEST_SECONDS = 20


def win_error(prefix: str) -> OSError:
    code = ctypes.get_last_error()
    return OSError(code, f"{prefix}: {ctypes.FormatError(code).strip()}")


def is_admin() -> bool:
    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.IsUserAnAdmin.restype = wintypes.BOOL
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def open_device():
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
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == ctypes.c_void_p(-1).value:
        raise win_error(f"Cannot open {DEVICE_PATH}")

    return kernel32, handle, device_io_control, close_handle


def dytc_call(device_io_control, handle, command: int) -> int:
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
        raise win_error(f"DYTC request 0x{command:08X} failed")
    if returned.value != 4:
        raise RuntimeError(
            f"DYTC request returned {returned.value} bytes; expected 4"
        )
    return response.value


def decode_status(raw: int) -> tuple[int, int]:
    function = (raw >> 8) & 0xF
    mode = (raw >> 12) & 0xF
    return function, mode


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Temporarily switch Lenovo DYTC MMC profile from Quiet to "
            "Performance, then explicitly restore Quiet. This is not fan PWM."
        )
    )
    parser.add_argument(
        "--test-performance",
        action="store_true",
        help="temporarily request the MMC Performance thermal profile",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="required together with --test-performance",
    )
    parser.add_argument(
        "--seconds",
        type=int,
        default=DEFAULT_TEST_SECONDS,
        help=f"Performance observation period (1-{MAX_TEST_SECONDS} seconds)",
    )
    args = parser.parse_args()

    if sys.platform != "win32":
        print("Windows only.")
        return 1
    if not args.test_performance or not args.confirm:
        parser.error("both --test-performance and --confirm are required")
    if not 1 <= args.seconds <= MAX_TEST_SECONDS:
        parser.error(f"--seconds must be between 1 and {MAX_TEST_SECONDS}")
    if not is_admin():
        print("관리자 권한 PowerShell에서 실행해야 합니다.")
        return 2

    print("ThinkBook 20VF guarded DYTC profile test")
    print(f"Device: {DEVICE_PATH}")
    print(f"IOCTL: 0x{IOCTL_DYTC:08X}")
    print("Target: MMC / Performance (2)")
    print("Restore: original MMC / Quiet (3)")
    print(f"Observation interval: {args.seconds} seconds")
    print("This is Lenovo thermal-profile control, not PWM/RPM control.")

    try:
        library, handle, device_io_control, close_handle = open_device()
    except OSError as exc:
        print(exc)
        return 3

    set_attempted = False
    status_code = 0
    original_raw = None

    try:
        original_raw = dytc_call(device_io_control, handle, DYTC_CMD_GET)
        function, mode = decode_status(original_raw)
        print(f"DYTC before: 0x{original_raw:08X}")
        print(f"Function={function}, mode={mode}")

        # Only proceed from the exact state observed in the user's last probe.
        if function != DYTC_FUNCTION_MMC or mode != DYTC_MODE_QUIET:
            print("REFUSED: current state is not MMC / Quiet (11 / 3).")
            print("No profile-setting request was sent.")
            return 4

        set_attempted = True
        print(
            f"Sending DYTC SET MMC/Performance: "
            f"0x{DYTC_SET_MMC_PERFORMANCE:08X}"
        )
        dytc_call(device_io_control, handle, DYTC_SET_MMC_PERFORMANCE)
        time.sleep(0.4)

        changed_raw = dytc_call(device_io_control, handle, DYTC_CMD_GET)
        changed_function, changed_mode = decode_status(changed_raw)
        print(f"DYTC after SET: 0x{changed_raw:08X}")
        print(f"Function={changed_function}, mode={changed_mode}")

        if (
            changed_function != DYTC_FUNCTION_MMC
            or changed_mode != DYTC_MODE_PERFORMANCE
        ):
            print("Performance profile was not confirmed by DYTC GET.")
            status_code = 5
        else:
            print(
                "Performance profile read-back confirmed. "
                "Observe fan noise/airflow during this short interval."
            )
            time.sleep(args.seconds)

    except KeyboardInterrupt:
        print("Ctrl+C detected; proceeding to restore Quiet.")
        status_code = 130
    except Exception as exc:
        print(f"TEST ERROR: {exc}")
        status_code = 6
    finally:
        if set_attempted:
            print(
                f"Restoring original MMC / Quiet: "
                f"0x{DYTC_SET_MMC_QUIET:08X}"
            )
            try:
                dytc_call(device_io_control, handle, DYTC_SET_MMC_QUIET)
                time.sleep(0.4)
                restored_raw = dytc_call(device_io_control, handle, DYTC_CMD_GET)
                restored_function, restored_mode = decode_status(restored_raw)
                print(f"DYTC after restore: 0x{restored_raw:08X}")
                print(f"Function={restored_function}, mode={restored_mode}")
                if (
                    restored_function == DYTC_FUNCTION_MMC
                    and restored_mode == DYTC_MODE_QUIET
                ):
                    print("Quiet restore verification: PASS")
                else:
                    print("WARNING: Quiet restore was not confirmed.")
                    print("Use Lenovo Vantage/Windows power mode controls.")
                    status_code = 7
            except Exception as restore_exc:
                print(f"RESTORE FAILED: {restore_exc}")
                print("Use Lenovo Vantage/Windows power mode controls.")
                status_code = 8

        close_handle(handle)

    if set_attempted and status_code == 0:
        print("Test complete. No fan RPM/PWM percentage was measured.")
    return status_code


if __name__ == "__main__":
    raise SystemExit(main())
