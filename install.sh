#!/bin/sh
# Plasma-only entry point.
exec sh "$(dirname "$0")/install-plasma.sh" "$@"
