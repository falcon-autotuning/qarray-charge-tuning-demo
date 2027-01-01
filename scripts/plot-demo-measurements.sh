#!/usr/bin/env bash
# =============================================================================
# scripts/plot-demo-measurements.sh
#
# Usage:
#   ./scripts/plot-demo-measurements.sh <DEMO_DIR> [OUTPUT_DIR] [PLOT_OPTIONS...]
#
# Examples:
#
#   ./scripts/plot-demo-measurements.sh \
#       ./shuttle-configs/3-dot-accum
#
#   ./scripts/plot-demo-measurements.sh \
#       ./shuttle-configs/6-dot-accum \
#       ./figures/6-dot \
#       --width 1100 \
#       --height 1500
#
# Environment:
#   PYTHON_BIN       Python executable
#   PLOT_SCRIPT      Path to plot_appendix.py
#
# Input:
#   <DEMO_DIR>/measured-output/*.json
#
# Default output:
#   <DEMO_DIR>/pretty-plot/tuning-run.pdf
#   <DEMO_DIR>/pretty-plot/tuning-run.html
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# ============================================================
# Arguments
# ============================================================

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <DEMO_DIR> [OUTPUT_DIR] [PLOT_OPTIONS...]" >&2
  exit 1
fi

DEMO_DIR="$1"
shift

if [[ ! -d "$DEMO_DIR" ]]; then
  echo "Error: Demo directory does not exist: $DEMO_DIR" >&2
  exit 1
fi

DEMO_DIR="$(realpath "$DEMO_DIR")"

# Optional output directory.
#
# If the next argument starts with --, treat it as a Python
# plotting option and use the default output directory.

if [[ $# -gt 0 && "$1" != --* ]]; then
  OUTPUT_DIR="$1"
  shift
else
  OUTPUT_DIR="$DEMO_DIR/pretty-plot"
fi

mkdir -p "$OUTPUT_DIR"
OUTPUT_DIR="$(realpath "$OUTPUT_DIR")"

INPUT_DIR="$DEMO_DIR/measured-output"

# Remaining arguments are passed to Plotly.
PLOT_OPTIONS=("$@")

# ============================================================
# Python environment
# ============================================================

PYTHON_BIN="${PYTHON_BIN:-$DEMO_ROOT/venv/bin/python}"

if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="python3"
fi

PLOT_SCRIPT="${PLOT_SCRIPT:-$DEMO_ROOT/scripts/plot_appendix.py}"

# ============================================================
# Validation
# ============================================================

if [[ ! -d "$INPUT_DIR" ]]; then
  echo "Error: Measurement directory does not exist:" >&2
  echo "  $INPUT_DIR" >&2
  exit 1
fi

if [[ ! -f "$PLOT_SCRIPT" ]]; then
  echo "Error: Plotting script does not exist:" >&2
  echo "  $PLOT_SCRIPT" >&2
  exit 1
fi

if ! "$PYTHON_BIN" -c \
  "import numpy, plotly, kaleido" 2>/dev/null; then

  echo "Error: Missing Python plotting dependencies." >&2
  echo "Install with:" >&2
  echo "  $PYTHON_BIN -m pip install numpy plotly kaleido" >&2
  exit 1
fi

# ============================================================
# Discover measurements
# ============================================================

mapfile -d '' MEASUREMENTS < <(
  find "$INPUT_DIR" \
    -maxdepth 1 \
    -type f \
    -name '*.json' \
    -print0 |
    sort -z
)

COUNT="${#MEASUREMENTS[@]}"

if ((COUNT == 0)); then
  echo "Error: No JSON measurements found:" >&2
  echo "  $INPUT_DIR" >&2
  exit 1
fi

# ============================================================
# Output paths
# ============================================================

PDF_OUTPUT="$OUTPUT_DIR/tuning-run.pdf"
HTML_OUTPUT="$OUTPUT_DIR/tuning-run.html"

echo "=========================================================="
echo " Generating publication figures"
echo "=========================================================="
echo "Demo:         $DEMO_DIR"
echo "Input:        $INPUT_DIR"
echo "Output:       $OUTPUT_DIR"
echo "Measurements: $COUNT"
echo "Python:       $PYTHON_BIN"
echo "=========================================================="

# ============================================================
# Generate figure
# ============================================================

"$PYTHON_BIN" "$PLOT_SCRIPT" \
  "${MEASUREMENTS[@]}" \
  --output "$PDF_OUTPUT" \
  --html "$HTML_OUTPUT" \
  "${PLOT_OPTIONS[@]}"

# ============================================================
# Validate outputs
# ============================================================

if [[ ! -s "$PDF_OUTPUT" ]]; then
  echo "Error: PDF output was not generated." >&2
  exit 1
fi

if [[ ! -s "$HTML_OUTPUT" ]]; then
  echo "Error: HTML output was not generated." >&2
  exit 1
fi

echo ""
echo "=========================================================="
echo " Publication figures generated successfully"
echo "=========================================================="
echo "PDF:  $PDF_OUTPUT"
echo "HTML: $HTML_OUTPUT"
echo "Measurements: $COUNT"
