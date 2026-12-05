#!/bin/bash
# A7S III (ILCE-7SM3, firmware 5.01): unlock third-party battery % and skip repeated #0x462 cautions (appFw.so, volatile RAM only).
# Offline-emulated only (not yet tested on physical hardware). Cold boot (battery out 10s) restores stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply battpct "$@"
