#!/bin/bash
# A7S III (firmware 5.01): read-only check (d43) for De-Squeeze AF box fix (desqueeze_af_s3_v1). OFFLINE-EMULATED ONLY - NOT YET RUN ON PHYSICAL HARDWARE.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply desqueeze-af-check "$@"
