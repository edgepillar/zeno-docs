# R2 — What does proving WASM cost?

**Status** Draft cost model and limits. Guest measurements pending.

**Spec** [Phase 2 §4.7 and §5](../../phase-2/SPEC.md#47-proving-budget)

## Findings

The calibrated Phase 1 budget is `MaxInputGas = 100_000_000` over at most `MaxBatchInputs = 64`. The maximum sum of authorized input budgets is 6.4 billion gas. These prices protect the native Go executor. They include the E2-29 load, returned-blob and witness charges and the 64 KiB pre-copy blob cap. Preserve the 226-case behavior defined by the pinned suite as the Rust baseline. [Phase 1 gas and receipts](../../phase-1/SPEC.md#10-plasma-and-gas)

There is no measured gas-to-cycle conversion for Zeno's wasmi guest. At a planning range of 20–40 RV64IM guest cycles per gas, exhausting 6.4 billion gas gives 128–256 billion cycles before additional batch and wrapping work. Use this only for sizing experiments. The ratio varies across instruction mixes, witness values and guest backends.

| Candidate `MaxBatchGas` | Illustrative guest cycles at 20–40 cycles/gas |
| ---: | ---: |
| 50 million | 1–2 billion |
| 100 million | 2–4 billion |
| 200 million | 4–8 billion |

## Proposed budget

Give the validity profile an independent, network-enforced `MaxBatchGas`. Build a contiguous prefix whose sum of authorized execution budgets and deterministic structural allowances fits the cap. Commit the checked total as `totalBatchGas`. The guest recomputes it from the inputs authenticated by R9. Settlement checks the public total against the active policy before accepting the proof. The counter uses checked arithmetic across all input kinds.

Keep `MaxInputGasV2` at or below `MaxBatchGas`, and ensure each supported input kind fits by itself including any batch overhead charged to that input. Reject newly admitted inputs outside that envelope before they enter the stream. When lowering a limit, drain the pending range under the previous rules or activate a fresh domain with a migration plan. A valid input at the cursor must remain batchable. The Phase 1 receipt rules for zero-gas deploy and storage operations are preserved in their profile.

Bound non-gas work separately. Include deployment validation and host call counts, canonical input bytes, decoded result sizes, witness bytes and entries, and per-batch receipt and outbox sizes. Charge repeated accesses according to their actual guest cost, while retaining an independent bound on distinct witness keys. A cap on the sum of budgets also bounds batches of high-cap inputs whose actual receipts consume little gas.

## Metering version 2

Keep deterministic static prices in `metering_version = 2`. Derive them for the pinned guest and wasmi configuration from a conservative envelope across opcodes, host operations, memory, module preparation, effects and witness verification. Measure hot and cold paths. Include the cost of code and value lengths, root updates, and proof verification. Requalify when toolchain, interpreter or circuit changes. Bind the metering profile to the domain program key and the policy checked at batch acceptance.

Run the existing execution vectors first under the Phase 1 profile to establish semantic parity. A separate V2 fixture set fixes the new budget and gas outcomes while preserving application semantics where the new limits allow the input. Benchmark the guest on accepted, failed and bounded heavy inputs, and record instruction cycles, hash permutations, memory, witness bytes, shard counts, native execution, proof and wrap latency, and peak RAM. Measure aggregate work and latency at the candidate caps. Track median and tail results with enough repetitions for `T` and `T₂` decisions. [R1](R1-zkvm-selection.md), [R3](R3-smt-hash.md), [R5](R5-proving-economics.md)

## Decision needed

Choose a cap and proof latency target after the selected guest completes the matrix on the agreed local configuration and on the fallback prover lane. Verify that the next admitted input fits on its own during the version transition. The Phase 3 SMT host timings provide work estimates and test cases for this matrix.
