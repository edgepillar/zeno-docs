# R2 — What does proving WASM cost?

**Status** Draft V2 limits with checkpoint measurements and 74 Phase 1 transition comparisons.

**Spec** [Phase 2 §4.7 and §5](../../phase-2/SPEC.md#47-proving-budget)

## Findings

The calibrated Phase 1 budget is `MaxInputGas = 100_000_000` over at most `MaxBatchInputs = 64`. The maximum sum of authorized input budgets is 6.4 billion gas. These prices protect the native Go executor. They include the E2-29 load, returned-blob and witness charges and the 64 KiB pre-copy blob cap. Preserve the 226-case behavior defined by the pinned suite as the Rust baseline. [Phase 1 gas and receipts](../../phase-1/SPEC.md#10-plasma-and-gas)

Evaluate the 50, 100 and 200 million gas candidate caps against measured
V2 guest workloads and proving stages. The Phase 1 authorized ceiling
and the observed ratios of guest clock to charged Phase 1 gas measure
different quantities. A V2 cycle budget needs calibrated prices and
a measurement of complete batch work.

## Checkpoint execution measurements

All three ranges use the same authenticated Linux ELF and fixture policy
binding. The first two inputs are Wasm calls. Input three is a deposit and
input four is a different Wasm call. Both runner jobs reproduced the drafts
and checked every 636-byte claim committed by the guest. The two- and
three-input drafts match the retained range pins.

| Range | Inputs | Authorized gas | Witness (B) | Guest clock units | amd64 median (ms) | arm64 median (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `[3, 4)` | CallL2 | 10,000,000 | 3,144 | 10,020,683 | 200 | 220 |
| `[0, 2)` | CallL2 + CallL2 | 20,000,000 | 6,660 | 31,069,473 | 220 | 530 |
| `[0, 3)` | CallL2 + CallL2 + Deposit | 30,000,000 | 8,208 | 32,113,637 | 220 | 550 |

The medians summarize 20 repeated child processes per stage on each Linux
runner. The full receipt also retains the first sample, observed p95 and
process peak RSS. Adding the fixture deposit to the two-call head also
changes the batch commitments. Its clock difference measures that combined
workload. Calibration requires representative inputs, the V2 pricing
profile and independent proof runs. Core/Compress, wrapping and Settlement
activation remain open.
[Execution matrix and measurements](https://github.com/edgepillar/zeno-phase2-experiments/blob/6721f442cf8361639a073c893b21915edd47fbb2/research/proving/sp1-plonk/checkpoint-matrix-results.json)

## Phase 1 transition outcomes

The Linux arm64 SP1 v6.10.0 guest was rebuilt to the released ELF
digest and replayed 74 pinned CallL2 and Deposit vectors. The 52
successful cases reproduced their previous inputs, outputs and
clock counts. Twenty-two additional cases cover contract reverts,
gas exhaustion and storage quota refusals. The Go executor matched
each frozen status, gas charge, receipt, witness key set and state
root. The guest committed the same result bytes in all 74 cases.
The 22 non-success outcomes preserved their pre-state roots.

| Outcome | Cases | Charged V1 gas | SP1 guest clock units |
| --- | ---: | ---: | ---: |
| Success | 52 | 40,459–349,809 | 3,935,788–18,088,509 |
| Revert | 7 | 39,405–60,121 | 3,914,809–4,792,498 |
| Out of gas | 12 | 38,706–107,009 | 3,701,666–7,472,012 |
| Storage quota exceeded | 3 | 73,349–140,167 | 3,950,171–7,500,262 |

Successful cases used 31.9–254.0 guest clock units per charged
Phase 1 gas unit, with a median of 97.1. 51 of 52 successes
and all 22 non-success cases exceeded the earlier illustrative ratio
of 40. The measurements cover full snapshots and Go-instrumented
Wasm. V2 budgets and proof latency require representative batched
witnesses, complete corpus parity, calibrated prices, and measured
Core/Compress and wrapping.
[Case-level results and test records](https://github.com/edgepillar/zeno-phase2-experiments/blob/758224e7aa9b9d6d555c44561d6adbae4fa7f1f0/research/proving/sp1-plonk/metering-outcome-results.json)

## Deployment lifecycle execution

The Go driver replayed a synthetic 17-input domain lifecycle with
deployment start, one- and two-chunk staging, finalization, upgrade,
storage purchase, ownership transfer and renunciation. The source-built
SP1 v6.10.0 guest matched six 540-byte claims. Each claim carries the
program key of the released guest.

| Range | Inputs | V1 witness bytes | V1 guest clock units | V2 witness bytes | V2 guest clock units |
| --- | ---: | ---: | ---: | ---: | ---: |
| `[0, 17)` | 17 | 68,930 | 2,641,912,835 | 67,846 | 2,628,812,822 |
| `[0, 3)` | 3 | 17,571 | 1,817,734 | 17,571 | 1,817,758 |
| `[3, 17)` | 14 | 51,688 | 2,640,129,354 | 50,604 | 2,627,029,679 |

Both profiles reached the same final root after the staged prefix
and resumed suffix as in one complete batch. Each full fixture claim
records 72 fee units and 20 million authorized gas. The three
staging inputs carried zero authorized gas. Include
deployment and administration in the structural work budget.

The V1 fixture opened staged state against its synthetic anchor.
The V2 fixture derived the consumed-stage commitment from typed Go
deployment records. V2 Settlement admission, maximum-workload
qualification and proof generation remain open.
[Case-level records](https://github.com/edgepillar/zeno-phase2-experiments/blob/29391b750ff94db5cb14992c2e01995fba3dcf35/research/proving/sp1-plonk/deployment-lifecycle-results.json)

### Native Rust deployment compiler

The experimental SP1 guest validates and instruments deployment WASM in
Rust using the E2-29 gas table. SP1 6.10.0 replayed the same six Go lifecycle
witnesses with the archived Linux Go WASI ELF and the macOS ARM64-built
Rust ELF. Both produced the same 540-byte claims in all six cases.

| Metric | Go WASI | Native Rust | Change |
| --- | ---: | ---: | ---: |
| Guest ELF size | 8,517,544 B | 4,024,768 B | 52.7% smaller |
| V2 guest clocks, `[0, 17)` | 2,628,812,822 | 120,534,079 | 21.81× lower |
| V2 guest clocks, `[3, 17)` | 2,627,029,679 | 118,747,547 | 22.12× lower |

The compiler comparison covered the 216 WASM inputs in the pinned corpus
and all five SDK contracts. It matched 183 compiled modules byte for byte
and matched 38 rejections. The ten remaining corpus entries carry no WASM
module. The Rust ELF also matched all 74 Phase 1 transition outputs.
The earlier 100-fold clock reduction was a target. Proof generation
remains open.
[Measurements and fixture digests](https://github.com/edgepillar/zeno-phase2-experiments/blob/8080bf11fcdf2ee8440178b143f4972e69637dba/research/proving/sp1-plonk/default-native-guest-results.json) ·
[Compiler parity runner](https://github.com/edgepillar/zeno-phase2-experiments/blob/8080bf11fcdf2ee8440178b143f4972e69637dba/SP1-GUEST.md#check-native-compiler-parity)

### Witness byte limits on the lifecycle

Use the same 17-input V2 fixture to compare a one-compiler-input limit
with that limit plus a 50,000-byte witness cap. The TypeScript planner
selected each prefix and matched the independently generated Go witness
byte for byte. SP1 committed the expected 540-byte claim for each of
the six batches.

| Fixture policy | Ordinal range | Witness bytes | Authorized gas | Guest clock units |
| --- | --- | ---: | ---: | ---: |
| Compiler limit | `[0, 9)` | 56,932 | 10,000,000 | 1,602,348,732 |
| Compiler limit | `[9, 16)` | 10,674 | 10,000,000 | 1,396,885,443 |
| Compiler limit | `[16, 17)` | 898 | 0 | 1,113,217,660 |
| Witness cap | `[0, 5)` | 35,971 | 0 | 1,565,401,082 |
| Witness cap | `[5, 16)` | 31,635 | 20,000,000 | 1,433,867,991 |
| Witness cap | `[16, 17)` | 898 | 0 | 1,113,217,660 |

The first five inputs occupy 35,971 witness bytes. At 35,970 bytes,
the first prefix contains four inputs. Both tested partitions finish
at the full replay's state root and admitted-prefix hash. The bounded
partition moves the first call's 10 million authorized gas into the
second batch while preserving the 20 million total across the range.

The bounded split reduced the largest batch from 2.629 billion to
1.565 billion guest clock units. The three executions together used
4.112 billion units, 56.4% above the uninterrupted fixture. The
compiler-only split used almost the same total. Measure both the
largest eligible batch and aggregate work when evaluating a policy.
The 50,000-byte cap is a fixture parameter. V2 metering and production
proof sizing require end-to-end measurements.
[Partition witnesses and claim digests](https://github.com/edgepillar/zeno-phase2-experiments/blob/dbcc26bb8dfa264a05aec00057e611e9a99221dd/research/proving/sp1-plonk/deployment-partition-results.json)

## Proposed budget

Give the validity profile an independent, network-enforced `MaxBatchGas`. Build a contiguous prefix whose sum of authorized execution budgets and deterministic structural allowances fits the cap. Commit the checked total as `totalBatchGas`. The guest recomputes it from the inputs authenticated by R9. Settlement checks the public total against the active policy before accepting the proof. The counter uses checked arithmetic across all input kinds.

Keep `MaxInputGasV2` at or below `MaxBatchGas`, and ensure each supported input kind fits by itself including any batch overhead charged to that input. Reject newly admitted inputs outside that envelope before they enter the stream. When lowering a limit, drain the pending range under the previous rules or activate a fresh domain with a migration plan. A valid input at the cursor must remain batchable. The Phase 1 receipt rules for zero-gas deploy and storage operations are preserved in their profile.

Bound non-gas work separately. Include deployment validation and host call counts, canonical input bytes, decoded result sizes, witness bytes and entries, and per-batch receipt and outbox sizes. Charge repeated accesses according to their actual guest cost, while retaining an independent bound on distinct witness keys. A cap on the sum of budgets also bounds batches of high-cap inputs whose actual receipts consume little gas.

## Metering version 2

Keep deterministic static prices in `metering_version = 2`. Derive them for the pinned guest and wasmi configuration from a conservative envelope across opcodes, host operations, memory, module preparation, effects and witness verification. Measure hot and cold paths. Include the cost of code and value lengths, root updates, and proof verification. Requalify when toolchain, interpreter or circuit changes. Bind the metering profile to the domain program key and the policy checked at batch acceptance.

Run the existing execution vectors first under the Phase 1 profile to establish semantic parity. A separate V2 fixture set fixes the new budget and gas outcomes while preserving application semantics where the new limits allow the input. Benchmark the guest on accepted, failed and bounded heavy inputs, and record instruction cycles, hash permutations, memory, witness bytes, shard counts, native execution, proof and wrap latency, and peak RAM. Measure aggregate work and latency at the candidate caps. Track median and tail results with enough repetitions for `T` and `T₂` decisions. [R1](R1-zkvm-selection.md), [R3](R3-smt-hash.md), [R5](R5-proving-economics.md)

## Decision needed

Choose a cap and proof latency target after the selected guest completes the matrix on the agreed local configuration and on the fallback prover lane. Verify that the next admitted input fits on its own during the version transition. The Phase 3 SMT host timings provide work estimates and test cases for this matrix.

## Check pending gas before changing limits

Validate the candidate policy with the complete authenticated pending
range before activation. Keep the previous policy active if an
admitted input cannot fit by itself. Bind the page range to the domain
and its accepted and admitted prefix commitments at the activation
checkpoint. Authenticate the pages and apply the update atomically. [SPEC §4.7](../../phase-2/SPEC.md#47-proving-budget),
[reference](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/batch-budget.mts),
[conformance tests](https://github.com/edgepillar/zeno-phase2-experiments/blob/dbcc26bb8dfa264a05aec00057e611e9a99221dd/research/proving/batch-budget.test.mts).

The complete-queue fixture tightens both gas ceilings with 130 pending inputs over three pages. The selected prefixes consume all inputs in 66 batches and validate every claimed gas total. [Queue transition results](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/batch-budget-transition-results.json)

The reference preflight rereads the authenticated checkpoint and both
pending-range commitments before returning the audited gas policy and
witness byte limit together. A
synthetic four-input run verified the complete range through two pages.
The checkpoint-change case requires another audit before activation.
The native Settlement transition remains unqualified.
[Activation boundary results](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/batch-budget-activation-results.json)

The activation preflight checks each page's checkpoint, domain,
accepted cursor and admitted tip before replay. The same two-page
fixture still passed with matching anchors. A stale checkpoint on the
second page required a new audit. A separate 65-input case showed
that an over-limit input on the last page prevents tightening until
the active policy consumes it. Native Settlement activation requires
its own qualification.
[Activation reference](https://github.com/edgepillar/zeno-phase2-experiments/blob/dbcc26bb8dfa264a05aec00057e611e9a99221dd/research/proving/validity-batch-planning.mts) ·
[Anchor tests](https://github.com/edgepillar/zeno-phase2-experiments/blob/dbcc26bb8dfa264a05aec00057e611e9a99221dd/research/proving/validity-budget-activation.test.mts)

The activation and bounded audit references also check the witness
byte ceiling for an empty pending range. The activation return value
includes that checked ceiling even when there are no pending witnesses.
Paged audits require one to 64 inputs per page before reading its witness.
The regression covers a current admitted tip that advances after the
first read, even with the same checkpoint identity. That state change
requires a new audit. [Empty-queue activation controls](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/batch-budget-empty-activation-results.json) · [Current activation reference](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/validity-batch-planning.mts) · [Witness limit and page checks](https://github.com/edgepillar/zeno-phase2-experiments/blob/855ebc903c4a5f27171e28d749f5ba499841c3b2/research/proving/validity-budget-activation.test.mts)

The checkpoint-tail runner uses a 64 GiB memory minimum and recommends
96–128 GiB for native PLONK wrapping. [Runner guide](https://github.com/edgepillar/zeno-phase2-experiments/blob/80431143707ddbff20ea1420bd9f5911f194b857/research/proving/sp1-plonk/checkpoint-tail-runner.md),
[handoff manifest](https://github.com/edgepillar/zeno-phase2-experiments/blob/dbcc26bb8dfa264a05aec00057e611e9a99221dd/research/proving/sp1-plonk/checkpoint-tail-handoff.json).

Using the same retained synthetic seeds, the original and public client
and SDK revisions reproduced the 3,144-byte witness and 636-byte public
claim with matching SHA-256 digests. [Seed source audit](https://github.com/edgepillar/zeno-phase2-experiments/blob/b9c289092fed469af637c671e77738be2c168cac/research/proving/sp1-plonk/checkpoint-tail-seed-source-audit.json) [Reconstruction evidence](https://github.com/edgepillar/zeno-phase2-experiments/blob/b9c289092fed469af637c671e77738be2c168cac/research/proving/sp1-plonk/checkpoint-tail-reconstruction.json)

The positive exporter now regenerates all three seeds from the pinned
public executor, node and companion sources. Go 1.25.14 passed one
export test each on Linux amd64 and arm64. Both jobs matched the
11,023-byte main witness and the two 732-byte public values to their
recorded SHA-256 digests. [Source and workflow](https://github.com/edgepillar/zeno-phase2-experiments/blob/17e67b537f45253a931d93eae69231e4f3a9512a/SP1-GUEST.md#regenerate-the-three-synthetic-seeds-from-public-source) · [Per-job results](https://github.com/edgepillar/zeno-phase2-experiments/blob/17e67b537f45253a931d93eae69231e4f3a9512a/research/proving/sp1-plonk/checkpoint-tail-portable-seed-export-results.json)

The pinned TypeScript replay in each job consumed the files produced by
that job's Go export. Both jobs reproduced the 3,144-byte witness and
636-byte public claim and matched the SHA-256 of the combined 3,780-byte
stream. The draft remains unbound. Native SP1 compression and wrapping
require separate runs. [Replay guide](https://github.com/edgepillar/zeno-phase2-experiments/blob/eea844e3520aaeb3253eeb8cee6004995eacb51b/SP1-GUEST.md#reconstruct-the-draft-from-freshly-exported-seeds) · [Per-job results](https://github.com/edgepillar/zeno-phase2-experiments/blob/eea844e3520aaeb3253eeb8cee6004995eacb51b/research/proving/sp1-plonk/checkpoint-tail-fresh-seed-replay-results.json)

Each job then bound its draft to the program key derived from the
released Linux guest. The native producers accepted the freshly bound
inputs in their input check. [R4 binding evidence](R4-onchain-snark-verify.md#fresh-linux-checkpoint-binding)

The Linux jobs subsequently executed the guest with the witness produced
in the same job. Both returned 10,020,683 guest clock units and committed
the expected claim. [R4 execution evidence](R4-onchain-snark-verify.md#fresh-checkpoint-guest-execution)
