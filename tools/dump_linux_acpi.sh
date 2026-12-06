#!/usr/bin/env bash
set -euo pipefail

TABLE_ROOT="/sys/firmware/acpi/tables"
if [[ ! -d "$TABLE_ROOT" ]]; then
    echo "ACPI sysfs table directory is not available: $TABLE_ROOT" >&2
    echo "Run this from a Linux live session booted directly on the ThinkBook, not inside WSL." >&2
    exit 1
fi

STAMP="$(date +%Y%m%d_%H%M%S)"
ARCHIVE="$HOME/ThinkBook_20VF_ACPI_Linux_$STAMP.tar.gz"
STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT

sudo cp -a "$TABLE_ROOT/." "$STAGING/"
sudo chown -R "$(id -u):$(id -g)" "$STAGING"

{
    echo "ThinkBook 14 G2 ARE / 20VF ACPI table dump"
    echo "Created: $(date --iso-8601=seconds)"
    echo "Source: $TABLE_ROOT"
    echo "Method: read-only Linux ACPI sysfs files"
    echo "No ACPI methods or EC registers were invoked."
    echo
    find "$STAGING" -type f ! -name "MANIFEST.txt" -printf '%P\t%s bytes\n' | sort
} > "$STAGING/MANIFEST.txt"

tar -czf "$ARCHIVE" -C "$STAGING" .

echo "ACPI table dump created:"
echo "$ARCHIVE"
echo
echo "Table file inventory:"
cat "$STAGING/MANIFEST.txt"
echo
echo "This includes DSDT and every SSDT file exposed by the running Linux kernel."
