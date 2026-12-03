#!/bin/bash
# A7S III (firmware 5.01): scoped 3:2 NRT XML sidecar + Long-GOP AVC level fix (xml3x2_s3_v1).
# OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III; identical mechanism hardware-proven on ZV-E1 2.02).
# WRITES into the camera's memory (not firmware, not settings). Fixes M01.XML VideoLayout and Long-GOP AVC level for open-gate clips only; stock 1080p/720p/16:9 untouched.
# Has its own read-only check (X36) first, then writes cave + AVC level + hook LAST (X37). Put back with xml3x2_putback or a 10-second battery pull.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply xml3x2 "$@"
