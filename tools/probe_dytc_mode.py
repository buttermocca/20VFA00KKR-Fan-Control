from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

# ACPIVPC dispatches this request to ACPI method "DYTC".
# DYTC_CMD_GET (2) reads the current function and mode.
IOCTL_DYTC = 0x8310213C
DYTC_CMD_GET = 2

FUNCTIONS = {
    0: "STD (standard)",
    1: "CQL (lap)",
    11: "MMC (desk)",
}
MODES = {
    2: "Performance",
    3: "Quiet / Low power",
    15: "Balanced",
}


def win_error(prefix: str) -> None:
    error = ctypes.get_last_error()
    detail = ctypes.FormatError(error).strip()
    print(f"{prefix}: WinError {error}: {detail}")


def main() -> int:
    if sys.platform != "win32":
        print("Windows only.")
        return 1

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

    print("Lenovo DYTC current-profile read")
    print(f"Device: {DEVICE_PATH}")
    print(f"IOCTL: 0x{IOCTL_DYTC:08X}")
    print(f"DYTC command: {DYTC_CMD_GET} (GET current function and mode)")
    print("This probe sends GET only; it does not send SET or RESET.")

    handle = create_file(
        DEVICE_PATH,
        GENERIC_READ,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    invalid_handle = ctypes.c_void_p(-1).value
    if handle == invalid_handle:
        win_error("CreateFile failed")
        return 2

    try:
        request = wintypes.DWORD(DYTC_CMD_GET)
        response = wintypes.DWORD(0)
        bytes_returned = wintypes.DWORD(0)

        ok = device_io_control(
            handle,
            IOCTL_DYTC,
            ctypes.byref(request),
            ctypes.sizeof(request),
            ctypes.byref(response),
            ctypes.sizeof(response),
            ctypes.byref(bytes_returned),
            None,
        )

        if not ok:
            win_error("DYTC GET failed")
            return 3

        raw = response.value
        function = (raw >> 8) & 0xF
        mode = (raw >> 12) & 0xF

        print("DYTC GET: SUCCESS")
        print(f"Bytes returned: {bytes_returned.value}")
        print(f"Raw status: 0x{raw:08X}")
        print(f"Function: {function} ({FUNCTIONS.get(function, 'Unknown')})")
        print(f"Mode: {mode} ({MODES.get(mode, 'Unknown')})")
        print("No SET, RESET, or EC-write request was sent.")
        return 0
    finally:
        close_handle(handle)


if __name__ == "__main__":
    raise SystemExit(main())
