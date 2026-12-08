#!/usr/bin/env bash
set -euo pipefail

# Keep the old entry point while using the cross-platform setup script.
exec python scripts/dev_setup.py "$@"
