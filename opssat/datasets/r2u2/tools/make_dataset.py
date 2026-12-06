#!/usr/bin/env python3
"""Make the traces and answer keys of the five exercises.

Sources, all in this repository:
- run 4, segment 4 (sensors): the per-cycle readings rebuilt by
  rebuild_run4.py from the flown seed and settings
- run 3 (F´ deployment): the downlinked F´ event logs, events-*.txt
- runs 1 and 2 (demo): the downlinked event records, quorum-*.csv

Each record is expanded to one row per cycle or tick. Row n of a trace is
R2U2 time step n - 1; the first column is the cycle or tick.

Standard library only. From the repository root:
    python3 opssat/datasets/r2u2/tools/make_dataset.py
"""

import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent
REPO = DATASET.parents[2]
RESULTS = REPO / "opssat" / "results"
RUN2 = RESULTS / "2026-10-22-ops-sat-pretty-on-board-run2"
RUN3 = RESULTS / "2026-10-28-ops-sat-pretty-on-board-run3"
RUN4 = RESULTS / "2026-11-20-ops-sat-pretty-on-board-run4"

sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import rebuild_run4  # noqa: E402

ANSWER_COLUMNS = [
    "trace", "id", "kind", "fault", "signal", "start_cycle", "end_cycle",
    "start_step", "end_step", "flagged_by", "lag", "source", "note",
]


def write_trace(path, header, rows):
    with open(path, "w", newline="") as f:
        f.write("# " + ",".join(header) + "\n")
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def answer(trace, first, id_, kind, fault, signal, start, end, flagged_by, source, lag=0, note=""):
    """One answer row. first: the cycle or tick of time step 0."""
    return {
        "trace": trace, "id": id_, "kind": kind, "fault": fault, "signal": signal,
        "start_cycle": start, "end_cycle": end,
        "start_step": start - first, "end_step": end - first,
        "flagged_by": flagged_by, "lag": lag, "source": source, "note": note,
    }


def save_answers(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ANSWER_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- run 4
def run4():
    rows, events, tot = rebuild_run4.rebuild()
    src = DATASET / "sources"
    src.mkdir(exist_ok=True)
    with open(src / "run4-sensors.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cycle", "truth", "s0", "s1", "s2", "delivered", "delivered_valid"])
        w.writerows(rows)
    return rows


SEQ = "opssat/run4/sensor.seq"


def ranges(rows):
    d = DATASET / "1-ranges"
    last = 259  # before sensor 0 freezes at cycle 260
    write_trace(d / "trace.csv", ["cycle", "s0", "s1", "s2"],
                [[r[0], r[2], r[3], r[4]] for r in rows if r[0] <= last])
    save_answers(d / "answers.csv", [
        answer("trace.csv", 1, 1, "injected", "spike +50.00 for 3 cycles", "s1", 60, 62, "1", SEQ),
        answer("trace.csv", 1, 2, "injected", "drift +40.00 over 200 cycles", "s2", 120, last, "2", SEQ,
               note="active to the end of the trace; out of range once the drift is large enough"),
    ])


def rates(rows):
    d = DATASET / "2-rates"
    write_trace(d / "trace.csv", ["cycle", "s0", "s1"], [[r[0], r[2], r[3]] for r in rows])
    save_answers(d / "answers.csv", [
        answer("trace.csv", 1, 1, "injected", "spike +50.00 for 3 cycles", "s1", 60, 62, "1", SEQ, lag=1,
               note="too fast up at cycle 60 and down at cycle 63, the cycle after it ends"),
        answer("trace.csv", 1, 2, "injected", "stuck: frozen at its cycle 260 reading", "s0", 260, 399, "2", SEQ,
               note="active to the end of the trace"),
    ])


