#!/usr/bin/env bash
set -euo pipefail

echo "ThinkBook 20VF Linux read-only Lenovo control probe"
echo "This script only reads sysfs attributes; it never writes fan or DYTC modes."
echo

if ! grep -q '^ideapad_laptop ' /proc/modules; then
    echo "ideapad_laptop is not currently listed in /proc/modules."
    echo "On a native Ubuntu Live session, load it with:"
    echo "  sudo modprobe ideapad_laptop"
    echo "Then run this script again."
    exit 2
fi

echo "Loaded module:"
grep '^ideapad_laptop ' /proc/modules || true
echo

mapfile -t fan_files < <(find /sys/devices/platform -type f -name fan_mode -print 2>/dev/null | sort)
if (("${#fan_files[@]}" == 0)); then
    echo "No fan_mode sysfs attribute is currently exposed."
    echo "This can mean the platform driver did not bind or its R_FAN probe failed."
else
    echo "fan_mode attributes:"
    for file in "${fan_files[@]}"; do
        printf '  %s = ' "$file"
        cat "$file"
    done
fi

echo
profile_files=()
for candidate in /sys/firmware/acpi/platform_profile /sys/devices/platform/*/platform_profile; do
    if [[ -f "$candidate" ]]; then
        profile_files+=("$candidate")
    fi
done

if (("${#profile_files[@]}" == 0)); then
    echo "No platform_profile sysfs attribute found."
else
    echo "DYTC/platform_profile attributes:"
    for file in "${profile_files[@]}"; do
        printf '  %s = ' "$file"
        cat "$file"
        sibling="${file%/*}/platform_profile_choices"
        if [[ -f "$sibling" ]]; then
            printf '  choices = '
            cat "$sibling"
        fi
    done
fi

echo
echo "Probe complete. No settings were changed."
