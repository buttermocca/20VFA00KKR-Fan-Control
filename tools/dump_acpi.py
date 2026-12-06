from __future__ import annotations

import ctypes
from collections import Counter
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
import sys
import zipfile

ACPI_PROVIDER = 0x41435049  # 'ACPI'


def fourcc(value: int) -> str:
    return value.to_bytes(4, "little", signed=False).decode("ascii", errors="replace")


def main() -> int:
    if sys.platform != "win32":
        print("This utility is for Windows 11 only.", file=sys.stderr)
        return 1

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    enum_tables = kernel32.EnumSystemFirmwareTables
    enum_tables.argtypes = [wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    enum_tables.restype = wintypes.UINT

    get_table = kernel32.GetSystemFirmwareTable
    get_table.argtypes = [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    get_table.restype = wintypes.UINT

    required = enum_tables(ACPI_PROVIDER, None, 0)
    if not required:
        raise ctypes.WinError(ctypes.get_last_error())
    raw_ids = (ctypes.c_ubyte * required)()
    returned = enum_tables(ACPI_PROVIDER, ctypes.cast(raw_ids, ctypes.c_void_p), required)
    if not returned:
        raise ctypes.WinError(ctypes.get_last_error())

    count = returned // ctypes.sizeof(wintypes.DWORD)
    identifiers = (wintypes.DWORD * count).from_buffer(raw_ids)
    table_ids = [int(value) for value in identifiers]
    signature_counts = Counter(fourcc(value) for value in table_ids)
    output_dir = Path(__file__).resolve().parents[1] / "acpi_dump_20vf"
    output_dir.mkdir(parents=True, exist_ok=True)

    saved: list[tuple[str, int]] = []
    seen: set[str] = set()
    for identifier in table_ids:
        signature = fourcc(identifier)
        if signature in seen:
            continue
        seen.add(signature)

        size = get_table(ACPI_PROVIDER, identifier, None, 0)
        if not size:
            continue
        buffer = (ctypes.c_ubyte * size)()
        actual = get_table(
            ACPI_PROVIDER,
            identifier,
            ctypes.cast(buffer, ctypes.c_void_p),
            size,
        )
        if not actual:
            continue
        payload = bytes(buffer[:actual])
        if len(payload) < 36:
            continue
        safe_sig = "".join(ch if ch.isalnum() else "_" for ch in signature)
        filename = f"{safe_sig}.aml" if signature in {"DSDT", "SSDT"} else f"{safe_sig}.dat"
        (output_dir / filename).write_bytes(payload)
        saved.append((filename, actual))

    if not saved:
        print("No ACPI tables could be retrieved.", file=sys.stderr)
        return 2

    manifest = [
        "ThinkBook 14 G2 ARE ACPI table dump",
        f"Created: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "Method: Windows EnumSystemFirmwareTables / GetSystemFirmwareTable",
        "Windows API limitation: GetSystemFirmwareTable returns only the first table for duplicate signatures.",
        "Enumerated table signature counts:",
    ]
    manifest.extend(f"{signature}\t{amount} occurrence(s)" for signature, amount in sorted(signature_counts.items()))
    manifest.append("")
    manifest.extend(f"{name}\t{size} bytes" for name, size in saved)
    (output_dir / "MANIFEST.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive = output_dir.parent / f"ThinkBook_20VF_ACPI_{stamp}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(output_dir.iterdir()):
            if path.is_file():
                zf.write(path, arcname=path.name)

    print(f"Enumerated {len(table_ids)} ACPI table ID(s); unique signatures: {len(signature_counts)}")
    for signature, amount in sorted(signature_counts.items()):
        suffix = f" x{amount}" if amount > 1 else ""
        print(f"  {signature}{suffix}")
    print(f"Retrieved {len(saved)} table payload(s) (first occurrence per signature only):")
    for name, size in saved:
        print(f"  {name}: {size:,} bytes")
    print(f"ZIP: {archive}")
    print("No ACPI methods or EC registers were written or invoked.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as exc:
        print(f"ACPI dump failed: {exc}", file=sys.stderr)
        raise SystemExit(3)
