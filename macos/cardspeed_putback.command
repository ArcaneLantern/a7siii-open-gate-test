#!/bin/bash
# A7S III (firmware 5.01): put the card-speed step (cardspeed_off_s3_v1) back to stock (F20).
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) also returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply cardspeed-putback "$@"
