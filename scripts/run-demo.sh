#!/usr/bin/env bash
# =============================================================================
# scripts/run-demo.sh
#
# Usage:
#   ./scripts/run-demo.sh <SHUTTLE_CONFIG_PATH>
#   SHUTTLE_CONFIG_PATH=/path/to/config.json ./scripts/run-demo.sh
#
# Arguments:
#   SHUTTLE_CONFIG_PATH  Path to the QArray shuttle configuration JSON file
#                        (can be relative or absolute; required via $1 or env).
#
# Orchestrates the end-to-end measurement roundtrip:
#   1. Generates the 3-part hardware setup (qarray_device, device_layout, hub_config).
#   2. Starts NATS message broker (via docker or local binary).
#   3. Starts instrument-hub with the generated config and QArray plugin.
#   4. Executes the Falcon bootstrap (libs/bootstrapper/bootstrapper.fal).
#   5. Shuts down background services cleanly on exit.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

SETUP_DIR="$DEMO_ROOT/generated-qarray-configs/demo"
HUB_WORKDIR="/tmp/falcon-hub"
HUB_LOG="/tmp/falcon-hub.log"
NATS_PORT=4222
NATS_HOST="127.0.0.1"

# Cleans the state at the beginning
rm -rf -- "$HUB_WORKDIR" "$HUB_LOG"

mkdir -p "$SETUP_DIR" "$HUB_WORKDIR"

echo "=========================================================="
echo " 1. Generating Device & Hub Configurations"
echo "=========================================================="
PYTHON_BIN="${PYTHON_BIN:-$(if [[ -x "$DEMO_ROOT/venv/bin/python" ]]; then echo "$DEMO_ROOT/venv/bin/python"; else echo "python3"; fi)}"

# Assign the first argument to SHUTTLE_CONFIG_PATH (falling back safely under set -u)
SHUTTLE_CONFIG_PATH="${1:-${SHUTTLE_CONFIG_PATH:-}}"

# Check if the variable is empty OR if the file does not exist
if [[ -z "$SHUTTLE_CONFIG_PATH" || ! -f "$SHUTTLE_CONFIG_PATH" ]]; then
  echo "Error: Shuttle config file '${SHUTTLE_CONFIG_PATH}' is missing or does not exist." >&2
  echo "Usage: $0 <SHUTTLE_CONFIG_PATH>" >&2
  exit 1
fi

# Resolve to an absolute path so relative paths remain valid inside falcon-run
SHUTTLE_CONFIG_PATH="$(realpath "$SHUTTLE_CONFIG_PATH")"

echo "Using shuttle config: $SHUTTLE_CONFIG_PATH"

