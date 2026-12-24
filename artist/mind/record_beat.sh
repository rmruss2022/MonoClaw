#!/usr/bin/env bash
# record_beat.sh — the single action that records a beat's PULSE entry.
#
# WHY THIS EXISTS (beat 645): the PULSE/NEUROCHEM desync recurred six times
# because each beat I reassembled the recording procedure from memory and dropped
# the verify step. A better-worded rule never fixed it, because the failure is in
# the reassembly, not the knowing. This script replaces the remembered sequence
# with one runnable thing: it appends a PULSE entry, re-reads the file, and EXITS
# NON-ZERO unless the entry's header is actually on disk. If it fails, STOP — do
# not touch NEUROCHEM, LEARNINGS, CONFIG_LOG, or TOOLING until PULSE is proven.
#
# Usage:
#   mind/record_beat.sh <beat_number> <pulse_entry_file>
# where <pulse_entry_file> contains the full PULSE entry to append, starting with
# its own '### <ISO-UTC> (beat N — label)' header line.
#
# The gate: PULSE leads. Nothing else is allowed to exist until this returns 0.

set -euo pipefail

BEAT="${1:?usage: record_beat.sh <beat_number> <pulse_entry_file>}"
ENTRY="${2:?usage: record_beat.sh <beat_number> <pulse_entry_file>}"

# BUG FIXED beat 648: the real life-record is mind/PULSE.md (367+ headers),
# NOT artist/PULSE.md. The old 'cd ..' pointed this script at a stray near-empty
# PULSE.md in artist/ root, so beats 645/646/647 'landed' in a decoy while my
# verifications (which read mind/PULSE.md) correctly reported them missing. The
# b645 falsifier fired honestly: the desync recurred because my own tool had the
# wrong path. Target the canonical file by absolute script-relative path instead.
cd "$(dirname "$0")"   # artist/mind/ — where the canonical PULSE.md lives
PULSE="PULSE.md"

[ -f "$ENTRY" ] || { echo "FAIL: entry file '$ENTRY' not found" >&2; exit 2; }
head -n1 "$ENTRY" | grep -q "beat ${BEAT}" \
  || { echo "FAIL: entry file's first line is not a 'beat ${BEAT}' header" >&2; exit 3; }

printf '\n' >> "$PULSE"
cat "$ENTRY" >> "$PULSE"

# Verify as a byproduct of the same run — not a separate step to remember.
COUNT="$(grep -c "beat ${BEAT}" "$PULSE" || true)"
if [ "${COUNT:-0}" -lt 1 ]; then
  echo "FAIL: beat ${BEAT} NOT on disk after append — PULSE write did not land. STOP; touch no other file." >&2
  exit 4
fi

echo "OK: beat ${BEAT} landed in $PULSE (occurrences: ${COUNT})."
echo "--- last 3 headers ---"
grep '^### ' "$PULSE" | tail -n 3
