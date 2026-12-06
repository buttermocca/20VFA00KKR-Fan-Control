from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

# Reverse-engineered read-state request used by the public Lenovo-Fan-Control
# project. This probe deliberately does NOT send its write/control IOCTL.
IOCTL_READ_FAN_STATE = 0x831020C4
READ_STATE_SELECTOR = 14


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
    print(f"IOCTL: 0x{IOCTL_READ_FAN_STATE:08X} (read-state request only)")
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
        request = wintypes.DWORD(READ_STATE_SELECTOR)
        response = wintypes.DWORD(0)
        bytes_returned = wintypes.DWORD(0)

        ok = device_io_control(
            handle,
            IOCTL_READ_FAN_STATE,
            ctypes.byref(request),
            ctypes.sizeof(request),
            ctypes.byref(response),
            ctypes.sizeof(response),
            ctypes.byref(bytes_returned),
            None,
        )

        if not ok:
            error = ctypes.get_last_error()
            print(f"Read-state IOCTL failed: WinError {error}: {ctypes.FormatError(error).strip()}")
            return 3

        print("Read-state IOCTL: SUCCESS")
        print(f"Bytes returned: {bytes_returned.value}")
        print(f"Raw state value: {response.value} (0x{response.value:08X})")
        print("This raw value is not an RPM or a percentage.")
        print("No fan settings were changed.")
        return 0
    finally:
        close_handle(handle)


if __name__ == "__main__":
    raise SystemExit(main())
