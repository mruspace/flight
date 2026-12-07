# OPS-SAT fault dataset for runtime verification

Labeled fault traces from Mru Flight's four runs in orbit on ESA's OPS-SAT
PRETTY satellite (experiment exp4051, October 18 to November 20, 2026), in
the input format of the [R2U2](https://github.com/R2U2/r2u2) runtime
monitor. Every fault has a known type, signal and time, so every trace has
an exact answer key.

There are five exercises, one for each runtime pattern in a VSTTE 2016
paper on specification ([reference](#reference)): Ranges, Rates, Relationships, Control
Sequences and Consistency Checks. Each has R2U2 traces, a reference
specification, R2U2's verdicts for it, and an answer key in a separate file,
so the traces also work as exercises: find the faults first, then check.
Two [mystery traces](#the-mystery-traces) have no answer key in this folder.

## What the data is

- **Every fault was injected on purpose, by software, on a schedule** written
  before each run. None came from radiation or a hardware failure.
- **Runs 1 to 3** (exercises 4 and 5) **and run 4, segment 1** (the flown
  mystery trace): the traces are the event records the satellite sent down,
  expanded to one row per tick or cycle.
- **The bench mystery trace** is the one trace that did not fly: a run of
  Mru Flight's demo program on a laptop, with a fault schedule that is not
  published ([below](#the-mystery-traces)).
- **Run 4 sensors** (exercises 1 to 3): three simulated sensors ran on the
  satellite's processor. The satellite sent down their event log, not every
  reading. The readings are deterministic, so
  [`tools/rebuild_run4.py`](tools/rebuild_run4.py) makes them again from the
  flown seed and settings, and checks them against every value in the
  downlinked log ([how](#the-run-4-sensor-readings)).

The runs themselves, with the prediction written before each one, are in the
repository [README](../../../README.md#in-orbit) and
[`opssat/results`](../../results).

## Exercises

Row n of a trace is R2U2 time step n - 1. The first column is the tick or
cycle of the run, so a verdict at step s is about cycle s + 1.

| Exercise | Pattern | Source | Traces | Faults labeled |
|---|---|---|---|---|
| [1-ranges](1-ranges) | A reading stays in its plausible range | Run 4, segment 4, cycles 1 to 259 | `trace.csv`: 3 sensors, 259 rows | 2 |
| [2-rates](2-rates) | Value changes stay within realistic bounds (here: a jump, and a reading that stops changing) | Run 4, segment 4, cycles 1 to 399 | `trace.csv`: 2 sensors, 399 rows | 2 |
| [3-relationships](3-relationships) | Three sensors of one quantity agree within a tolerance | Run 4, segment 4, cycles 1 to 399 | `trace.csv`: 3 sensors and Mru's delivered value, 399 rows | 3, and 2 stretches where Mru delivered no value |
| [4-control-sequences](4-control-sequences) | An event follows another within a bound | Run 3 (F´ deployment), segments 1 and 2 | `trace.csv`: shrinking quorum, 449 cycles; `trace-tmr.csv`: fixed TMR, 349 cycles | 3 per trace |
| [5-consistency](5-consistency) | Copies of one computation give the same output | Run 2, segments 1 and 2; run 1, fixed TMR | `trace.csv`: run 2 shrinking quorum, 1,281 ticks; `trace-tmr.csv`: run 2 fixed TMR, 750 ticks; `trace-run1-tmr.csv`: run 1 fixed TMR, 4,500 ticks | 5, 4 and 4 |

Each exercise folder has:

- `trace.csv` (and any other `trace-*.csv`): the R2U2 input, a header line
  `# name,name,...` and one row per cycle or tick.
- `spec.c2po`: a reference specification in C2PO, with the formula IDs in
  its comments.
- `expected-verdicts.txt` (one per trace, named after it: `trace-tmr.csv`
  has `expected-verdicts-tmr.txt`): the output of the R2U2 C monitor for that
  specification and trace.
- `answers.csv`: the answer key, one row per fault. Columns: `trace`; `id`;
  `kind` (`injected`, or `response` for what Mru did); `fault`; `signal`
  (where it shows); `start_cycle`, `end_cycle` and the same as R2U2 steps
  (`start_step`, `end_step`); `flagged_by` (the formula IDs of the reference
  specification that flag it); `lag` (steps after `end_step` in which a flag
  still counts, 1 for the spike's step back down in exercise 2, else 0);
  `source`; `note`. A fault that the reference specification has no reason
  to flag (for example a hang in a consistency check) has no formula IDs.

The signals, in short:

- Run 4 (`s0`, `s1`, `s2`): readings in hundredths of a unit. The true value
  is a slow triangle from 200.00 to 220.00 (20000 to 22000) and back every
  400 cycles, and each reading has noise of up to 0.50. The faults: sensor 1
  spikes by +50.00 at cycles 60 to 62; sensor 2 drifts by +40.00 over 200
  cycles from cycle 120; sensor 0 freezes at cycle 260. `delivered` and
  `delivered_valid` are the value Mru's sensor voting delivered (tolerance
  2.00, a sensor excluded after 5 outlier cycles in a row) and whether it
  delivered one.
- Run 3: `corrupt2`, `stuck1`, `killed0` (faults), `kat1` (a known-answer
  test of replica 1) and `retire0` to `retire2` are 1 in the cycle of the
  event only; `mode` is the mode in force (0 vote, 1 compare, 2 self-check).
- Runs 1 and 2: `outvoted0` to `outvoted2` and `disagree` are 1 in the tick
  of the event; `live0` to `live2` are 0 from the tick a copy is lost,
  retired, killed or halted.

[`sources/run4-sensors.csv`](sources/run4-sensors.csv) is the full rebuilt
run 4 trace, with the true value per cycle.

## The mystery traces

Neither has a reference spec or an answer key in this folder.

**[`mystery/trace-flown.csv`](mystery/trace-flown.csv)** (practice) is run
4, segment 1 (399 cycles of 100 ms), as Mru's manager saw it: what it
noticed and what it did, not the faults behind it. Each signal is 1 in the
cycle of the event: per replica (0 to 2), `lost` (silent for too long),
`reset`, `test` (a known-answer test before taking it back), `admitted`,
`refused` (the test failed) and `kept_out` (no resets left); then
`disagree`, `withheld` (a cycle that delivered no result) and `mode` (0
vote, 1 compare, 2 self-check). More than one fault hit this segment, of
more than one kind: which replicas, when, and what kind? Write specs for the
reset protocol (lost, reset, test, then admitted or refused) and find where
it does not end in "admitted". This segment is described elsewhere in this
repository, so its answers can be looked up.

**[`mystery/trace-bench.csv`](mystery/trace-bench.csv)** (hard) did not
fly. It is 12,000 consecutive ticks from a run of Mru Flight's demo program
(v0.9.0) on a laptop: three replicas under fixed TMR, with faults from a
schedule and a random seed that are not published. Ticks count from the
start of the excerpt. The signals are those of exercise 5: `outvoted0` to
`outvoted2` and `disagree` are 1 in the tick of the event, and `live0` to
`live2` are 0 from the tick a copy is lost. Faults of more than one kind hit
this run. For each one: which replica, what kind (transient, intermittent or
permanent), and from which tick? When two copies disagree, which one is
wrong?

## Run it

You need Python 3.10 or later, Make and a C99 compiler. The verdicts here
come from R2U2 at commit
[`601f9931890d5409557d27a9a3c2027220c34821`](https://github.com/R2U2/r2u2/tree/601f9931890d5409557d27a9a3c2027220c34821)
(November 18, 2026).

```sh
git clone https://github.com/R2U2/r2u2.git
git -C r2u2 checkout 601f9931890d5409557d27a9a3c2027220c34821
make -C r2u2/monitors/c
R2U2=$PWD/r2u2
```

Then, in the same shell, go to this folder (`opssat/datasets/r2u2` in a
clone of [mruspace/flight](https://github.com/mruspace/flight)) and run one
exercise:

```sh
python3 $R2U2/compiler/c2po.py -q --booleanizer --trace 1-ranges/trace.csv \
    --spec 1-ranges/spec.c2po --output spec.bin
$R2U2/monitors/c/build/r2u2 spec.bin 1-ranges/trace.csv
```

The output has one verdict per line, `formula:step,T` or `formula:step,F`.
A line covers every step of that formula after its previous line, so one
line can stand for a run of equal verdicts.

All five at once: [`tools/check.py`](tools/check.py) compiles every
specification, runs R2U2 on every trace, compares the output with the
`expected-verdicts` files, and checks every answer key: each fault that
the reference specification is due to flag (a row with `flagged_by`) gets a
false verdict from those formulas between its first step and its last (plus
`lag`), and no false verdict falls outside a labeled fault.

```sh
python3 tools/check.py --r2u2 $R2U2
```

The last line it prints:

```
PASS: every fault the reference spec is due to flag is flagged in its window; no false verdict outside one
```

R2U2's Rust monitor (`r2u2_cli` 4.2.4, built from `monitors/rust/r2u2_cli`
at the same commit) gives the same verdicts on all eight exercise traces.

To grade a spec of your own, give the exercise and your file (its path from
this folder):

```sh
python3 tools/check.py --r2u2 $R2U2 --exercise 1-ranges --spec my-spec.c2po
```

It prints, for each fault, the first cycle your spec flags it, which of
your formulas did, and the first cycle the reference spec does; then every
false alarm (a false verdict outside all labeled faults). A fault counts as
flagged when any of your formulas is false in its window, even one written
for another fault, so check that the formulas named are the ones you meant.

## Questions to try

1. **Ranges.** The range check flags the spike at cycle 60, but the drift
   only from cycle 162, 42 cycles after it starts. Write a spec that catches
   the drift sooner, with no false alarms. How narrow can `LOW` and `HIGH`
   be before noise alone gives a false verdict?
2. **Rates.** Why do the step formulas start `prev` at 20000 and not at 0?
   The noise of a reading takes one of 101 values: how likely are 5 equal
   readings in a row by chance, and how many would you ask for?
3. **Relationships.** From cycle 279 on, Mru delivers a value in only one
   cycle (282). Why can no spec over `s0` to `s2` alone say which sensor is
   wrong from then on? Write a
   spec for Mru's own output: whenever it delivers a value, at least two
   sensors are within `TOL` of it. Does Mru ever break it?
4. **Control sequences.** Fixed TMR breaks one rule from cycle 120. Which
   one, and what does the shrinking quorum do instead? Add a rule that the
   mode never goes back to an earlier one: does it hold in both traces?
5. **Consistency checks.** In `trace-run1-tmr.csv`, replica 1 is stuck from
   tick 120, but the first false verdict comes at tick 240. Why, and what
   would the trace need for a spec to see it at tick 120? `resolved` fails
   in fixed TMR and never in the shrinking quorum: what does the shrinking
   quorum do within 3 ticks that fixed TMR does not?

## The run 4 sensor readings

Segment 4 of run 4 ran `SensorSim`, a test-only F´ component: three
simulated sensors of one known value, with noise from a seeded generator
and three scheduled faults, feeding Mru's `SensorVoter`. The settings are in
[`opssat/run4/sensor.seq`](../../run4/sensor.seq): seed 1, noise 50,
accuracy 150, tolerance 200, exclude after 5, and the three faults, for 399
cycles of 100 ms.

[`tools/rebuild_run4.py`](tools/rebuild_run4.py) ports `SensorSim`
([`SensorSim.cpp`](../../../fprime/Mru/Components/SensorSim/SensorSim.cpp))
and `SensorVoter` with the `quorum` crate's sensor selection
([`sensor.rs`](../../../quorum/src/sensor.rs), the same at tag `v0.9.0`, the
version that flew) to Python, and compares the result with the downlinked
log:

```sh
python3 tools/rebuild_run4.py --check ../../results/2026-11-20-ops-sat-pretty-on-board-run4
```

```
SensorOutlier: flight log 10 lines, rebuild 10 (10 logged)
SensorExcluded: flight log 1 lines, rebuild 1 (1 logged)
SensorsDisagree: flight log 10 lines, rebuild 120 (10 logged)
flight: sensors: cycles=399 correct=279 wrong=0 unchecked=0 withheld=120 average_wrong=261
rebuild: sensors: cycles=399 correct=279 wrong=0 unchecked=0 withheld=120 average_wrong=261
GATE PASS: every logged line and every total matches
```

Each outlier line carries a reading and the agreed value (for example
"Sensor 1 outlier at cycle 60: 25590 against 20632"), and all 10 match. F´
logs at most 10 `SensorOutlier` and 10 `SensorsDisagree` events, so the
rebuild is compared with the first 10 of each; the totals cover all 399
cycles. Run through the `quorum` crate itself (Rust, tag `v0.9.0`), the
rebuilt readings give the same delivered value in all 399 cycles and the
same 131 event lines.

[`tools/make_dataset.py`](tools/make_dataset.py) writes every trace and
answer key in this folder from the rebuild and the records in
`opssat/results`.

## Reference

The five patterns are from:

Kristin Yvonne Rozier. "Specification: The Biggest Bottleneck in Formal
Methods and Autonomy." In *Proceedings of the 8th Working Conference on
Verified Software: Theories, Tools, and Experiments (VSTTE)*, volume 9971 of
Lecture Notes in Computer Science, pages 8 to 26, Springer, 2016.
[doi:10.1007/978-3-319-48869-1_2](https://doi.org/10.1007/978-3-319-48869-1_2)

R2U2 ([github.com/R2U2/r2u2](https://github.com/R2U2/r2u2), Apache-2.0 or
MIT). Its authors ask users to cite:

Chris Johannsen, Phillip Jones, Brian Kempa, Kristin Yvonne Rozier and Pei
Zhang. "R2U2 Version 3.0: Re-Imagining a Toolchain for Specification,
Resource Estimation, and Optimized Observer Generation for Runtime
Verification in Hardware and Software." In *Computer Aided Verification
(CAV 2023)*, pages 483 to 497, Springer, 2023.
[doi:10.1007/978-3-031-37709-9_23](https://doi.org/10.1007/978-3-031-37709-9_23)

Alexis Aurandt, Phillip H. Jones and Kristin Yvonne Rozier. "Towards a Safe,
Verified Runtime Monitor for Embedded Systems: R2U2 in Embedded Rust." In
*Proceedings of the 17th NASA Formal Methods Symposium (NFM 2025)*, Lecture
Notes in Computer Science, Springer, 2025.
[Extended version](https://temporallogic.org/research/R2U2Rust/R2U2_Rust_Extended.pdf)

## License

The data (the traces, answer keys, verdicts and `sources/`) is under
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). The code (`tools/`
and the `spec.c2po` files) is under Apache-2.0, like the rest of this
repository ([LICENSE](../../../LICENSE)).

To cite the dataset: Will Binns, "OPS-SAT fault dataset for runtime
verification", version 1.0, Zenodo, 2026,
[doi:10.5281/zenodo.24947161](https://doi.org/10.5281/zenodo.24947161). The
archived copy is this folder at commit
[`394b3b6`](https://github.com/mruspace/flight/tree/394b3b68330a114076f97a459b751bf37d601bb8/opssat/datasets/r2u2).

Contact: contact@mru.space
