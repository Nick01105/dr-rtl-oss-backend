#!/usr/bin/env bash
# setup.sh — install the OSS tool layer into an existing Dr_RTL checkout.
#
# Usage:
#   ./setup.sh /path/to/DR_RTL [/path/to/nangate45.lib]
#
# - Copies the OSS tool layer (run_design_oss.py, parse_timing_oss.py,
#   scr/{syn.ys,sta.tcl,sec.ys}) into <DR_RTL>/syn_flow_eda/.
# - Stages the Nangate45 liberty at <DR_RTL>/syn_flow_eda/lib/nangate45.lib
#   (from the 2nd arg if given, else auto-fetched from OpenROAD-flow-scripts).
# - Generates the good/bad vending_machine RTL rewrites from the checkout's
#   own v0 (so the authors' RTL is never redistributed) into rtl_dataset/.
#
# After this, run:  ./run_vending_machine.sh /path/to/DR_RTL
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DR_RTL="${1:-}"
LIB_SRC="${2:-}"
NANGATE_URL="https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/master/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib"

if [[ -z "$DR_RTL" ]]; then
  echo "usage: ./setup.sh /path/to/DR_RTL [/path/to/nangate45.lib]" >&2
  exit 1
fi
SYN="$DR_RTL/syn_flow_eda"
if [[ ! -f "$SYN/run_design.py" ]]; then
  echo "error: $SYN/run_design.py not found — is '$DR_RTL' a Dr_RTL checkout?" >&2
  exit 1
fi

echo "[1/4] Installing OSS tool layer into $SYN/ ..."
cp "$REPO_DIR/tool_layer/run_design_oss.py"   "$SYN/"
cp "$REPO_DIR/tool_layer/parse_timing_oss.py" "$SYN/"
mkdir -p "$SYN/scr"
cp "$REPO_DIR/tool_layer/scr/syn.ys"  "$SYN/scr/"
cp "$REPO_DIR/tool_layer/scr/sta.tcl" "$SYN/scr/"
cp "$REPO_DIR/tool_layer/scr/sec.ys"  "$SYN/scr/"

echo "[2/4] Staging Nangate45 liberty ..."
mkdir -p "$SYN/lib"
LIB_DST="$SYN/lib/nangate45.lib"
if [[ -n "$LIB_SRC" ]]; then
  cp "$LIB_SRC" "$LIB_DST"
  echo "       copied from $LIB_SRC"
elif [[ -f "$LIB_DST" ]]; then
  echo "       already present, skipping"
else
  echo "       fetching from OpenROAD-flow-scripts ..."
  curl -sSL -o "$LIB_DST" "$NANGATE_URL"
fi
echo "       lib: $(du -h "$LIB_DST" | cut -f1) at $LIB_DST"

echo "[3/4] Generating good/bad vending_machine rewrites from checkout v0 ..."
python3 "$REPO_DIR/examples/vending_machine/make_examples.py" "$DR_RTL/rtl_dataset"

echo "[4/4] Done."
echo
echo "Next:  ./run_vending_machine.sh $DR_RTL"
echo "(if the tools run inside a container, see README 'Running via docker exec')"
