#!/bin/bash
# A7S III (ILCE-7SM3, firmware 5.01): restore the stock Focus Magnifier Bright Monitoring exclusion in appFw.so.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply brightmag-putback "$@"
