#!/usr/bin/env python3
"""Rebuild the per-cycle sensor readings of OPS-SAT run 4, segment 4.

On November 20, 2026 the satellite ran SensorSim: three simulated sensors of
one known quantity, with noise and three scheduled faults, feeding
SensorVoter. The satellite sent down event logs, not every reading. The
readings are deterministic, so this script makes them again from the flown
seed and settings (opssat/run4/sensor.seq):

- SensorSim (fprime/Mru/Components/SensorSim/SensorSim.cpp): truth, noise
  (xorshift64) and faults, ported line by line.
- SensorVoter (fprime/Mru/Components/SensorVoter/SensorVoter.cpp) with the
  quorum crate's sensor::select and sensor::observe (quorum/src/sensor.rs).

It writes the trace and the event lines SensorVoter would log, and checks
them against the downlinked log of the run (--check).

Standard library only.
    python3 rebuild_run4.py --out run4-sensors.csv --check RESULTS_DIR
"""

import argparse
import csv
import re
import sys
from pathlib import Path

MASK = (1 << 64) - 1

# Flown settings, from opssat/run4/sensor.seq
SEED = 1
NOISE = 50
ACCURACY = 150
TOLERANCE = 200
EXCLUDE_AFTER = 5
CYCLES = 399  # the 40 s segment at 100 ms per cycle
FAULTS = [  # kind, sensor, first cycle, cycles, magnitude (hundredths)
    ("SPIKE", 1, 60, 3, 5000),
    ("DRIFT", 2, 120, 200, 4000),
    ("STUCK", 0, 260, 0, 0),
]

# SensorSim constants
SEED_MULTIPLIER = 0x9E3779B97F4A7C15
SEED_OFFSET = 7
PERIOD = 400
BASE = 20000
SLOPE = 10
SENSORS = 3
THROTTLE = 10  # SensorOutlier and SensorsDisagree log at most 10 times


def truth(cycle):
    t = cycle % PERIOD
    up = t if t < PERIOD // 2 else PERIOD - t
    return BASE + SLOPE * up


def clamp_i32(v):
    return max(-(2**31), min(2**31 - 1, v))


def trunc_div(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def within(a, b, limit):
    return abs(a - b) <= limit


# quorum::sensor (quorum/src/sensor.rs)
def select(readings, tol):
    """readings: list of int or None. Returns (kind, value, outlier[3])."""
    values = [r for r in readings if r is not None]
    outlier = [False] * SENSORS
    n = len(values)
    if n == 0:
        return "nothing", None, outlier
    if n == 1:
        return "unchecked", values[0], outlier
    if n == 2:
        a, b = values
        if within(a, b, tol):
            return "agreed", (a + b) >> 1, outlier
        return "disagree", None, outlier
    a, b, c = values
    m = max(min(a, b), min(max(a, b), c))
    near = [within(v, m, tol) for v in values]
    if sum(near) >= 2:
        return "agreed", m, [not x for x in near]
    return "disagree", None, outlier


def observe(run, is_outlier, limit):
    run = min(run + 1, 255) if is_outlier else 0
    return run, limit > 0 and run >= limit


def rebuild():
    rng = (SEED * SEED_MULTIPLIER + SEED_OFFSET) & MASK

    def nxt():
        nonlocal rng
        rng ^= (rng << 13) & MASK
        rng ^= rng >> 7
        rng ^= (rng << 17) & MASK
        return rng

    frozen = {}
    excluded = [False] * SENSORS
    run = [0] * SENSORS
    rows, events = [], []
    tot = dict(cycles=0, correct=0, wrong=0, unchecked=0, withheld=0, average_wrong=0)
    for c in range(1, CYCLES + 1):
        tr = truth(c)
        reading = []
        for _ in range(SENSORS):
            noise = nxt() % (2 * NOISE + 1) - NOISE
            reading.append(tr + noise)
        for n, (kind, i, first, cycles, mag) in enumerate(FAULTS):
            if c < first:
                continue
            age = c - first
            if kind == "SPIKE":
                if age < cycles:
                    reading[i] += mag
            elif kind == "DRIFT":
                ramp = cycles or 1
                k = min(age + 1, ramp)
                reading[i] += trunc_div(mag * k, ramp)
            elif kind == "STUCK":
                if age == 0:
                    frozen[n] = reading[i]
                reading[i] = frozen[n]
        values = [clamp_i32(r) for r in reading]
        tot["cycles"] += 1
        if not within(trunc_div(sum(values), SENSORS), tr, ACCURACY):
            tot["average_wrong"] += 1

        # SensorVoter
        used = [None if excluded[i] else values[i] for i in range(SENSORS)]
        kind, value, outlier = select(used, TOLERANCE)
        delivered, valid = "", 0
        if kind == "agreed":
            for i in range(SENSORS):
                if used[i] is None:
                    continue
                if outlier[i]:
                    events.append(("SensorOutlier", f"Sensor {i} outlier at cycle {c}: {values[i]} against {value}"))
                run[i], out = observe(run[i], outlier[i], EXCLUDE_AFTER)
                if out:
                    excluded[i] = True
                    events.append(("SensorExcluded", f"Sensor {i} excluded at cycle {c}: {run[i]} outlier cycles in a row"))
            delivered, valid = value, 1
            if within(value, tr, ACCURACY):
                tot["correct"] += 1
            else:
                tot["wrong"] += 1
        elif kind == "unchecked":
            tot["unchecked"] += 1
            delivered, valid = value, 0
        else:
            if kind == "disagree":
                events.append(("SensorsDisagree", f"Sensors disagree at cycle {c}: nothing delivered"))
            tot["withheld"] += 1
        rows.append([c, tr, *values, delivered, valid])
    return rows, events, tot


def check(results, events, tot):
    """Compare with the downlinked log. Returns a list of differences."""
    log = (Path(results) / "events-sensor.txt").read_text()
    summary = (Path(results) / "summary-sensor.txt").read_text()
    diffs = []
    for name in ("SensorOutlier", "SensorExcluded", "SensorsDisagree"):
        flown = re.findall(rf"\({re.escape('MruQuorum.sensorVoter')}\) {name} : (.*)", log)
        mine = [text for (n, text) in events if n == name]
        logged = mine[:THROTTLE] if name != "SensorExcluded" else mine
        print(f"{name}: flight log {len(flown)} lines, rebuild {len(mine)} ({len(logged)} logged)")
        if [s.strip() for s in flown] != logged:
            diffs.append(f"{name} lines differ")
    want = re.search(r"sensors: (.*)", summary).group(1).split()
    mine = [f"{k}={v}" for k, v in tot.items()]
    print("flight: sensors: " + " ".join(want))
    print("rebuild: sensors: " + " ".join(mine))
    if want != mine:
        diffs.append("totals differ")
    return diffs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", help="write the trace here (CSV)")
    ap.add_argument("--events", help="write every event line here")
    ap.add_argument("--check", metavar="RESULTS_DIR", help="downlinked run 4 results folder")
    a = ap.parse_args()
    rows, events, tot = rebuild()
    if a.out:
        with open(a.out, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["cycle", "truth", "s0", "s1", "s2", "delivered", "delivered_valid"])
            w.writerows(rows)
    if a.events:
        Path(a.events).write_text("".join(f"{n} : {t}\n" for n, t in events))
    if a.check:
        diffs = check(a.check, events, tot)
        if diffs:
            print("GATE FAIL: " + "; ".join(diffs))
            return 1
        print("GATE PASS: every logged line and every total matches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
