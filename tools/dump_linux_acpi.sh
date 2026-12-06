#!/usr/bin/env bash
set -euo pipefail

TABLE_ROOT="/sys/firmware/acpi/tables"
if [[ ! -d "$TABLE_ROOT" ]]; then
    echo "ACPI sysfs table directory is not available: $TABLE_ROOT" >&2
    echo "Run this from a Linux live session booted directly on the ThinkBook, not inside WSL." >&2
    exit 1
fi

STAMP="$(date +%Y%m%d_%H%M%S)"
ARCHIVE="$HOME/ThinkBook_20VF_ACPI_Linux_\${STAMP}.tar.gz"
MANIFEST="$(mktemp)"

{
    echo "ThinkBook 14 G2 ARE / 20VF ACPI table dump"
    echo "Created: $(date --iso-8601=seconds)"
    echo "Source: $TABLE_ROOT"
    echo "Method: read-only Linux ACPI sysfs files"
    echo "No ACPI methods or EC registers were invoked."
    echo
    find "$TABLE_ROOT" -type f -printf '%P\t%s bytes\n' | sort
} > "$MANIFEST"

sudo tar -czf "$ARCHIVE" -C "$TABLE_ROOT" .
sudo chown "$(id -u):$(id -g)" "$ARCHIVE"

echo "ACPI table dump created:"
echo "$ARCHIVE"
echo
echo "Table file inventory:"
cat "$MANIFEST"
rm -f "$MANIFEST"
echo
echo "This includes DSDT and every SSDT file exposed by the running Linux kernel."
