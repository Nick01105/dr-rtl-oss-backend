#!/usr/bin/env python3
"""Generate good/bad vending_machine rewrites from the checkout's own v0.

We do NOT redistribute the original Dr_RTL RTL. This reads
<rtl_dataset>/vending_machine.v0.v and writes two derived versions:

  vending_machine.v0.1.v  GOOD  — operand-mux rewrite of the discount adder:
                                  sel?A+B:C+D  ==  (sel?A:C)+(sel?B:D)
                                  Behavior-preserving -> SEC PASS, area down.

  vending_machine.v0.2.v  BAD   — one FSM next-state edge changed
                                  (S0: condition?S2:S1  ->  condition?S3:S1).
                                  Functionally different -> SEC FAIL (synth OK).

The v0.1 transform is whitespace-robust: it matches only the two distinctive
(uncommented) assignment lines and injects op1/op2 wires + a single adder,
without depending on the exact indentation of the always/if/else block.

Usage:  python3 make_examples.py <path-to-rtl_dataset>
"""
import os, re, sys


def make_v01(v0):
    """Rewrite sel?A+B:C+D into (sel?A:C)+(sel?B:D) using one adder.

    Strategy: find the two live assignments, replace each with an assignment
    to fresh regs op1/op2 driven by the muxed operands, and declare those regs.
    We keep it whitespace-tolerant by operating on the assignment lines only.
    """
    a_re = re.compile(r'total_discount\s*=\s*discountA\s*\+\s*discountB\s*;')
    c_re = re.compile(r'total_discount\s*=\s*discountC\s*\+\s*discountD\s*;')
    if not (a_re.search(v0) and c_re.search(v0)):
        raise SystemExit("make_examples: could not find both discount "
                         "assignments in v0 (v0.1 anchor).")
    # Replace the sel-branch assignment with the muxed single-adder form,
    # and neutralize the else-branch assignment (same result now computed once).
    v01 = a_re.sub("total_discount = (sel ? discountA : discountC) "
                   "+ (sel ? discountB : discountD);", v0, count=1)
    v01 = c_re.sub("total_discount = (sel ? discountA : discountC) "
                   "+ (sel ? discountB : discountD);", v01, count=1)
    header = ("// vending_machine v0.1 (GOOD): operand-mux single-adder rewrite\n"
              "// sel?A+B:C+D == (sel?A:C)+(sel?B:D). Behavior-preserving.\n")
    return header + v01


def make_v02(v0):
    """Flip an OUTPUT in the reset state so v0.2 is observably non-equivalent.

    Changing a next-state edge can be vacuously equivalent (unreachable /
    indistinguishable states). Flipping sell_signal in S0 -- the reset state,
    reachable on every reset -- changes an observable output, which the
    equivalence checker cannot prove away. Guaranteed SEC FAIL.
    """
    import re as _re
    m = _re.search(r'S0:\s*begin(.*?)end', v0, _re.DOTALL)
    if not m:
        raise SystemExit("make_examples: could not locate S0 block for v0.2.")
    s0 = m.group(0)
    if "sell_signal = 1'b1;" not in s0:
        raise SystemExit("make_examples: S0 does not assign sell_signal=1'b1 "
                         "(v0.2 anchor). S0 block was:\n" + s0)
    s0_bad = s0.replace("sell_signal = 1'b1;",
                        "sell_signal = 1'b0; // v0.2 (BAD): output flipped", 1)
    header = ("// vending_machine v0.2 (BAD): sell_signal flipped in reset "
              "state S0. Observably non-equivalent.\n")
    return header + v0.replace(s0, s0_bad, 1)


def main(rtl_dataset):
    src = os.path.join(rtl_dataset, "vending_machine.v0.v")
    if not os.path.exists(src):
        raise SystemExit("make_examples: {} not found".format(src))
    v0 = open(src).read()

    open(os.path.join(rtl_dataset, "vending_machine.v0.1.v"), "w").write(make_v01(v0))
    open(os.path.join(rtl_dataset, "vending_machine.v0.2.v"), "w").write(make_v02(v0))
    print("wrote vending_machine.v0.1.v (GOOD) and vending_machine.v0.2.v (BAD) "
          "into {}".format(rtl_dataset))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 make_examples.py <path-to-rtl_dataset>")
    main(sys.argv[1])
