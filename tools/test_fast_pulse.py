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
MODE_FAST = 1

# A bounded test matching the public Lenovo plugin's [6, 1, mode] layout.
# FAST is re-requested only while the R_FAN code remains at its pre-test value.
# The test always attempts a NORMAL write in finally after any FAST attempt.
MAX_TRIGGER_SECONDS = 1.0
RETRY_INTERVAL_SECONDS = 0.05
FAST_HOLD_AFTER_DETECTION_SECONDS = 0.8
RESTORE_SETTLE_SECONDS = 0.2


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

    # Keep the WinDLL object alive as long as the function pointers/handle live.
    return kernel32, handle, device_io_control, close_handle


def read_fan_mode(device_io_control, handle) -> int:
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


def write_fan_mode(device_io_control, handle, mode: int) -> None:
    # Three DWORDs (12 bytes), matching the public plugin's request layout.
    payload = (ctypes.c_ubyte * 12).from_buffer_copy(
        struct.pack(
            "<III",
            FAN_WRITE_SELECTOR,
            FAN_WRITE_RESERVED,
            mode,
        )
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
        raise win_error(f"W_FAN write mode {mode} failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Bounded Lenovo EC FAST pulse followed by an automatic NORMAL "
            "restore. This is a discrete fan-mode test, not PWM/RPM control."
        )
    )
    parser.add_argument(
        "--pulse-fast",
        action="store_true",
        help="send bounded FAST requests and then restore NORMAL",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="required together with --pulse-fast",
    )
    args = parser.parse_args()

    if sys.platform != "win32":
        print("Windows only.")
        return 1
    if not args.pulse_fast or not args.confirm:
        parser.error("both --pulse-fast and --confirm are required")
    if not is_admin():
        print("관리자 권한 PowerShell에서 실행해야 합니다.")
        return 2

    print("ThinkBook 20VF bounded FAST pulse test")
    print(f"Device: {DEVICE_PATH}")
    print(f"Read: 0x{IOCTL_READ_FAN:08X}, selector {FAN_READ_SELECTOR}")
    print(f"Write: 0x{IOCTL_WRITE_FAN:08X}, payload [6, 1, {MODE_FAST}]")
    print(
        f"FAST request window: up to {MAX_TRIGGER_SECONDS:.1f}s; "
        f"poll interval: {RETRY_INTERVAL_SECONDS:.2f}s"
    )
    print("A NORMAL write is attempted automatically after the FAST pulse.")
    print("This is a discrete EC mode/boost test, not a PWM percentage test.")

    read_library = read_handle = read_io = read_close = None
    write_library = write_handle = write_io = write_close = None
    before = None
    fast_attempted = False
    status_code = 0
    detected_code = None
    writes_sent = 0

    try:
        read_library, read_handle, read_io, read_close = open_device(GENERIC_READ)
        before = read_fan_mode(read_io, read_handle)
        print(f"Fan-mode code before: {before} (0x{before:08X})")

        # Never overwrite an unknown or user-changed starting state.
        if before != MODE_NORMAL:
            print("REFUSED: current code is not 0; no write was sent.")
            print("Use Lenovo Vantage/Windows cooling controls as appropriate.")
            return 4

        write_library, write_handle, write_io, write_close = open_device(GENERIC_WRITE)

        deadline = time.monotonic() + MAX_TRIGGER_SECONDS
        while time.monotonic() < deadline:
            fast_attempted = True
            write_fan_mode(write_io, write_handle, MODE_FAST)
            writes_sent += 1
            time.sleep(RETRY_INTERVAL_SECONDS)

            current = read_fan_mode(read_io, read_handle)
            if current != before:
                detected_code = current
                print(
                    f"FAST-state change detected: {current} "
                    f"(0x{current:08X})"
                )
                break

        if detected_code is None:
            current = read_fan_mode(read_io, read_handle)
            print(
                f"No R_FAN state change detected during the bounded pulse; "
                f"current code: {current} (0x{current:08X})"
            )
            print(
                "This does not prove that the fan did not react; the EC may "
                "not expose the transient through this status field."
            )
        else:
            # Keep the pulse short after first observing a state transition.
            time.sleep(FAST_HOLD_AFTER_DETECTION_SECONDS)

        print(f"FAST requests sent: {writes_sent}")

    except KeyboardInterrupt:
        print("Ctrl+C detected; proceeding to the NORMAL restore attempt.")
        status_code = 130
    except Exception as exc:
        print(f"TEST ERROR: {exc}")
        status_code = 5
    finally:
        if fast_attempted and write_io is not None and write_handle is not None:
            print("Sending NORMAL restore request [6, 1, 0]...")
            try:
                write_fan_mode(write_io, write_handle, MODE_NORMAL)
                time.sleep(RESTORE_SETTLE_SECONDS)
                if read_io is None or read_handle is None:
                    raise RuntimeError("read handle is unavailable for verification")
                restored = read_fan_mode(read_io, read_handle)
                print(f"Fan-mode code after restore: {restored} (0x{restored:08X})")
                if restored == before:
                    print("NORMAL restore verification: PASS")
                else:
                    print("WARNING: restore state differs from the pre-test state.")
                    print("Use Lenovo Vantage/Windows cooling controls and share the output.")
                    status_code = 6
            except Exception as restore_exc:
                print(f"RESTORE FAILED: {restore_exc}")
                print("Do not repeat FAST tests. Use Lenovo Vantage/Windows cooling controls.")
                status_code = 7

        if write_handle is not None and write_close is not None:
            write_close(write_handle)
        if read_handle is not None and read_close is not None:
            read_close(read_handle)

    if fast_attempted and status_code == 0:
        print("Test finished. A physical RPM/PWM change has not been measured.")
    return status_code


if __name__ == "__main__":
    raise SystemExit(main())
