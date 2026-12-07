#!/usr/bin/env python3
"""Run R2U2 on every exercise and check its verdicts against the answer key.

For each trace of each exercise: compile spec.c2po with C2PO, run the R2U2
C monitor, and compare its output with the expected-verdicts file. Then check
the answer key:

1. every row with a flagged_by list (a fault the reference spec is due to
   flag) gets a false verdict from one of those formulas between its
   start_step and end_step + lag;
2. every false verdict lies inside such a row's window: no false verdict on
   a clean stretch.

Standard library only. R2U2 must be built first (see the README).
    python3 tools/check.py --r2u2 PATH_TO_R2U2_CHECKOUT [--write]
--write saves the verdicts as the expected-verdicts files instead of
comparing them.

To grade a spec of your own against an exercise's answer key:
    python3 tools/check.py --r2u2 PATH --exercise 1-ranges --spec my.c2po
Any formula of your spec can flag a fault. It reports, per fault, the first
cycle your spec flags it and the first cycle the reference spec does, and
every false verdict outside all labeled faults (a false alarm).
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


def run(c2po, monitor, trace, spec, tmp):
    """Compile spec and run R2U2 on trace. Returns (output, error)."""
    out = Path(tmp) / "spec.bin"
    r = subprocess.run([sys.executable, str(c2po), "-q", "--booleanizer", "--trace", str(trace),
                        "--spec", str(spec), "-o", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        return None, f"C2PO exit {r.returncode}: {(r.stderr or r.stdout).strip()}"
    r = subprocess.run([str(monitor), str(out), str(trace)], capture_output=True, text=True)
    if r.returncode != 0:
        return None, f"R2U2 exit {r.returncode}: {r.stderr.strip()}"
    return r.stdout, None


def first_flags(verdicts, lo, hi, ids=None):
    steps = [s for f, v in verdicts.items() if ids is None or f in ids
             for s, ok in v.items() if not ok and lo <= s <= hi]
    return min(steps) if steps else None


def flagging(verdicts, lo, hi):
    """IDs of the formulas with a false verdict in steps lo to hi."""
    return sorted(f for f, v in verdicts.items() if any(not ok and lo <= s <= hi for s, ok in v.items()))


def grade(c2po, monitor, ex, mine, tmp):
    d = DATASET / ex
    with open(d / "answers.csv") as f:
        answers = list(csv.DictReader(f))
    missed = alarms = 0
    for trace in sorted(p.name for p in d.glob("trace*.csv")):
        print(f"{ex}/{trace}")
        ref, err = run(c2po, monitor, d / trace, d / "spec.c2po", tmp)
        out, err2 = run(c2po, monitor, d / trace, mine, tmp)
        if err or err2:
            print("  " + (err2 or err))
            return 1
        ref, out = verdicts_by_step(ref), verdicts_by_step(out)
        rows = [a for a in answers if a["trace"] == trace]
        windows = []
        for a in rows:
            lo, hi = int(a["start_step"]), int(a["end_step"]) + int(a["lag"])
            windows.append((lo, hi))
            ids = [int(x) for x in a["flagged_by"].split(";") if x]
            yours = first_flags(out, lo, hi)
            theirs = first_flags(ref, lo, hi, ids) if ids else None
            fmt = lambda s: "not flagged" if s is None else f"cycle {s + 1}"
            by = flagging(out, lo, hi)
            which = f" (formulas {', '.join(map(str, by))})" if by else ""
            print(f"  fault {a['id']:>2} {a['signal']:<16} yours: {fmt(yours) + which:<28} reference: {fmt(theirs)}")
            if ids and yours is None:
                missed += 1
        bad = sorted({s for v in out.values() for s, ok in v.items()
                      if not ok and not any(lo <= s <= hi for lo, hi in windows)})
        alarms += len(bad)
        if bad:
            print(f"  false alarms at cycles {', '.join(str(s + 1) for s in bad[:10])}" + (" ..." if len(bad) > 10 else ""))
    print(f"\n{missed} fault(s) the reference flags and yours does not; {alarms} false alarm(s)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Run R2U2 on every exercise and check the answer keys.")
    ap.add_argument("--r2u2", required=True, help="R2U2 checkout with monitors/c built")
    ap.add_argument("--write", action="store_true", help="save the expected-verdicts files")
    ap.add_argument("--exercise", choices=EXERCISES, help="grade your own spec on this exercise")
    ap.add_argument("--spec", help="your spec (.c2po), with --exercise")
    a = ap.parse_args()
    r2u2 = Path(a.r2u2).resolve()
    c2po = r2u2 / "compiler" / "c2po.py"
    monitor = r2u2 / "monitors" / "c" / "build" / "r2u2"
    if a.exercise or a.spec:
        if not (a.exercise and a.spec):
            ap.error("--exercise and --spec go together")
        if not Path(a.spec).is_file():
            ap.error(f"no such spec file: {a.spec}")
        with tempfile.TemporaryDirectory() as tmp:
            return grade(c2po, monitor, a.exercise, Path(a.spec).resolve(), tmp)
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        for ex in EXERCISES:
            d = DATASET / ex
            with open(d / "answers.csv") as f:
                answers = list(csv.DictReader(f))
            for trace in sorted(p.name for p in d.glob("trace*.csv")):
                name = "expected-verdicts" + trace[len("trace"):-len(".csv")] + ".txt"
                print(f"{ex}/{trace}")
                out, err = run(c2po, monitor, d / trace, d / "spec.c2po", tmp)
                if err:
                    errors.append(f"{ex}/{trace}: {err}")
                    continue
                if a.write:
                    (d / name).write_text(out)
                elif (d / name).read_text() != out:
                    errors.append(f"{ex}/{trace}: R2U2 output differs from {name}")
                errors += [f"{ex}/{trace}: {e}" for e in check_labels(trace, verdicts_by_step(out), answers)]
    if errors:
        print("\nFAIL")
        for e in errors:
            print("  " + e)
        return 1
    print("\nPASS: every fault the reference spec is due to flag is flagged in its window; no false verdict outside one")
    return 0


if __name__ == "__main__":
    sys.exit(main())
