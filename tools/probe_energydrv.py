from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

# ACPIVPC maps selector 14 to EC command 0x2B. The upstream Linux
# ideapad-laptop driver names 0x2B VPCCMD_R_FAN and exposes it as fan_mode.
# This is a discrete EC fan-mode/status code, not a tachometer RPM value.
# The probe uses read-only IOCTL 0x831020C4; it never sends a write request.
IOCTL_READ_EC_DATA = 0x831020C4
EC_READ_SELECTOR_FAN = 14
EC_COMMAND_R_FAN = 0x2B


def main() -> int:
    if sys.platform != "win32":
        print("Windows 11 only.")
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

    print("Lenovo EnergyDrv read-only probe")
    print(f"Device: {DEVICE_PATH}")
    print(f"IOCTL: 0x{IOCTL_READ_EC_DATA:08X} (read-only EC data)")
    print(f"EC selector: {EC_READ_SELECTOR_FAN} -> command 0x{EC_COMMAND_R_FAN:02X} (R_FAN)")
    print("No fan mode change/write IOCTL will be sent.")

    handle = create_file(
        DEVICE_PATH,
        GENERIC_READ,
        0,  # preserve the access pattern used by the reference utility
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    invalid_handle = ctypes.c_void_p(-1).value
    if handle == invalid_handle:
        error = ctypes.get_last_error()
        print(f"CreateFile failed: WinError {error}: {ctypes.FormatError(error).strip()}")
        print("The VPC driver may not expose \\\\.\\EnergyDrv on this model.")
        return 2

    try:
        request = wintypes.DWORD(EC_READ_SELECTOR_FAN)
        response = wintypes.DWORD(0)
        bytes_returned = wintypes.DWORD(0)

        ok = device_io_control(
            handle,
            IOCTL_READ_EC_DATA,
            ctypes.byref(request),
            ctypes.sizeof(request),
            ctypes.byref(response),
            ctypes.sizeof(response),
            ctypes.byref(bytes_returned),
            None,
        )

        if not ok:
            error = ctypes.get_last_error()
            print(f"Read-only EC query failed: WinError {error}: {ctypes.FormatError(error).strip()}")
            return 3

        print("R_FAN read: SUCCESS")
        print(f"Bytes returned: {bytes_returned.value}")
        print(f"Fan-mode code: {response.value} (0x{response.value:08X})")
        print("This is the EC fan-mode/status code, not RPM or PWM percentage.")
        print("The upstream Linux interface accepts 0, 1, 2, and 4 for writes;")
        print("it does not assign names to each numeric state in this driver.")
        print("No fan settings were changed.")
        return 0
    finally:
        close_handle(handle)


if __name__ == "__main__":
    raise SystemExit(main())
