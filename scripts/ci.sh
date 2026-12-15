#!/usr/bin/env bash
# Local CI entry point: same commands as the test matrix.
#   bash scripts/ci.sh
set -euo pipefail
cd "$(dirname "$0")/.."

pytest -q -m "not slow"
pytest -q -m slow tests/test_mobile_manipulation.py
python datasets/biospatial-labware/scripts/build_catalog.py
python datasets/biospatial-labware/scripts/validate_catalog.py
