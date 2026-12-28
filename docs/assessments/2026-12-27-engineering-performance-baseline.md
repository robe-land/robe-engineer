# Historical engineering performance baseline

**Measurement date:** 2026-12-27  
**Observation period:** 2026-11-22 through 2026-12-27 (UTC)  
**Status:** Point-in-time aggregation of locally persisted evidence; not a
verification-policy change, performance target, or implementation backlog.

## Executive summary

This baseline aggregates persisted lifecycle JSON from the accessible
Robe Engineer and RobeGames checkouts. It includes the main Git metadata roots,
registered linked-worktree metadata, and the separate local
`design-baseline-20261212` RobeGames checkout.

The scan found 359 recorded lifecycle execution events (266 success, 93
failure), 573 integration events, 34 focused-verification receipts, 115
checkpoints, 332 workspace audits, 84 readiness snapshots, 78 integration
evidence snapshots, and 81 commit snapshots. There were no JSON parse errors
in the scanned record families. These are counts of persisted records, not a
claim that every CLI invocation or every remote CI run is captured.

The history shows substantial variation by operation and candidate change
type. For example, median readiness-command duration ranged from 0.040 seconds
for the RobeGames documentation-classified sample to 100.199 seconds for its
application-classified sample. The documentation sample is right-skewed
(p90 70.544 seconds), and the categories have different small sample sizes and
workflow contexts. These measurements do not establish that any configured
check is unnecessary.

The machine-readable measurements and definitions are in
[`2026-12-27-engineering-performance-baseline.json`](./2026-12-27-engineering-performance-baseline.json).

## Data coverage

| Repository | Local metadata roots scanned | Observation period (UTC) |
| --- | ---: | --- |
| Robe Engineer | 2 | 2026-11-22 02:06:38.528479 to 2026-12-27 03:13:16.060539 |
| RobeGames | 5 | 2026-12-01 18:33:56.393364 to 2026-12-27 02:49:52.966936 |

The Robe Engineer roots are its primary checkout and the registered
documentation linked worktree. RobeGames includes its primary checkout,
three registered linked worktrees, and the separate local
`design-baseline-20261212` checkout. The scan read these record families:

- `engineering-lifecycle-events/*.json`
- lifecycle `integration-events`, `focused-verification`, and `checkpoints`
- `workspace-audits`
- current `evidence.json`, `integration-evidence.json`, and `commit.json`
  snapshots

| Persisted record family | Robe Engineer | RobeGames | Total |
| --- | ---: | ---: | ---: |
| Lifecycle execution events | 93 | 266 | 359 |
| Integration events | 111 | 462 | 573 |
| Focused-verification receipts | 20 | 14 | 34 |
| Checkpoints | 32 | 83 | 115 |
| Workspace audits | 85 | 247 | 332 |
| Readiness evidence snapshots | 34 | 50 | 84 |
| Integration evidence snapshots | 32 | 46 | 78 |
| Commit snapshots / lifecycle contexts | 33 | 48 | 81 |

All scanned JSON records parsed successfully. Snapshot families are mutable
per-context files: these counts represent the snapshots present at scan time,
not the number of all historical attempts. Execution events, integration
events, focused receipts, checkpoints, and workspace audits are counted from
their persisted records.

## Lifecycle execution events

Recorded event outcomes are command outcomes, not judgments about product
quality or the validity of a candidate. Success rates below use the event
records as their denominator; failed invocations that never produce an event
are not represented.

| Repository | Recorded outcomes | Success rate | Duration median / p90 |
| --- | --- | ---: | ---: |
| Robe Engineer | 83 success, 10 failure (93) | 89.2% | 0.090 / 96.201 sec |
| RobeGames | 183 success, 83 failure (266) | 68.8% | 0.078 / 107.250 sec |
| Combined | 266 success, 93 failure (359) | 74.1% | Not pooled; see per-command rows |

The command breakdown gives the number of recorded events, failures, median
duration, and nearest-rank p90 duration. All durations are seconds.

| Robe Engineer command | Events | Failed | Median | p90 |
| --- | ---: | ---: | ---: | ---: |
| `approve` | 5 | 1 | 0.064 | 0.153 |
| `architecture-review` | 4 | 0 | 0.062 | 0.159 |
| `checkpoint` | 21 | 1 | 0.073 | 0.149 |
| `commit` | 10 | 0 | 0.270 | 0.341 |
| `continue` | 16 | 1 | 0.062 | 0.165 |
| `integrate` | 4 | 1 | 230.107 | 241.839 |
| `review` | 9 | 0 | 98.869 | 125.912 |
| `status` | 7 | 6 | 0.009 | 0.059 |
| `workspace-audit` | 17 | 0 | 0.028 | 0.110 |

