#!/bin/bash
# A7S III (firmware 5.01): 4-Axis Anamorphic IBIS Roll Lock (r16: disable Roll axis compensation, preserve Pitch/Yaw/X/Y).
# OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ibis-roll-lock "$@"
