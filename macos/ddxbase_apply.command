#!/bin/bash
# A7S III (firmware 5.01): open-gate dead/hot-pixel fix (ddxbase_s3_v1). OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III).
# WRITES into the camera's memory (not firmware, not settings). Redirects open-gate 0x8c0/0x28c0/0x820/0x2820 defect-pixel lookup to Sony's full-sensor 0x8000 BASE list.
# Has its own read-only check (B15) first, then atomic cave (E16) and single commit word (B16). Put back with ddxbase_putback or a 10-second battery pull.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ddxbase "$@"
