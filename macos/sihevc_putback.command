#!/bin/bash
# A7S III (firmware 5.01): put HEVC All-Intra XAVC S-I 4K (Q20) back to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply sihevc-putback "$@"
