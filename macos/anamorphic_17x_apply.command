#!/bin/bash
# A7S III (firmware 5.01): Anamorphic 1.7x ratio slot 5 (anamorphic_17x_s3_v1). OFFLINE-EMULATED ONLY - NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's volatile RAM only (65 sites). Put back with anamorphic_17x_putback or a 10-second battery pull.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply anamorphic-17x "$@"
