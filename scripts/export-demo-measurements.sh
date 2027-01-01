#!/usr/bin/env bash
# =============================================================================
# scripts/export-demo-measurements.sh
#
# Usage:
#   ./scripts/export-demo-measurements.sh ./shuttle-configs/3-dot-accum
#
# Optional environment variables:
#   HUB_WORKDIR   Falcon hub working directory
#   EXPORTER_BIN  Path to export-measurements executable
#
# Exports all HDF5 measurements from:
#   $HUB_WORKDIR/data/
#
# Into:
#   <DEMO>/measured-output/
#
# Measurements are exported in filename order.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

HUB_WORKDIR="${HUB_WORKDIR:-/tmp/falcon-hub}"

EXPORTER_BIN="${EXPORTER_BIN:-$DEMO_ROOT/build/linux-clang-debug/export-measurements}"

# ============================================================
# Arguments
# ============================================================

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <DEMO_DIRECTORY>" >&2
  exit 1
fi

DEMO="$1"

if [[ ! -d "$DEMO" ]]; then
  echo "Error: Demo directory does not exist: $DEMO" >&2
  exit 1
fi

DEMO="$(realpath "$DEMO")"

INPUT_DIR="$HUB_WORKDIR/data"
OUTPUT_DIR="$DEMO/measured-output"
# removing the old json files to avoid confusion with new ones
rm -rf -- "$OUTPUT_DIR"

# ============================================================
# Validation
# ============================================================

if [[ ! -d "$INPUT_DIR" ]]; then
  echo "Error: Measurement directory does not exist:" >&2
  echo "  $INPUT_DIR" >&2
  exit 1
fi

if [[ ! -x "$EXPORTER_BIN" ]]; then
  echo "Error: Exporter executable not found:" >&2
  echo "  $EXPORTER_BIN" >&2
  exit 1
fi

mkdir -p "$OUTPUT_DIR"

# ============================================================
# Runtime libraries
# ============================================================

VCPKG_LIB="$DEMO_ROOT/vcpkg_installed/x64-linux-dynamic/lib"

if [[ -d "$VCPKG_LIB" ]]; then
  export LD_LIBRARY_PATH="$VCPKG_LIB:${LD_LIBRARY_PATH:-}"
fi

# ============================================================
# Discover measurements
# ============================================================

mapfile -d '' MEASUREMENTS < <(
  find "$INPUT_DIR" \
    -type f \
    -name '*.h5' \
    -print0 |
    sort -z
)

COUNT="${#MEASUREMENTS[@]}"

if ((COUNT == 0)); then
  echo "Error: No HDF5 measurements found in $INPUT_DIR" >&2
  exit 1
fi

echo "=========================================================="
echo " Exporting Falcon measurements"
echo "=========================================================="
echo "Demo:         $DEMO"
echo "Input:        $INPUT_DIR"
echo "Output:       $OUTPUT_DIR"
echo "Exporter:     $EXPORTER_BIN"
echo "Measurements: $COUNT"
echo "=========================================================="

# ============================================================
# Export measurements
# ============================================================

EXPORTED=0

for INPUT_FILE in "${MEASUREMENTS[@]}"; do

  FILENAME="$(basename "$INPUT_FILE")"
  BASENAME="${FILENAME%.h5}"

  OUTPUT_FILE="$OUTPUT_DIR/$BASENAME.json"

  echo ""
  echo "[$((EXPORTED + 1))/$COUNT] Exporting:"
  echo "  $FILENAME"

  # Export into a temporary file first.
  # This prevents partially written JSON from appearing
  # as a successfully exported measurement.

  TEMP_FILE="$(mktemp "$OUTPUT_DIR/.${BASENAME}.XXXXXX")"

  if ! "$EXPORTER_BIN" "$INPUT_FILE" "$TEMP_FILE"; then
    rm -f "$TEMP_FILE"

    echo "Error: Failed to export:" >&2
    echo "  $INPUT_FILE" >&2

    exit 1
  fi

  mv -f "$TEMP_FILE" "$OUTPUT_FILE"

  echo "  -> $OUTPUT_FILE"

  ((EXPORTED += 1))

done

echo ""
echo "=========================================================="
echo " Export complete"
echo "=========================================================="
echo "Exported: $EXPORTED measurements"
echo "Output:   $OUTPUT_DIR"