def relationships(rows):
    d = DATASET / "3-relationships"
    write_trace(d / "trace.csv", ["cycle", "s0", "s1", "s2", "delivered", "delivered_valid"],
                [[r[0], r[2], r[3], r[4], r[5] if r[6] else 0, r[6]] for r in rows])
    withheld = [r[0] for r in rows if not r[6]]
    resp = []
    # runs of cycles with no value delivered
    start = prev = None
    for c in withheld + [None]:
        if start is None:
            start = prev = c
        elif c == prev + 1:
            prev = c
        else:
            resp.append((start, prev))
            start = prev = c
    out = [
        answer("trace.csv", 1, 1, "injected", "spike +50.00 for 3 cycles", "s1", 60, 62, "0;2", SEQ),
        answer("trace.csv", 1, 2, "injected", "drift +40.00 over 200 cycles", "s2", 120, 399, "1;2", SEQ,
               note="active to the end of the trace"),
        answer("trace.csv", 1, 3, "injected", "stuck: frozen at its cycle 260 reading", "s0", 260, 399, "0", SEQ,
               note="active to the end of the trace; s0 and s2 already disagree from the drift"),
    ]
    n = 4
    for a, b in resp:
        if a is None:
            continue
        out.append(answer("trace.csv", 1, n, "response", "Mru delivered no value: the two sensors left disagree",
                          "delivered_valid", a, b, "3", "events-sensor.txt (SensorsDisagree) and the rebuild"))
        n += 1
    save_answers(d / "answers.csv", out)


# ---------------------------------------------------------------- run 3
EV = re.compile(r"\((MruQuorum\.\w+)\) (\w+) : (.*)")


def fprime_events(path):
    out = []
    for line in Path(path).read_text().splitlines():
        m = EV.search(line)
        if m and line.startswith("EVENT"):
            out.append((m.group(2), m.group(3)))
    return out


def run3_trace(segment, cycles, kill_cycle):
    """Per-cycle signals from one F´ event log of run 3: each event is 1 in its
    cycle only; mode is the mode in force (0 vote, 1 compare, 2 self-check)."""
    stuck_at = corrupt_at = None
    diag = {}
    retired = {}
    mode_at = {}
    for name, text in fprime_events(RUN3 / f"events-{segment}.txt"):
        if name == "FaultApplied":
            m = re.match(r"(\w+) \(\d+\) applied to replica (\d) at cycle (\d+)", text)
            kind, rep, c = m.group(1), int(m.group(2)), int(m.group(3))
            if kind == "STUCK" and rep == 1:
                stuck_at = c
            elif kind == "CORRUPT" and rep == 2:
                corrupt_at = c
            else:
                raise SystemExit(f"unexpected fault: {text}")
        elif name == "DiagnosisRequested":
            m = re.search(r"replica (\d) at cycle (\d+)", text)
            diag[int(m.group(2))] = int(m.group(1))
        elif name == "ReplicaRetired":
            m = re.match(r"Replica (\d) retired .* at cycle (\d+)", text)
            retired[int(m.group(1))] = int(m.group(2))
        elif name == "ModeChanged":
            m = re.match(r"Mode \w+ \((\d)\) -> \w+ \((\d)\) at cycle (\d+)", text)
            mode_at[int(m.group(3))] = int(m.group(2))
    rows = []
    mode = 0
    for c in range(1, cycles + 1):
        mode = mode_at.get(c, mode)
        rows.append([
            c,
            int(corrupt_at == c),
            int(stuck_at == c),
            int(kill_cycle == c),
            int(diag.get(c) == 1),
            *[int(retired.get(r) == c) for r in range(3)],
            mode,
        ])
    return rows, stuck_at, corrupt_at, retired


def control_sequences():
    d = DATASET / "4-control-sequences"
    info = (RUN3 / "run-info.txt").read_text()
    kill = int(re.search(r"kill_cycle=(\d+)", info).group(1))
    header = ["cycle", "corrupt2", "stuck1", "killed0", "kat1", "retire0", "retire1", "retire2", "mode"]
    out = []
    n = 1
    for trace, segment in (("trace.csv", "shrink"), ("trace-tmr.csv", "tmr")):
        summary = (RUN3 / f"summary-{segment}.txt").read_text()
        cycles = int(re.search(r"cycles=(\d+)", summary).group(1))
        rows, stuck_at, corrupt_at, retired = run3_trace(segment, cycles, kill)
        write_trace(d / trace, header, rows)
        src = f"run 3 events-{segment}.txt"
        tmr = segment == "tmr"
        out.append(answer(trace, 1, n, "injected", "one bit flip in replica 2's computation", "corrupt2",
                          corrupt_at, corrupt_at, "", src,
                          note="outvoted once by the other two; no retirement is due, so no rule fails"))
        out.append(answer(trace, 1, n + 1, "injected", "replica 1 returns the same wrong value", "stuck1",
                          stuck_at, cycles, "0" if tmr else "", src,
                          note=("fixed TMR keeps voting with it and never retires it" if tmr else
                                f"known-answer test and retirement at cycle {retired[1]}")))
        out.append(answer(trace, 1, n + 2, "injected", "replica 0's process killed (SIGKILL)", "killed0",
                          kill, cycles, "", "run 3 run-info.txt (kill_cycle) and " + src,
                          note=f"lost and retired at cycle {retired[0]}"))
        n += 3
    save_answers(d / "answers.csv", out)


