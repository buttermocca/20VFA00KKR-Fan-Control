from __future__ import annotations

import argparse
import ctypes
import struct
import sys
import time
from ctypes import wintypes


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

IOCTL_WRITE_FAN = 0x831020C0
IOCTL_READ_FAN = 0x831020C4
FAN_READ_SELECTOR = 14
FAN_WRITE_SELECTOR = 6
FAN_WRITE_RESERVED = 1
MODE_NORMAL = 0

# Static analysis of the installed AcpiVpc.sys:
# - IOCTL 0x831020C0 requires 12 input bytes.
# - input DWORD 0x6 maps to EC command 0x22 (VPCCMD_W_FAN).
# - the byte at input offset +8 is passed as the EC data value.
# The public Lenovo FanControl plugin uses [6, 1, 0] for NORMAL.
# This script only offers that one idempotent first-stage write.


def win_error(prefix: str) -> OSError:
    code = ctypes.get_last_error()
    return OSError(code, f"{prefix}: {ctypes.FormatError(code).strip()}")


def is_admin() -> bool:
    try:
        return bool(ctypes.WinDLL("shell32").IsUserAnAdmin())
    except Exception:
        return False


def open_device(desired_access: int):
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
        desired_access,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    invalid_handle = ctypes.c_void_p(-1).value
    if handle == invalid_handle:
        raise win_error(f"Cannot open {DEVICE_PATH}")

    return kernel32, handle, device_io_control, close_handle


def read_fan_mode() -> int:
    kernel32, handle, device_io_control, close_handle = open_device(GENERIC_READ)
    try:
        return _read_fan_mode(device_io_control, handle)
    finally:
        close_handle(handle)


def _read_fan_mode(device_io_control, handle) -> int:
    request = wintypes.DWORD(FAN_READ_SELECTOR)
    response = wintypes.DWORD(0)
    returned = wintypes.DWORD(0)

    ok = device_io_control(
        handle,
        IOCTL_READ_FAN,
        ctypes.byref(request),
        ctypes.sizeof(request),
        ctypes.byref(response),
        ctypes.sizeof(response),
        ctypes.byref(returned),
        None,
    )
    if not ok:
        raise win_error("R_FAN read failed")
    if returned.value != 4:
        raise RuntimeError(f"R_FAN returned {returned.value} bytes; expected 4")
    return response.value


def write_fan_mode(value: int) -> None:
    kernel32, handle, device_io_control, close_handle = open_device(GENERIC_WRITE)
    try:
        _write_fan_mode(device_io_control, handle, value)
    finally:
        close_handle(handle)


def _write_fan_mode(device_io_control, handle, value: int) -> None:
    # 3 DWORDs = 12 bytes. AcpiVpc.sys uses DWORD[0] as the selector and
    # the low byte of DWORD[2] as the EC data. DWORD[1] is retained as in
    # the public reference implementation.
    payload = (ctypes.c_ubyte * 12).from_buffer_copy(
        struct.pack("<III", FAN_WRITE_SELECTOR, FAN_WRITE_RESERVED, value)
    )
    returned = wintypes.DWORD(0)

    ok = device_io_control(
        handle,
        IOCTL_WRITE_FAN,
        ctypes.byref(payload),
        ctypes.sizeof(payload),
        None,
        0,
        ctypes.byref(returned),
        None,
    )
    if not ok:
        raise win_error("W_FAN NORMAL write failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read the Lenovo EC fan-mode code, or perform one guarded NORMAL "
            "write (mode value 0). This is not PWM/RPM control."
        )
    )
    parser.add_argument(
        "--set-normal",
        action="store_true",
        help="send exactly one W_FAN NORMAL candidate write after safety checks",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="required together with --set-normal to authorize the write",
    )
    args = parser.parse_args()

    if sys.platform != "win32":
        print("Windows only.")
        return 1
    if args.set_normal and not args.confirm:
        parser.error("--set-normal requires the additional --confirm flag")
    if not args.set_normal and args.confirm:
        parser.error("--confirm is only valid with --set-normal")
    if args.set_normal and not is_admin():
        print("관리자 권한 PowerShell에서 실행해야 합니다.")
        return 2

    print("ThinkBook 20VF guarded fan-mode check")
    print(f"Device: {DEVICE_PATH}")
    print(f"Read IOCTL: 0x{IOCTL_READ_FAN:08X}, selector {FAN_READ_SELECTOR}")
    print(f"Write IOCTL: 0x{IOCTL_WRITE_FAN:08X}, payload [6, 1, {MODE_NORMAL}]")
    print("No FAST mode or PWM command is implemented in this tool.")

    try:
        before = read_fan_mode()
        print(f"Fan-mode code before: {before} (0x{before:08X})")

        if not args.set_normal:
            print("Read-only run; no setting was changed.")
            return 0

        # This first-stage write is deliberately restricted to the value
        # observed in this user's previous read-only probe. If it has changed,
        # stop rather than overwrite an unfamiliar state.
        if before != 0:
            print("REFUSED: current fan-mode code is not the expected 0.")
            print("No write was sent. Share this output before proceeding.")
            return 4

        print("Sending one NORMAL candidate write (mode value 0)...")
        write_fan_mode(MODE_NORMAL)
        time.sleep(0.15)

        try:
            after = read_fan_mode()
        except Exception:
            # If read-back fails, make one best-effort attempt to restore the
            # exact pre-test value (0) before reporting the failed verification.
            print("Read-back failed; attempting to re-send the pre-test value 0.")
            try:
                write_fan_mode(before)
                print("Restore request for pre-test value 0 was accepted.")
            except Exception as restore_exc:
                print(f"WARNING: restore request failed: {restore_exc}")
            raise

        print(f"Fan-mode code after:  {after} (0x{after:08X})")
        if after == before:
            print("PASS: read-back matches the pre-test code 0.")
            print("The driver accepted the write and EC read-back is unchanged.")
            print("This does not prove a physical fan-speed change or PWM control.")
            return 0

        print("WARNING: read-back changed; attempting to restore pre-test value 0.")
        try:
            write_fan_mode(before)
            restored = read_fan_mode()
            print(f"Fan-mode code after restore: {restored} (0x{restored:08X})")
            if restored == before:
                print("Restore verification: PASS")
            else:
                print("RESTORE NOT VERIFIED. Use Lenovo Vantage/BIOS automatic cooling.")
        except Exception as restore_exc:
            print(f"RESTORE FAILED: {restore_exc}")
            print("Use Lenovo Vantage/BIOS automatic cooling and share this output.")
        return 5
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 6
if __name__ == "__main__":
    raise SystemExit(main())
