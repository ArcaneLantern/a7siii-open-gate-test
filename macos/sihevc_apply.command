#!/bin/bash
# A7S III (firmware 5.01): apply HEVC All-Intra XAVC S-I 4K at 3840x2560 (Q19; offline-emulated only, NOT yet run on physical A7S III hardware).
# Stack after 3840x2560 open gate (L19) or use s3_apply.py apply --sihevc.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply sihevc "$@"
