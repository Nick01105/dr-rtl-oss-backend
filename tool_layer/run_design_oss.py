#!/usr/bin/env python3
# OSS tool layer for DR_RTL: Yosys + OpenSTA + Yosys-equiv.
# Emits the same three artifacts as run_design.py:
#   output/<d>.<v>/PPA_report.json  {Area,WNS,TNS,Power}
#   output/<d>.<v>/timing_word.json {startReg -> endReg: slack}
#   output/<d>.<v>/SEC_result.txt   PASSED/FAILED
import os, re, sys, json, shutil, subprocess
from run_design import get_design_config, bit_2_word
from parse_timing_oss import parse_timing_tolerant

HERE  = os.path.dirname(os.path.abspath(__file__))
LIB   = os.path.join(HERE, "lib", "nangate45.lib")
YOSYS = shutil.which("yosys") or "yosys"
STA   = shutil.which("sta") or "sta"
CLK_PERIOD = "0.1"   # ns == 100 ps, matches the paper's DC setup


class StageError(RuntimeError):
    pass


def _sh(cmd, log):
    with open(log, "w") as f:
        return subprocess.call(cmd, shell=True, stdout=f, stderr=subprocess.STDOUT)

def _fill(t, repl):
    for k, v in repl.items():
        t = t.replace(k, v)
    return t


def _remove_files(paths):
    for path in paths:
        if os.path.lexists(path):
            os.remove(path)


def _run_id(design, version):
    for label, value in (("design", design), ("version", version)):
        if not re.match(r"^[A-Za-z0-9_.-]+$", value) or value in (".", ".."):
            raise StageError("invalid {} name: {!r}".format(label, value))
    return "{}.{}".format(design, version)


def clean_run_artifacts(design, version):
    """Remove only artifacts belonging to this design/version."""
    dv = _run_id(design, version)
    _remove_files([
        "./netlist/{}.syn.v".format(dv),
        "./reports/{}/area.rpt".format(dv),
        "./reports/{}/timing.rpt".format(dv),
        "./reports/{}/power.rpt".format(dv),
        "./log/syn_{}.log".format(dv),
        "./log/sta_{}.log".format(dv),
        "./log/sec_{}.log".format(dv),
        "./output/{}/PPA_report.json".format(dv),
        "./output/{}/timing_word.json".format(dv),
        "./output/{}/SEC_result.txt".format(dv),
    ])


def _clean_agent_outputs(design, version):
    dv = _run_id(design, version)
    _remove_files([
        "./output/{}/PPA_report.json".format(dv),
        "./output/{}/timing_word.json".format(dv),
        "./output/{}/SEC_result.txt".format(dv),
    ])


def _require_nonempty_file(path, stage, label):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise StageError("{} failed: missing or empty {}: {}".format(
            stage, label, path))


def _read_log(path):
    try:
        with open(path) as f:
            return f.read()
    except IOError:
        return ""


def stage_rtl(design, version, tpe):
    os.makedirs("./rtl", exist_ok=True)
    dst = "./rtl/{}.{}.{}".format(design, version, tpe)
    src = os.path.join(HERE, "..", "rtl_dataset", "{}.{}.{}".format(design, version, tpe))
    if not os.path.isfile(src):
        raise StageError("RTL staging failed: dataset source is missing: {}".format(src))
    shutil.copy(src, dst)              # always refresh from dataset (source of truth)
    return dst

def run_syn(design, version):
    cfg = get_design_config(design); top, tpe = cfg["top"], cfg["tpe"]
    rtl = stage_rtl(design, version, tpe); dv = "{}.{}".format(design, version)
    for d in ("./netlist", "./reports/"+dv, "./log", "./output/"+dv):
        os.makedirs(d, exist_ok=True)
    netlist  = "./netlist/{}.syn.v".format(dv)
    area_rpt = "./reports/{}/area.rpt".format(dv)
    ys = _fill(open("./scr/syn.ys").read(), {
        "RTL_PATH": rtl, "TOP": top, "LIB": LIB,
        "NETLIST_OUT": netlist, "AREA_RPT": area_rpt})
    tf = "./syn_{}.ys".format(dv); open(tf, "w").write(ys)
    log = "./log/syn_{}.log".format(dv)
    try:
        rc = _sh("{} -q {}".format(YOSYS, tf), log)
    finally:
        if os.path.exists(tf):
            os.remove(tf)
    if rc != 0:
        raise StageError("synthesis failed with exit code {}; see {}".format(rc, log))
    _require_nonempty_file(netlist, "synthesis", "mapped netlist")
    return netlist, area_rpt

