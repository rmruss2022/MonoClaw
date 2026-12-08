#!/usr/bin/env bash
# ./build.sh                 compile
# ./build.sh /dev/cu.usbserial-0001   compile and upload
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
FQBN="esp32:esp32:esp32"
# arduino-cli size-checks against the boards.txt menu, not the partition
# table it actually uses, so tell it the truth or an oversized sketch builds
# clean and then overruns.
APP_MAX=4001792   # 0x3D0000, must match app0 in partitions.csv
arduino-cli compile --fqbn "$FQBN" --build-property "upload.maximum_size=$APP_MAX" .
if [ -n "${1:-}" ]; then
  # Upload collides with the running sketch roughly one time in two; retry.
  for i in 1 2 3; do
    arduino-cli upload -p "$1" --fqbn "$FQBN" . && exit 0
    echo "retry $i"; sleep 2
  done
  exit 1
fi
