#!/bin/bash
# A7S III (firmware 5.01): card-speed check off for movie recording (cardspeed_off_s3_v1: 2 NOPs in libmpr.so RateCheck::GetMediaTransferRateInh).
# OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III 5.01; port of hardware-proven ZV-E1 #32 / FX30 step).
# WRITES into the camera's memory (not firmware, not settings). Independent of open-gate states. Has its own read-only check (F18) first.
# Risk: if a card cannot keep up, recording stops and the clip can be lost. Put back with cardspeed_putback or a 10-second cold boot.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply cardspeed "$@"
