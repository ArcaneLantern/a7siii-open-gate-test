#!/bin/bash
# A7S III (firmware 5.01): De-Squeeze AF & Tracking box fix (desqueeze_af_s3_v1). OFFLINE-EMULATED ONLY - NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's volatile RAM only (95 sites). Put back with desqueeze_af_putback or a 10-second battery pull.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply desqueeze-af "$@"
