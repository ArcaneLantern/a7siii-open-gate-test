#!/bin/bash
# A7S III (firmware 5.01): put back 4-Axis Anamorphic IBIS Roll Lock (r17: restore stock 5-axis IBIS).
# OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ibis-roll-lock-putback "$@"
