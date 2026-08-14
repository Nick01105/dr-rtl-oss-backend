import os, re, json
from run_design import bit_2_word

def parse_timing_tolerant(design, version):
    dv = "{}.{}".format(design, version)
    rpt = "./reports/{}/timing.rpt".format(dv)
    outdir = "./output/{}".format(dv); os.makedirs(outdir, exist_ok=True)
    start = end = None; word = {}; n = 0
    with open(rpt) as f:
        for line in f:
            if "Startpoint:" in line:
                start = line.split("Startpoint:")[1].split()[0]
            elif "Endpoint:" in line:
                end = line.split("Endpoint:")[1].split()[0]
            else:
                m = re.search(r"(-?\d+\.?\d*)\s+slack \([A-Z]+\)", line)  # number BEFORE "slack ("
                if m and start is not None and end is not None:
                    slack = float(m.group(1))
                    key = "{} -> {}".format(bit_2_word(start), bit_2_word(end))
                    if key not in word or slack < word[key]:
                        word[key] = slack
                    n += 1; start = end = None
    with open(os.path.join(outdir, "timing_word.json"), "w") as f:
        json.dump(word, f, indent=4)
    print("Timing parsed (tolerant): {} paths, {} word-keys".format(n, len(word)))
    return word

if __name__ == "__main__":
    import sys
    parse_timing_tolerant(sys.argv[1], sys.argv[2])
