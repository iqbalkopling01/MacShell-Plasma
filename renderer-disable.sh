#!/bin/sh
# TTY-safe: no D-Bus, compositor restart or desktop process is required.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "${MACSHELL_PLASMA_PYTHON:-python3}" "$source_dir/packaging/renderer.py" disable "$@"
