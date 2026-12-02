#!/usr/bin/env bash
# Single validation entry point: CI runs this same script.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo 'uv is required: https://docs.astral.sh/uv/' >&2; exit 1; }
[ -f uv.lock ] || { echo 'uv.lock is missing: run `uv lock` and commit it' >&2; exit 1; }
uv sync --frozen --extra processing
uv run --frozen pre-commit run --all-files
uv run --frozen pytest
