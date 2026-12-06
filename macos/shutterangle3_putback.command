#!/bin/bash
# A7S III (firmware 5.01): put back Shutter Angle 3 (shutterangle3_s3_v1, u38). Restores 14 hooks first, then zeroes cave.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply shutterangle3-putback "$@"
