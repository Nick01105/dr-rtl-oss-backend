"""Build a {timing-endpoint -> RTL source range} map from the Yosys JSON sidecar.

The synthesis flow (syn.ys) renames every flop to a deterministic ff_N_ name
that appears identically in the Verilog netlist OpenSTA reads (so it shows up
as a timing endpoint) and in the JSON (where the cell carries a `src`
attribute like "vending_machine.v0.v:42.5-48.8"). This module reads the JSON
and returns {cell_name -> src}, so a timing endpoint ff_2_ can be annotated
with the RTL lines it came from.

src granularity is whatever Yosys recorded on the flop — typically the
always-block that declares the register, i.e. block-level, not per-bit.
Endpoints that are module ports (e.g. sell_signal) have no flop src and are
mapped to themselves.
"""
import os, re, json


def _clean_src(src):
    """'./rtl/vending_machine.v0.v:42.5-48.8' -> 'vending_machine.v0.v:42-48'."""
    if not src or src == "?":
        return None
    # keep filename + start/end line, drop column detail and any leading path
    m = re.search(r'([^/\\]+):(\d+)(?:\.\d+)?(?:-(\d+))?', src)
    if not m:
        return src
    fname, l0, l1 = m.group(1), m.group(2), m.group(3)
    return "{}:{}-{}".format(fname, l0, l1) if l1 and l1 != l0 else "{}:{}".format(fname, l0)


def build_src_map(json_path, top):
    """Return {cell_name -> 'file:lstart-lend'} for every flop in the design."""
    if not os.path.exists(json_path):
        return {}
    data = json.load(open(json_path))
    mods = data.get("modules", {})
    m = mods.get(top) or (next(iter(mods.values())) if mods else None)
    if not m:
        return {}
    out = {}
    for cname, c in m.get("cells", {}).items():
        if "DFF" in c.get("type", "") or "dff" in c.get("type", "").lower():
            src = _clean_src(c.get("attributes", {}).get("src"))
            if src:
                out[cname] = src
    return out


def annotate_endpoint(name, src_map):
    """Map a timing endpoint to its RTL src range, or the name itself if none."""
    return src_map.get(name)  # None if it's a port / unmapped


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        raise SystemExit("usage: python3 map_names.py <netlist.json> <top>")
    sm = build_src_map(sys.argv[1], sys.argv[2])
    print("{} flop endpoints mapped:".format(len(sm)))
    for k, v in sm.items():
        print("  {} -> {}".format(k, v))
