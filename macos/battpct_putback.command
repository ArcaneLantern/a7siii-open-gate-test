#!/bin/bash
# A7S III (ILCE-7SM3, firmware 5.01): restore stock non-InfoLITHIUM battery % suppression and caution checks (appFw.so).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply battpct-putback "$@"
