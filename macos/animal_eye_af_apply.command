#!/bin/bash
# A7S III (firmware 5.01): enable Animal Eye AF in video (A16, A19; emulated, NOT RUN on a camera yet).
# WRITES into the camera's memory (not firmware, not settings). Dial on stills. A cold boot (battery out for 10 seconds) returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply animal-eye-af "$@"