# ---------------------------------------------------------------- runs 1 and 2
def demo_record(path):
    """Events of a demo record as {event: [(tick, detail)]}, ranges expanded."""
    ev = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            tick, name, detail = int(r["tick"]), r["event"], r["detail"]
            m = re.match(r"(.*) repeated (\d+)x ticks (\d+)-(\d+)$", detail)
            if m:
                base, a, b = m.group(1), int(m.group(3)), int(m.group(4))
                assert b - a + 1 == int(m.group(2)), detail
                for t in range(a, b + 1):
                    ev.setdefault(name, []).append((t, base))
            else:
                ev.setdefault(name, []).append((tick, detail))
    for k in ev:
        ev[k] = sorted(set(ev[k]))
    return ev


RUN1 = RESULTS / "2026-10-18-ops-sat-pretty-on-board"


def demo_trace(path):
    """Per-tick signals from one demo record: outvoted and disagree are 1 in
    the tick of the event; live is 0 from the tick a copy is lost, retired,
    killed or halted."""
    ev = demo_record(path)
    stop = (ev.get("halted") or ev.get("stopped"))[0][0]
    last = stop if "halted" in ev else stop - 1
    outv = {(t, int(x)) for t, x in ev.get("outvoted", [])}
    dis = sorted({t for t, _ in ev.get("detected", [])})
    gone = {}
    for name in ("lost", "retired", "killed", "halted"):
        for t, x in ev.get(name, []):
            gone[int(x)] = min(t, gone.get(int(x), t))
    rows = []
    for t in range(1, last + 1):
        rows.append([t, *[int((t, r) in outv) for r in range(3)], int(t in dis),
                     *[int(not (r in gone and t >= gone[r])) for r in range(3)]])
    return rows, last, dis, ev


def sensor_row(trace, id_, src, ev, last):
    fixed = [t for t, _ in ev.get("sensor_upset", [])]
    return answer(trace, 1, id_, "injected", "self-test: one bit flipped in the software radiation sensor (memory with a known pattern)",
                  "(none)", 20, last, "", src,
                  note=f"not a copy fault: found and repaired at the sensor scan at tick {fixed[0]}")


