# Standards and qualification

Qualification is done per mission, with the mission's hardware and operator.
This note lists the software standards a flight program applies, and maps what
Mru Flight brings to each kind of evidence those standards ask for. It names
each standard by number and title only; a mission's assessment cites the
clauses.

## Standards

| Agency | Standard | Title |
|---|---|---|
| NASA | NPR 7150.2 | NASA Software Engineering Requirements |
| NASA | NASA-STD-8739.8 | Software Assurance and Software Safety Standard |
| ESA (ECSS) | ECSS-E-ST-40C | Space engineering: Software |
| ESA (ECSS) | ECSS-Q-ST-80C | Space product assurance: Software product assurance |

## What Mru Flight brings

| Evidence a standard asks for | What exists | Where | Status |
|---|---|---|---|
| Unit verification | Unit tests of the core over every combination of a small value domain; tests of the C interface | `quorum/src/lib.rs`, `quorum-ffi/src/lib.rs`, `quorum-ffi/tests/` | Exists. Not traced to requirements. |
| Formal verification of critical code | Sixteen Kani proofs: four of the core's decision function, five of sensor selection, seven that the C interface gives the core's answer | `quorum/src/lib.rs`, `quorum/src/sensor.rs`, `quorum-ffi/src/lib.rs` | Exists. Scope: one decision at a time. Does not cover Health in the core, diagnosis, timing or the system. |
| Integration and system test | Scenario checks against the real binary (`scripts/scenarios.sh`); a parity system test between the F´ components and the demo | `scripts/scenarios.sh`, `fprime/Mru/Test/Parity/` | Exists. Faults are injected in software on general-purpose processors. |
| Performance and resource measurement | Bench of 300 runs per host on three host types; known-answer test coverage campaign | `scripts/bench.sh`, `scripts/kat-coverage.sh`, `bench/results/` | Exists. General-purpose processors, not flight hardware. |
| Test on the target processor | The OPS-SAT packages (the demo, releases v0.3.1 and v0.4.0; the F´ deployment, releases v0.7.0 and v0.9.0, the second with a cFS application) on the SEPP, the payload processor of ESA's OPS-SAT PRETTY: on the FlatSat on October 16, 21 and 28 and November 20, 2026, and in orbit on October 18, 22 and 28 and November 20, 2026 | `opssat/results/`, `docs/opssat.md` | Exists. Four runs in orbit, three software replicas on one processor, in user space, faults injected from a schedule or an F´ command sequence, and in run 4 real bit flips made by software. |
| Continuous integration and configuration control | CI on Linux x86_64, Linux ARM64 and macOS; static ARM builds tested under emulation; Kani on every change; tagged releases with checksums | `.github/workflows/` | Exists. |
| Software requirements | F´ requirements note | `docs/fprime-requirements.md` | Draft. Not baselined or reviewed by a program. |
| Software design | F´ design notes | `docs/fprime-design.md`, `docs/fprime-design-fpp.md` | Draft. |

## Done with the mission

These steps depend on the mission's requirements, hardware and operator:

- Software classification and safety criticality assessment.
- The software development plan and the software assurance plan.
- Requirements traceability from mission requirements to code and tests.
- Independent verification and validation.
- Hardware-in-the-loop testing on the mission's processors, with resets and power cuts. The scripts are ready (`scripts/board.sh`, [docs/board.md](board.md)).
- Radiation testing on the mission's hardware. Run 4 on November 20, 2026 tested the response to 173 real bit flips made by software in the replicas' memory.

## Planned in this repository

- Structural coverage measurement (statement, decision, MC/DC).
- A coding standard and a check that the code meets it.
- A qualification plan for the Rust toolchain (compiler, `core` library, Kani).

## Questions

Email [contact@mru.space](mailto:contact@mru.space).
