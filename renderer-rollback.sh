#!/bin/sh
# Restore only the explicit renderer backup, with checksum/CAS checks.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: renderer-rollback.sh /absolute/path/to/renderer/backup-TIMESTAMP' >&2
    exit 2
fi
exec "${MACSHELL_PLASMA_PYTHON:-python3}" "$source_dir/packaging/renderer.py" rollback "$1"
