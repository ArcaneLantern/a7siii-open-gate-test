#!/bin/bash
# A7S III (firmware 5.01): put back De-Squeeze AF box fix (desqueeze_af_s3_v1). Restores hooks and zeroes cave (d45).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply desqueeze-af-putback "$@"
