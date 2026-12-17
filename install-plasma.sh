#!/bin/sh
# The Plasma installer is deliberately independent of the upstream install.sh.
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
exec python3 "$repo_dir/packaging/install.py" "$@"
