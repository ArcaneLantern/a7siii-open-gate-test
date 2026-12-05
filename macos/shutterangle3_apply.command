#!/bin/bash
# A7S III (firmware 5.01): Shutter Angle 3 (shutterangle3_s3_v1). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's memory (not firmware, not settings). Read-only check (u36) first, then cave + 14 hooks (u37).
# Put back with shutterangle3_putback or a 10-second battery pull.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply shutterangle3 "$@"
