#!/bin/bash
# A7S III (firmware 5.01): read-only check (d46) for Anamorphic 1.7x ratio (anamorphic_17x_s3_v1). OFFLINE-EMULATED ONLY - NOT YET RUN ON PHYSICAL HARDWARE.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply anamorphic-17x-check "$@"