| RobeGames command | Events | Failed | Median | p90 |
| --- | ---: | ---: | ---: | ---: |
| `approve` | 9 | 2 | 0.076 | 0.144 |
| `architecture-review` | 14 | 2 | 0.085 | 0.361 |
| `checkpoint` | 55 | 8 | 0.070 | 0.087 |
| `commit` | 69 | 38 | 94.088 | 107.879 |
| `continue` | 40 | 3 | 0.070 | 0.097 |
| `integrate` | 5 | 3 | 95.966 | 446.379 |
| `resume` | 9 | 4 | 114.960 | 515.923 |
| `review` | 23 | 9 | 105.435 | 144.361 |
| `status` | 17 | 14 | 0.010 | 0.068 |
| `workspace-audit` | 25 | 0 | 0.032 | 0.091 |

The lifecycle event files do not provide universal invocation telemetry.
Commands such as `start`, `project-reconcile`, and `verify-protection` do not
write these execution events; failures before event creation may also be
absent. In particular, a recorded `status` or `approve` failure is an observed
command result and does not by itself identify its cause.

### Repeated operations

Repeated groups are grouped by persisted feature identity and command name.
An excess invocation is each event after the first in a group.

| Repository | Feature-command groups | Repeated groups | Excess invocations | Maximum in one group |
| --- | ---: | ---: | ---: | ---: |
| Robe Engineer | 39 | 20 | 54 | 10 |
| RobeGames | 88 | 50 | 178 | 27 |

These are repeats in persisted lifecycle events, not a complete count of
repeated tests or CI retries. Snapshot overwrites and unrecorded invocations
limit historical reconstruction.

## Verification effort by candidate work type

Candidate work type is derived from the changed paths of the candidate commit
in each available `commit.json`: `documentation`, `application`,
`engineering_tooling`, or `mixed`. This is a path-based candidate-commit
classification, not a semantic label for the whole issue, branch, or PR.

The following table reports recorded readiness command durations and commit
gate command durations. `n` is the number of command results with a valid
duration; median and p90 are seconds. All included command results and commit
gate results were successful. A missing command result remains a missing
measurement, not a success.

| Repository | Candidate work type | Readiness n | Readiness median / p90 | Commit-gate n | Commit-gate median / p90 |
| --- | --- | ---: | ---: | ---: | ---: |
| Robe Engineer | Documentation | 15 | 26.055 / 97.016 | 15 | 0.028 / 0.035 |
| Robe Engineer | Engineering tooling | 2 | 57.422 / 90.182 | 2 | 0.052 / 0.057 |
| Robe Engineer | Mixed | 17 | 27.051 / 51.756 | 16 | 0.045 / 0.094 |
| RobeGames | Application | 7 | 100.199 / 105.219 | 7 | 96.805 / 107.137 |
| RobeGames | Documentation | 13 | 0.040 / 70.544 | 13 | 0.038 / 77.568 |
| RobeGames | Engineering tooling | 6 | 83.170 / 106.390 | 5 | 91.713 / 121.952 |
| RobeGames | Mixed | 23 | 57.551 / 88.997 | 23 | 55.284 / 90.964 |

There are 81 current candidate commit snapshots: Robe Engineer has 15
documentation, 2 engineering-tooling, and 16 mixed candidates; RobeGames has
7 application, 13 documentation, 5 engineering-tooling, and 23 mixed
candidates. The current commit-gate snapshots all report success. These are
surviving per-context snapshots, not a complete log of every commit-gate
attempt.

| Context measure | Robe Engineer | RobeGames |
| --- | ---: | ---: |
| Distinct feature labels in execution events | 6 | 16 |
| Distinct branch contexts in checkpoints | 10 | 24 |
| Lifecycle contexts with commit snapshots | 33 | 48 |
| Distinct candidate commits in snapshots | 33 | 48 |
| Integration IDs / execution IDs | 3 / 3 | 7 / 14 |

The available records do not provide a consistent work-item key across both
repositories, so measurements are not presented as work-item-level rates.
Candidate commits, feature labels, checkpoint branches, and integration
identities are separate grouping dimensions.

Readiness evidence contains 34 successful Robe Engineer snapshots. RobeGames
has 47 successful, 2 failed, and 1 unknown snapshot; its 2 failed snapshots
also report failed visual verification. All 49 recorded readiness command
results in RobeGames succeeded. Thus a successful command result is not
equivalent to a successful overall evidence snapshot.

### Verification-policy finding retained

