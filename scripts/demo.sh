#!/bin/sh
# Open the local Relate-backed web explorer.
set -eu
cd "$(dirname "$0")/.."
export RELATE_BIN="${RELATE_BIN:-$(command -v relate || true)}"
if [ ! -f graph/support.rl ]; then
  python3 -m triage_graph build --db graph/support.rl
fi
echo "Explorer running at http://localhost:8765  (Ctrl+C to stop)"
python3 -m web.app --db graph/support.rl --port 8765
