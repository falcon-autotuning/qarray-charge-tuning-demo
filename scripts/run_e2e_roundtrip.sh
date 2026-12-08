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
python3 "$DEMO_ROOT/scripts/generate_device_config.py" \
  --n-dots 3 \
  --seed 42 \
  --output-dir "$SETUP_DIR"

echo "=========================================================="
echo " 2. Ensuring NATS Message Broker is Running"
echo "=========================================================="
NATS_STARTED_BY_US=0
if nc -z "$NATS_HOST" "$NATS_PORT" 2>/dev/null; then
  echo "✅ NATS already running on $NATS_HOST:$NATS_PORT"
else
  if command -v docker >/dev/null 2>&1; then
    echo "Starting NATS via Docker container ($NATS_CONTAINER)..."
    docker rm -f "$NATS_CONTAINER" 2>/dev/null || true
    docker run -d --name "$NATS_CONTAINER" -p "$NATS_PORT:$NATS_PORT" nats:latest -js
    NATS_STARTED_BY_US=1
    sleep 2
  else
    echo "❌ Error: NATS is not running and docker is unavailable to start it."
    exit 1
  fi
fi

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
  if [[ "$NATS_STARTED_BY_US" -eq 1 ]]; then
    echo "Stopping NATS container..."
    docker rm -f "$NATS_CONTAINER" 2>/dev/null || true
  fi
  echo "✅ Cleanup complete."
}
trap cleanup EXIT

echo "=========================================================="
echo " 3. Launching instrument-hub"
echo "=========================================================="
HUB_CONFIG="$SETUP_DIR/hub_config.yaml"
export INSTRUMENT_SCRIPT_SERVER_RPC_PORT=8555
export NATS_URL="nats://$NATS_HOST:$NATS_PORT"
export PATH="/home/daniel/.local/bin:/home/daniel/work/research/falcon/playground/qarray-demo-playground/falcon-qarray-device/venv/bin:$PATH"

ISS_BIN="$(which instrument-script-server 2>/dev/null || echo "/home/daniel/.local/bin/instrument-script-server")"
LIB_DIR="/home/daniel/work/research/falcon/playground/qarray-demo-playground/falcon-qarray-device/build/linux-clang-release"
HUB_BIN="$(which instrument-hub 2>/dev/null || echo "/home/daniel/.local/bin/instrument-hub")"

"$HUB_BIN" start \
  --hub-config "$HUB_CONFIG" \
  --iss-binary "$ISS_BIN" \
  --iss-lib-path "$LIB_DIR" \
  --instrument-server-port 8555 \
  --working-dir "$HUB_WORKDIR" >"$HUB_LOG" 2>&1 &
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
falcon-test "$DEMO_ROOT/tests/test_e2e_roundtrip.fal"
echo "✅ End-to-end roundtrip test passed successfully!"