- **Mandatory lifecycle gates:** Robe Engineer configures
  `python3 .githooks/check-staged.py` as its commit gate and `./scripts/verify`
  as its readiness gate. Its verifier compiles Python, discovers and runs the
  test suite, then checks metadata; it has no changed-path shortcut.
  RobeGames configures `./scripts/verify` for both commit and readiness.
- **Changed-input-triggered scope:** RobeGames runs documentation checks and
  classifier tests only when the changed set contains documentation and all
  other changed paths are in the explicit support-file allowlist. Application,
  other unallowlisted, or unprovable changed paths fail closed to full
  verification. This is an input-driven branch of the configured verifier,
  not a discretionary policy exception.
- **Discretionary focused checks:** `verify-focused` is a configured targeted
  diagnostic and does not replace readiness evidence. The stored focused
  receipts show 12 success and 8 failure in Robe Engineer, and 10 success and
  4 failure in RobeGames.
- **Repeated verification:** `review` was recorded 9 times in Robe Engineer
  and 23 times in RobeGames. Repeated event groups and the multiple snapshots
  show that checks can recur across lifecycle contexts; snapshot files do not
  preserve every overwritten readiness attempt.

The previous documentation increment reported that the full Robe Engineer
verifier passed 159 tests. The persisted context for candidate
`aa054b9353ffde37d3f1f3375545000bf290bb2f` contains a successful staged-check
receipt of 0.046624 seconds and a checkpoint, but no readiness or integration
evidence snapshot. The 159-test run is therefore retained as previously
reported verification evidence, not counted as a persisted readiness
measurement in this dataset.

No check is recommended for removal on the basis of these samples. Work-type
groups are uneven, candidate classifications are path-based, and recorded
durations include differing command paths and environments.

## Integration phases

Integration events have no explicit duration field. The table uses differences
between matching local `occurred_at` start and terminal-event timestamps with
the same integration and execution identifiers. CI waits end only on terminal
passed/failed results; pending polls are excluded. These are local observed
wall spans, not authoritative runner durations.

| Phase | Robe Engineer n / median / p90 sec | RobeGames n / median / p90 sec |
| --- | ---: | ---: |
| Candidate push | 3 / 1.953 / 2.085 | 7 / 1.661 / 2.611 |
| PR creation | 3 / 3.022 / 3.497 | 7 / 2.759 / 3.050 |
| Final verification | 3 / 98.803 / 98.891 | 14 / 92.488 / 98.168 |
| CI wait | 3 / 119.282 / 129.595 | 7 / 300.325 / 385.978 |
| Pre-merge checks | 2 / 0.944 / 0.981 | 7 / 0.938 / 0.987 |
| Merge | 2 / 4.405 / 4.407 | 7 / 3.949 / 4.504 |

The event logs contain 3 Robe Engineer and 7 RobeGames integration IDs. They
contain 3 and 14 distinct integration execution IDs respectively. Recorded
CI status observations include 33 pending and 2 passed in Robe Engineer, and
156 pending and 7 passed in RobeGames. Pending observations are polls, not
distinct CI runs.

RobeGames has 9 recorded `resume` command events (5 success, 4 failure), 6
`integration_resumed` events, 2 `interruption_recovered` events, and 1
`integration_continued` event. These records demonstrate existing recovery
activity, but they do not establish complete recovery-attempt coverage.

## Definitions and limitations

- **Counts:** each successfully parsed JSON file matching a scanned record
  family is one record; parse errors are reported separately.
- **Outcome rates:** based only on recognized event outcomes in the stated
  denominator. Unknown or not-run values are kept separate.
- **Durations:** use persisted finite, non-negative `duration_seconds`.
  `n` is the number of valid measurements; p90 uses the nearest-rank method.
  Durations from different command classes or phases are not added together.
- **Work type:** classified from candidate commit paths available through
  local Git object databases. It may not describe all work in the candidate
  branch or work item.
- **Snapshot/history distinction:** readiness, integration-evidence, and
  commit JSON files are mutable snapshots. Event files, focused-verification
  receipts, checkpoints, and workspace audits are historical records, but
  their command coverage is still incomplete.
- **Local-only scope:** all records were read from local Git metadata. No
  GitHub or CI API was queried. A fresh clone does not reproduce these local
  files unless copied separately; loss of the relevant Git metadata loses
  them.
- **No historical query interface:** this is a one-time offline aggregation
  over accessible checkouts, not a new CLI capability or telemetry service.
  It cannot establish measurements from inaccessible workspaces or other
  machines.
- **Comparability:** future baselines should use these definitions, report
  their checkout inventory and cutoff, and write a new dated Markdown/JSON
  pair rather than overwriting this snapshot. See the companion JSON for the
  exact source inventory and structured record-level aggregates.

The scan changed no lifecycle state, verification policy, candidate, or
integration state.
