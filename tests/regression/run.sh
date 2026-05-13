#!/usr/bin/env bash
# Wrapper for tests/regression/check_layout_alignment.py.
# Defaults MINERU_API_URL=http://localhost:8010; pass through any flags.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export MINERU_API_URL="${MINERU_API_URL:-http://localhost:8010}"

exec python3 "${SCRIPT_DIR}/check_layout_alignment.py" "$@"
