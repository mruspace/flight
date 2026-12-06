#!/usr/bin/env python3
"""Run R2U2 on every exercise and check its verdicts against the answer key.

For each trace of each exercise: compile spec.c2po with C2PO, run the R2U2
C monitor, and compare its output with the expected-verdicts file. Then check
the answer key:

1. every row with a flagged_by list gets a false verdict from one of those
   formulas between its start_step and end_step + lag;
2. every false verdict lies inside such a row's window: no false verdict on
   a clean stretch.

Standard library only. R2U2 must be built first (see the README).
    python3 tools/check.py --r2u2 PATH_TO_R2U2_CHECKOUT [--write]
--write saves the verdicts as the expected-verdicts files instead of
comparing them.
"""

import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

DATASET = Path(__file__).resolve().parent.parent
EXERCISES = ["1-ranges", "2-rates", "3-relationships", "4-control-sequences", "5-consistency"]


def verdicts_by_step(text):
    """R2U2 output 'id:time,T|F' (aggregated) -> {id: {step: bool}}."""
    out, last = {}, {}
    for line in text.splitlines():
        if not line.strip():
            continue
        fid, rest = line.split(":")
        t, v = rest.split(",")
        fid, t = int(fid), int(t)
        start = last.get(fid, -1) + 1
        for s in range(start, t + 1):
            out.setdefault(fid, {})[s] = v.strip() == "T"
        last[fid] = t
    return out


def check_labels(trace, verdicts, answers):
    errors = []
    rows = [a for a in answers if a["trace"] == trace]
    windows = []
    for a in rows:
        ids = [int(x) for x in a["flagged_by"].split(";") if x]
        if not ids:
            print(f"  answer {a['id']:>2} {a['signal']:<16} no formula is due to flag it ({a['note']})")
            continue
        lo, hi = int(a["start_step"]), int(a["end_step"]) + int(a["lag"])
        windows.append((ids, lo, hi))
        hit = [(f, s) for f in ids for s, ok in verdicts.get(f, {}).items() if not ok and lo <= s <= hi]
        if not hit:
            errors.append(f"answer {a['id']} ({a['fault']}): no false verdict from {ids} in steps {lo} to {hi}")
        else:
            first = min(s for _, s in hit)
            print(f"  answer {a['id']:>2} {a['signal']:<16} first flagged at step {first} (cycle {first + 1})")
    false = 0
    for f, steps in verdicts.items():
        for s, ok in steps.items():
            if ok:
                continue
            false += 1
            if not any(f in ids and lo <= s <= hi for ids, lo, hi in windows):
                errors.append(f"false verdict from formula {f} at step {s}: no fault there")
    if not errors:
        print(f"  {false} false verdict{'' if false == 1 else 's'}, all inside labeled windows")
    return errors


def main():
    ap = argparse.ArgumentParser(description="Run R2U2 on every exercise and check the answer keys.")
    ap.add_argument("--r2u2", required=True, help="R2U2 checkout with monitors/c built")
    ap.add_argument("--write", action="store_true", help="save the expected-verdicts files")
    a = ap.parse_args()
    r2u2 = Path(a.r2u2).resolve()
    c2po = r2u2 / "compiler" / "c2po.py"
    monitor = r2u2 / "monitors" / "c" / "build" / "r2u2"
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        for ex in EXERCISES:
            d = DATASET / ex
            with open(d / "answers.csv") as f:
                answers = list(csv.DictReader(f))
            for trace in sorted(p.name for p in d.glob("trace*.csv")):
                name = "expected-verdicts" + trace[len("trace"):-len(".csv")] + ".txt"
                print(f"{ex}/{trace}")
                spec = Path(tmp) / "spec.bin"
                r = subprocess.run([sys.executable, str(c2po), "-q", "--booleanizer", "--trace", str(d / trace),
                                    "--spec", str(d / "spec.c2po"), "-o", str(spec)], capture_output=True, text=True)
                if r.returncode != 0:
                    errors.append(f"{ex}/{trace}: C2PO exit {r.returncode}: {r.stderr.strip()}")
                    continue
                r = subprocess.run([str(monitor), str(spec), str(d / trace)], capture_output=True, text=True)
                if r.returncode != 0:
                    errors.append(f"{ex}/{trace}: R2U2 exit {r.returncode}: {r.stderr.strip()}")
                    continue
                if a.write:
                    (d / name).write_text(r.stdout)
                elif (d / name).read_text() != r.stdout:
                    errors.append(f"{ex}/{trace}: R2U2 output differs from {name}")
                errors += [f"{ex}/{trace}: {e}" for e in check_labels(trace, verdicts_by_step(r.stdout), answers)]
    if errors:
        print("\nFAIL")
        for e in errors:
            print("  " + e)
        return 1
    print("\nPASS: every labeled fault flagged in its window; no false verdict outside one")
    return 0


if __name__ == "__main__":
    sys.exit(main())
