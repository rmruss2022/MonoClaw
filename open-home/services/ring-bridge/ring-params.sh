#!/bin/sh
# Hold the ring to fast connection parameters, on whichever adapter owns it.
#
# The ring asks BlueZ for interval 120 ms / latency 4 / supervision 5000 ms a
# moment after connecting, and BlueZ agrees. Latency 4 is the part that bites:
# the ring may skip four connection events, so the real silence window is
# interval x 5 = 600 ms, against a default supervision timeout of 420 ms. The
# link drops and the ring never advertises again, which is exactly the
# "the Pi cannot connect" symptom. iOS counters this; BlueZ has no equivalent,
# so it has to be done explicitly and continuously.
#
# The previous version of this script hardcoded ADAPTER=hci1. hci1 is the USB
# dongle; BlueZ's default controller is hci0, and hci0 sees 14 BLE devices
# where hci1 sees 3. So the tuned adapter was neither the one in use nor the
# one with working reception. This one finds the adapter that actually holds
# the connection instead of assuming.
set -u
ADDR="${RING_ADDR:-32:32:46:31:E4:02}"
MIN=12          # 15.0 ms
MAX=24          # 30.0 ms
LATENCY=0       # no skipped events; this matters as much as the timeout
TIMEOUT=1600    # 16 s

log() { echo "$(date '+%H:%M:%S') $*"; }
log "holding $ADDR at ${MIN}-${MAX} (x1.25ms) latency $LATENCY timeout ${TIMEOUT}"

last=""
while true; do
  found=""
  for A in /sys/class/bluetooth/hci*; do
    [ -e "$A" ] || continue
    H=$(basename "$A")
    # debugfs defaults apply to NEW connections; set them on every adapter so
    # a reconnect does not start slow before the lecup below catches it.
    for k in supervision_timeout:$TIMEOUT conn_min_interval:$MIN conn_max_interval:$MAX conn_latency:$LATENCY; do
      f="/sys/kernel/debug/bluetooth/$H/${k%%:*}"
      [ -w "$f" ] && [ "$(cat "$f" 2>/dev/null)" != "${k##*:}" ] && echo "${k##*:}" > "$f" 2>/dev/null
    done
    HANDLE=$(hcitool -i "$H" con 2>/dev/null | grep -i "$ADDR" | grep -oE 'handle [0-9]+' | awk '{print $2}' | head -1)
    if [ -n "${HANDLE:-}" ]; then
      found="$H"
      hcitool -i "$H" lecup --handle "$HANDLE" --min "$MIN" --max "$MAX" \
        --latency "$LATENCY" --timeout "$TIMEOUT" >/dev/null 2>&1
    fi
  done
  if [ "$found" != "$last" ]; then
    [ -n "$found" ] && log "ring connected on $found, holding params" \
                    || log "ring not connected; params pre-set on all adapters"
    last="$found"
  fi
  sleep 1
done
