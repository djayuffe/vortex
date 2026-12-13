#!/bin/sh
# Run the standalone PAL Vortex disk with both SID chips enabled.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
name=Out_of_This_World_Vortex_Fullscreen.d64
disk=$here/$name
if [ ! -f "$disk" ]; then
    disk=$here/../build/$name
fi
if [ ! -f "$disk" ]; then
    printf '%s\n' 'Vortex disk image missing. Build it with make vortex.' >&2
    exit 1
fi
vice=${X64:-x64sc}
if ! command -v "$vice" >/dev/null 2>&1; then
    printf '%s\n' 'x64sc not found. Set X64 to the full path to your VICE x64sc.' >&2
    exit 1
fi
exec "$vice" -pal -sound -soundoutput 2 -sidenginemodel 257 \
    -sidextra 1 -sid2address 54304 -drive8type 1541 \
    +drive8truedrive -virtualdev8 +autostart-handle-tde "$@" -autostart "$disk"