def consistency():
    d = DATASET / "5-consistency"
    header = ["tick", "outvoted0", "outvoted1", "outvoted2", "disagree", "live0", "live1", "live2"]
    out = []
    n = 1
    for trace, segment in (("trace.csv", "shrink"), ("trace-tmr.csv", "tmr")):
        rows, last, dis, ev = demo_trace(RUN2 / f"quorum-{segment}.csv")
        write_trace(d / trace, header, rows)
        src = f"run 2 quorum-{segment}.csv; schedule opssat/faults.lifecycle.txt"
        tmr = segment == "tmr"
        out.append(sensor_row(trace, n, src, ev, last))
        out.append(answer(trace, 1, n + 1, "injected", "one bit flip in replica 2's working memory", "outvoted2",
                          30, 30, "2", src, note="outvoted once; replica 2 stays"))
        out.append(answer(trace, 1, n + 2, "injected", "replica 2 stops answering (hang)", "live2",
                          60, last, "", src, note="no output to compare: lost at tick 60, not a disagreement"))
        out.append(answer(trace, 1, n + 3, "injected", "replica 1 returns the same wrong value", "disagree",
                          120, (dis[-1] if tmr else 120), ("3;4" if tmr else "3"), src,
                          note=("two copies left disagree every tick and nothing says which is right" if tmr else
                                "two copies left disagree; the known-answer test names replica 1, retired at tick 120")))
        n += 4
        if not tmr:
            out.append(answer(trace, 1, n, "injected", "bit 0 of replica 0's result held at 0", "disagree",
                              1280, 1280, "3", src,
                              note="the last copy fails its self-check (known-answer test) at tick 1280; halt at 1281"))
            n += 1
    # run 1, fixed TMR: the stuck copy is outvoted until the kill leaves it in a pair
    trace = "trace-run1-tmr.csv"
    rows, last, dis, ev = demo_trace(RUN1 / "quorum-tmr.csv")
    write_trace(d / trace, header, rows)
    src = "run 1 quorum-tmr.csv; schedule opssat/faults.5min.txt"
    out.append(sensor_row(trace, n, src, ev, last))
    out.append(answer(trace, 1, n + 1, "injected", "one bit flip in replica 2's working memory", "(none)",
                      60, 60, "", src, note="outvoted by the other two; this record has no outvote lines"))
    out.append(answer(trace, 1, n + 2, "injected", "replica 1 returns the same wrong value", "disagree",
                      120, last, "3;4", src,
                      note=("outvoted by replicas 0 and 2 until tick 239 (no outvote lines in this record); "
                            f"after the kill the two copies left disagree every tick from {dis[0]} to {dis[-1]}")))
    out.append(answer(trace, 1, n + 3, "injected", "replica 0's process killed", "live0",
                      240, last, "", src, note="no output to compare; it leaves replica 1 in a pair"))
    save_answers(d / "answers.csv", out)


def mystery():
    """Run 4, segment 1 (resets on), as the manager saw it: no injector
    events, so the trace shows the responses, not the faults behind them.
    Its answer key is not in this folder."""
    d = DATASET / "mystery"
    d.mkdir(exist_ok=True)
    summary = (RUN4 / "summary-reset.txt").read_text()
    cycles = int(re.search(r"cycles=(\d+)", summary).group(1))
    kinds = {
        "ReplicaRetired": ("lost", r"Replica (\d) retired \(LOST.* at cycle (\d+)"),
        "ReplicaReset": ("reset", r"Replica (\d) reset .* at cycle (\d+)"),
        "AdmitRequested": ("test", r"Admitting replica (\d) at cycle (\d+)"),
        "ReplicaAdmitted": ("admitted", r"Replica (\d) admitted at cycle (\d+)"),
        "AdmitFailed": ("refused", r"Replica (\d) not admitted .* at cycle (\d+)"),
        "ResetsExhausted": ("kept_out", r"Replica (\d) kept out at cycle (\d+)"),
    }
    ev, disagree, withheld, mode_at = set(), set(), set(), {}
    for name, text in fprime_events(RUN4 / "events-reset.txt"):
        if name in kinds:
            sig, pat = kinds[name]
            m = re.match(pat, text)
            if not m:
                raise SystemExit(f"unexpected {name}: {text}")
            ev.add((sig, int(m.group(1)), int(m.group(2))))
        elif name == "DisagreementCaught":
            disagree.add(int(re.search(r"at cycle (\d+)", text).group(1)))
        elif name == "CycleWithheld":
            withheld.add(int(re.match(r"Cycle (\d+) withheld", text).group(1)))
        elif name == "ModeChanged":
            m = re.match(r"Mode \w+ \((\d)\) -> \w+ \((\d)\) at cycle (\d+)", text)
            mode_at[int(m.group(3))] = int(m.group(2))
    sigs = [k[0] for k in kinds.values()]
    header = ["cycle"] + [f"{sig}{r}" for sig in sigs for r in range(3)] + ["disagree", "withheld", "mode"]
    rows, mode = [], 0
    for c in range(1, cycles + 1):
        mode = mode_at.get(c, mode)
        rows.append([c] + [int((sig, r, c) in ev) for sig in sigs for r in range(3)]
                    + [int(c in disagree), int(c in withheld), mode])
    write_trace(d / "trace-flown.csv", header, rows)


def main():
    rows = run4()
    ranges(rows)
    rates(rows)
    relationships(rows)
    control_sequences()
    consistency()
    mystery()
    print("written:", ", ".join(sorted(str(p.relative_to(DATASET)) for p in DATASET.rglob("*.csv"))))


if __name__ == "__main__":
    main()
