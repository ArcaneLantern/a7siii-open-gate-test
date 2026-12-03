#!/bin/bash
# A7S III (firmware 5.01): put back the scoped 3:2 XML sidecar + AVC level fix (xml3x2_s3_v1). Restores hook first, then AVC level and cave (X38).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply xml3x2-putback "$@"
