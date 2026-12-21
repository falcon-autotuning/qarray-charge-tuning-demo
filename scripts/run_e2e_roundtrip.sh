#!/usr/bin/env bash
# =============================================================================
# scripts/run_e2e_roundtrip.sh
#
# Orchestrates the end-to-end measurement roundtrip:
#   1. Generates the 3-part hardware setup (qarray_device, device_layout, hub_config).
#   2. Starts NATS message broker (via docker or local binary).
#   3. Starts instrument-hub with the generated config and QArray plugin.
#   4. Executes the Falcon test suite (tests/test_find_blips.fal).
#   5. Shuts down background services cleanly on exit.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

SETUP_DIR="$DEMO_ROOT/generated-qarray-configs/e2e_setup"
HUB_WORKDIR="/tmp/falcon-hub-e2e"
HUB_LOG="/tmp/falcon-hub-e2e.log"
NATS_PORT=4222
NATS_HOST="127.0.0.1"
NATS_CONTAINER="falcon-e2e-nats"

mkdir -p "$SETUP_DIR" "$HUB_WORKDIR"

echo "=========================================================="
echo " 1. Generating Device & Hub Configurations"
echo "=========================================================="
PYTHON_BIN="${PYTHON_BIN:-$(if [[ -x "$DEMO_ROOT/venv/bin/python" ]]; then echo "$DEMO_ROOT/venv/bin/python"; else echo "python3"; fi)}"
N_DOTS="${N_DOTS:-3}"
TEST_FILE="${TEST_FILE:-$DEMO_ROOT/tests/test_e2e_roundtrip.fal}"
"$PYTHON_BIN" "$DEMO_ROOT/scripts/generate_device_config.py" \
  --n-dots "$N_DOTS" \
  --seed 42 \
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
echo " 4. Running Falcon Test Pipeline"
echo "=========================================================="
FALCON_LIB="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib"
export LD_LIBRARY_PATH="$FALCON_LIB:${LD_LIBRARY_PATH:-}"
export FALCON_LIBRARY_PATH="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/share/falcon"
falcon-test "$TEST_FILE"
echo "✅ End-to-end roundtrip test passed successfully!"