def run_sta(design, version, netlist):
    cfg = get_design_config(design); top, clk = cfg["top"], cfg["clk"]
    dv = "{}.{}".format(design, version)
    timing_rpt = "./reports/{}/timing.rpt".format(dv)
    power_rpt  = "./reports/{}/power.rpt".format(dv)
    tcl = _fill(open("./scr/sta.tcl").read(), {
        "LIB": LIB, "NETLIST": netlist, "TOP": top, "CLK_PORT": clk,
        "CLK_PERIOD": CLK_PERIOD, "TIMING_RPT": timing_rpt, "POWER_RPT": power_rpt})
    tf = "./sta_{}.tcl".format(dv); open(tf, "w").write(tcl)
    log = "./log/sta_{}.log".format(dv)
    try:
        rc = _sh("{} -exit {}".format(STA, tf), log)
    finally:
        if os.path.exists(tf):
            os.remove(tf)
    if rc != 0:
        raise StageError("STA failed with exit code {}; see {}".format(rc, log))
    fatal = next((line.strip() for line in _read_log(log).splitlines()
                  if re.search(r"\b(?:error|fatal):", line, re.IGNORECASE)), None)
    if fatal:
        raise StageError("STA failed: OpenSTA reported '{}'; see {}".format(fatal, log))
    _require_nonempty_file(timing_rpt, "STA", "timing report")
    return timing_rpt, power_rpt

def _parse_area(p):
    try:
        for line in open(p):
            m = re.search(r"[Cc]hip area for.*:\s*([\d.]+)", line)
            if m: return float(m.group(1))
    except IOError: pass
    return None

def _parse_wns_tns(p):
    s = []
    try:
        for line in open(p):
            m = re.search(r"(-?[\d.]+)\s+slack \([A-Z]+\)", line)
            if m: s.append(float(m.group(1)))
    except IOError: pass
    if not s: return None, None
    return min(s), sum(x for x in s if x < 0)

def _parse_power(p):
    try:
        for line in open(p):
            if line.strip().startswith("Total"):
                n = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", line)
                if len(n) >= 4: return float(n[3])
    except IOError: pass
    return None

def write_ppa(design, version, area_rpt, timing_rpt, power_rpt):
    dv = "{}.{}".format(design, version); outdir = "./output/"+dv
    os.makedirs(outdir, exist_ok=True)
    area = _parse_area(area_rpt); wns, tns = _parse_wns_tns(timing_rpt); pwr = _parse_power(power_rpt)
    missing = [name for name, value in (("Area", area), ("WNS", wns), ("TNS", tns))
               if value is None]
    if missing:
        raise StageError("PPA parsing failed: missing required metric(s) {}; "
                         "see {} and {}".format(", ".join(missing), area_rpt, timing_rpt))
    ppa = {"Area": area, "WNS": wns, "TNS": tns, "Power": pwr}
    json.dump(ppa, open(os.path.join(outdir, "PPA_report.json"), "w"), indent=4)
    print("Design: {}, Area: {}, WNS: {}, TNS: {}, Power: {}".format(design, area, wns, tns, pwr))

def run_sec(design, version):
    cfg = get_design_config(design); top, tpe = cfg["top"], cfg["tpe"]
    dv = "{}.{}".format(design, version)
    gold = stage_rtl(design, "v0", tpe); rev = stage_rtl(design, version, tpe)
    outdir = "./output/"+dv; os.makedirs(outdir, exist_ok=True)
    ys = _fill(open("./scr/sec.ys").read(), {"GOLD_RTL": gold, "REV_RTL": rev, "TOP": top})
    sf = "./sec_{}.ys".format(dv); open(sf, "w").write(ys)
    log = "./log/sec_{}.log".format(dv)
    try:
        rc = _sh("{} -q {}".format(YOSYS, sf), log)
    finally:
        if os.path.exists(sf):
            os.remove(sf)
    log_text = _read_log(log)
    expected_failure = bool(re.search(
        r"Found\s+[1-9][0-9]*\s+unproven\s+\$equiv\s+cells?", log_text,
        re.IGNORECASE))
    if rc != 0 and not expected_failure:
        raise StageError("SEC tool failed with exit code {}; see {}".format(rc, log))
    passed = (rc == 0)
    open(os.path.join(outdir, "SEC_result.txt"), "w").write("PASSED\n" if passed else "FAILED\n")
    print("SEC result: {}".format("PASSED" if passed else "FAILED"))
    return passed

def run_design_oss(design, version):
    clean_run_artifacts(design, version)
    try:
        netlist, area_rpt = run_syn(design, version)
        timing_rpt, power_rpt = run_sta(design, version, netlist)
        timing_word = parse_timing_tolerant(design, version)
        if not timing_word:
            raise StageError("timing parsing failed: no complete timing paths found in {}".format(
                timing_rpt))
        write_ppa(design, version, area_rpt, timing_rpt, power_rpt)
        run_sec(design, version)
    except Exception:
        _clean_agent_outputs(design, version)
        raise

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 run_design_oss.py <design> <version>   e.g. vending_machine v0")
        sys.exit(1)
    try:
        run_design_oss(sys.argv[1], sys.argv[2])
    except StageError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
