#!/bin/bash
# A7S III (firmware 5.01): put back Anamorphic 1.7x ratio (anamorphic_17x_s3_v1). Restores hooks/SetDeSqueeze and zeroes cave (d48).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply anamorphic-17x-putback "$@"
