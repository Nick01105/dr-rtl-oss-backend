#!/usr/bin/env bash
# run_vending_machine.sh — run the OSS backend on the vending_machine example
# across baseline / good / bad, and collect the three artifacts per version.
#
# Usage:
#   ./run_vending_machine.sh /path/to/DR_RTL                 # tools on host
#   ./run_vending_machine.sh /path/to/DR_RTL <container>     # tools via docker exec
#
# With a container name, each synthesis/STA/SEC run is executed inside it
# (the OpenLane image ships yosys + sta). The DR_RTL path must be the SAME
# tree the container has mounted, so artifacts written inside appear here.
set -euo pipefail

DR_RTL="${1:-}"
CONTAINER="${2:-}"
if [[ -z "$DR_RTL" ]]; then
  echo "usage: ./run_vending_machine.sh /path/to/DR_RTL [container]" >&2
  exit 1
fi
SYN="$DR_RTL/syn_flow_eda"
IN_CONTAINER_SYN="/openlane/DR_RTL/syn_flow_eda"   # adjust if your mount differs

run_one() {
  local ver="$1"
  echo "=== vending_machine $ver ==="
  # clear any stale timing report so a failed STA can't be masked
  rm -f "$SYN/reports/vending_machine.$ver/timing.rpt" 2>/dev/null || true
  if [[ -n "$CONTAINER" ]]; then
    docker exec "$CONTAINER" bash -lc \
      "cd $IN_CONTAINER_SYN && python3 run_design_oss.py vending_machine $ver"
  else
    ( cd "$SYN" && python3 run_design_oss.py vending_machine "$ver" )
  fi
}

for ver in v0 v0.1 v0.2; do
  run_one "$ver"
done

echo
echo "================= SUMMARY ================="
printf "%-6s | %-8s | %s\n" "ver" "SEC" "PPA"
printf -- "-------+----------+----------------------------------\n"
for ver in v0 v0.1 v0.2; do
  out="$SYN/output/vending_machine.$ver"
  sec="$(tr -d '\n ' < "$out/SEC_result.txt" 2>/dev/null || echo NA)"
  ppa="$(tr -d '\n ' < "$out/PPA_report.json" 2>/dev/null || echo NA)"
  printf "%-6s | %-8s | %s\n" "$ver" "$sec" "$ppa"
done
echo "==========================================="
echo
echo "Expected: v0 PASSED (baseline), v0.1 PASSED (good, area down),"
echo "          v0.2 FAILED (bad, non-equivalent). Artifacts in:"
echo "          $SYN/output/vending_machine.{v0,v0.1,v0.2}/"
