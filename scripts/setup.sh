#!/bin/sh
# One-time setup: install Relate + pytest, then build graph/support.rl.
set -eu
cd "$(dirname "$0")/.."

if ! command -v relate >/dev/null 2>&1; then
  echo "Installing Relate CLI..."
  curl -sSfL https://relatedb.ai/install.sh | bash
  export PATH="$HOME/.local/bin:$PATH"
fi
export RELATE_BIN="${RELATE_BIN:-$(command -v relate)}"
python3 -m pip install pytest --quiet
python3 -m triage_graph build --db graph/support.rl
echo "Setup complete. Run scripts/demo.sh or: python3 -m pytest -q"