N_DOTS=$("$PYTHON_BIN" -c "
import json, sys
data = json.load(open(sys.argv[1]))
print(data['device']['geometry']['n_dots'])
" "$SHUTTLE_CONFIG_PATH")

SEED=$("$PYTHON_BIN" -c "
import json, sys
data = json.load(open(sys.argv[1]))
seed = data['device']['generation'].get('seed')
print(seed if seed is not None else 42)
" "$SHUTTLE_CONFIG_PATH")

# Validate both values are integers before running the generator
if [[ ! "$N_DOTS" =~ ^[0-9]+$ || ! "$SEED" =~ ^[0-9]+$ ]]; then
  echo "Error: Invalid n_dots ('$N_DOTS') or seed ('$SEED') in $SHUTTLE_CONFIG_PATH" >&2
  exit 1
fi

RUN_FILE="${RUN_FILE:-$DEMO_ROOT/libs/bootstrapper/bootstrapper.fal}"
"$PYTHON_BIN" "$DEMO_ROOT/scripts/generate_device_config.py" \
  --shuttle-config "$SHUTTLE_CONFIG_PATH" \
  --working-dir "$HUB_WORKDIR" \
  --output-dir "$SETUP_DIR"

# instrument-script-server truncates connection.custom at 127 chars; use a short path in $HUB_WORKDIR
cp "$SETUP_DIR/qarray_device.yaml" "$HUB_WORKDIR/qarray_device.yaml"
sed -i "s|custom: .*|custom: $HUB_WORKDIR/qarray_device.yaml}|" "$SETUP_DIR/qarray_inst.yaml"

# Validate generated hub config against schema
LD_LIBRARY_PATH="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib:${LD_LIBRARY_PATH:-}" \
  "$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/bin/validate-hub" "$SETUP_DIR/hub_config.yaml"

cleanup() {
  echo ""
  echo "=========================================================="
  echo " Cleaning up background services..."
  echo "=========================================================="
  if [[ -n "${HUB_PID:-}" ]] && kill -0 "$HUB_PID" 2>/dev/null; then
    echo "Stopping instrument-hub (PID $HUB_PID)..."
    kill "$HUB_PID" 2>/dev/null || true
    wait "$HUB_PID" 2>/dev/null || true
  fi
  if pkill -x instrument-script-server 2>/dev/null; then
    echo "Stopped instrument-script-server."
  fi
  echo "✅ Cleanup complete."
}
trap cleanup EXIT

# Ensure no stale simulator daemon is attached from a previous device config
pkill -x instrument-script-server 2>/dev/null || true

echo "=========================================================="
echo " 3. Launching instrument-hub"
echo "=========================================================="
HUB_CONFIG="$SETUP_DIR/hub_config.yaml"
export INSTRUMENT_SCRIPT_SERVER_RPC_PORT=8555
export NATS_URL="nats://$NATS_HOST:$NATS_PORT"
VCPKG_BIN="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/bin"
VCPKG_LIB="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib"
export PATH="$VCPKG_BIN:$DEMO_ROOT/venv/bin:$PATH"
export LD_LIBRARY_PATH="$VCPKG_LIB:${LD_LIBRARY_PATH:-}"
export PYTHONPATH="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/share/falcon-qarray-device:$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib/python3.12:$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib/python3.12/lib-dynload:$DEMO_ROOT/venv/lib/python3.12/site-packages:${PYTHONPATH:-}"

ISS_BIN="${ISS_BIN:-$(command -v instrument-script-server 2>/dev/null || echo "/opt/falcon/bin/instrument-script-server")}"
LIB_DIR="${ISS_LIB_PATH:-$VCPKG_LIB}"
HUB_BIN="${HUB_BIN:-$(command -v instrument-hub 2>/dev/null || echo "/opt/falcon/bin/instrument-hub")}"

if "$HUB_BIN" --help 2>&1 | grep -qE '^\s+start\b'; then
  "$HUB_BIN" start \
    --hub-config "$HUB_CONFIG" \
    --iss-binary "$ISS_BIN" \
    --iss-lib-path "$LIB_DIR" \
    --instrument-server-port 8555 \
    --working-dir "$HUB_WORKDIR" >"$HUB_LOG" 2>&1 &
else
  "$HUB_BIN" --config "$HUB_CONFIG" >"$HUB_LOG" 2>&1 &
fi
HUB_PID=$!
sleep 4

if ! kill -0 "$HUB_PID" 2>/dev/null; then
  echo "❌ Error: instrument-hub failed to start. Logs:"
  cat "$HUB_LOG"
  exit 1
fi
echo "✅ instrument-hub running with QArray plugin (PID $HUB_PID)."

echo "=========================================================="
echo " 4. Running Falcon"
echo "=========================================================="
FALCON_LIB="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib"
export LD_LIBRARY_PATH="$FALCON_LIB:${LD_LIBRARY_PATH:-}"
export FALCON_LIBRARY_PATH="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/share/falcon"
falcon-run Bootstrapper "$RUN_FILE" \
  --param shuttleConfigPath="$SHUTTLE_CONFIG_PATH"
echo "✅ Falcon ran successfully!"

echo "=========================================================="
echo " 5. Exporting measurements"
echo "=========================================================="

DEMO_DIR="$(dirname "$SHUTTLE_CONFIG_PATH")"
HUB_WORKDIR="$HUB_WORKDIR" \
  "$DEMO_ROOT/scripts/export-demo-measurements.sh" \
  "$DEMO_DIR"

echo "✅ Measurements exported successfully!"

echo "=========================================================="
echo " 6. Generating publication figures"
echo "=========================================================="

"$DEMO_ROOT/scripts/plot-demo-measurements.sh" \
  "$DEMO_DIR"

echo "✅ Publication figures generated successfully!"

echo ""
echo "=========================================================="
echo " Demonstration completed successfully"
echo "=========================================================="
echo "Demo:    $DEMO_DIR"
echo "Data:    $DEMO_DIR/measured-output"
echo "Figures: $DEMO_DIR/pretty-plot"
