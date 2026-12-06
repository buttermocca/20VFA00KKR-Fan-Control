from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes


DEVICE_PATH = r"\\.\EnergyDrv"
GENERIC_READ = 0x80000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

# ACPIVPC IOCTL dispatches this request to the ACPI method named "DYTC".
# Per the Linux Lenovo DYTC implementation, command 0 is QUERY (read-only).
IOCTL_DYTC = 0x8310213C
DYTC_CMD_QUERY = 0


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

    print("Lenovo DYTC read-only query")
    print(f"Device: {DEVICE_PATH}")
    print(f"IOCTL: 0x{IOCTL_DYTC:08X}")
    print(f"DYTC command: {DYTC_CMD_QUERY} (QUERY; no profile change)")
    print("No SET, RESET, fan-control, or EC-write request will be sent.")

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
        print("ACPIVPC may not expose \\\\.\\EnergyDrv on this system.")
        return 2

    try:
        request = wintypes.DWORD(DYTC_CMD_QUERY)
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
            win_error("DYTC query failed")
            return 3

        raw = response.value
        enabled = bool((raw >> 8) & 0x1)
        subrevision = (raw >> 16) & 0xFFF
        revision = (raw >> 28) & 0xF

        print("DYTC query: SUCCESS")
        print(f"Bytes returned: {bytes_returned.value}")
        print(f"Raw status: 0x{raw:08X}")
        print(f"DYTC enabled bit: {int(enabled)}")
        print(f"DYTC revision field: {revision}")
        print(f"DYTC subrevision field: {subrevision}")
        print(
            "Interpretation: bit layout follows the upstream Lenovo DYTC "
            "implementation; this ThinkBook firmware's support still needs "
            "to be confirmed from the returned values."
        )
        print("No settings were changed.")
        return 0
    finally:
        close_handle(handle)


if __name__ == "__main__":
    raise SystemExit(main())
