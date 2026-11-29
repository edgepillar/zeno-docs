# Phase 2 — Validity Proofs on Mainnet

> **Status** Engineering draft. The validity profile, proof backend, gas cap and upgrade rules
> require qualification and approval. [Phase 1](../phase-1/SPEC.md) defines the current profile.
> **Improvement drafts:** `improvements/` holds one ticket per change (`IMP-NN`). A section that names
> a ticket summarises it; the ticket holds the detailed design.

## 1. Aim

Run Zeno on mainnet with every batch's state transition **proven valid before Settlement accepts it**.

- No executor, committee or watcher is trusted for correctness.
- Settlement never executes a runtime. It verifies one proof per batch, whatever the runtime.
- Adding a runtime (EVM, a bridge verifier) needs no Settlement code change.

Phase 1 is the behavioral baseline. The reviewed go-zenon revision `1111520d228e52037949438e9e11efd99da44530`
and zeno-executor revision `568b9a66cc1c0bdb2ab172889a5556de1c75766d` fix the baseline used here.
Keep the 226 execution conformance cases as the first guest-port gate.

## 2. The roadmap

| Phase | Network | Execution profile | Finality | Correctness rests on |
|---|---|---|---|---|
| 1 | Testnet only | `ATTESTATION` | Withdrawal delay | The registered executor |
| 2 | Mainnet target | `ZK_VALIDITY` | Proof-verified acceptance on canonical L1 | The proof system, the guest program and the L1 anchor |

There is no optimistic phase. No dispute game, replay referee, watcher role, challenger payout or
slashing is built. Phase 1 has no challenge window for the same reason: it would be deleted when
proofs land, so Phase 1 stays on test networks and Phase 2 is the mainnet release.

## 3. Decisions taken

| # | Decision |
|---|---|
| DT-1 | Two phases. Phase 1 stays testnet only; Phase 2 is the mainnet target |
| DT-2 | go-zenon and the executor shell stay in Go. Only the provable state transition is Rust |
| DT-3 | One Rust STF crate runs both natively, behind the executor, and inside the zkVM guest |
| DT-4 | All L1 data reaches a domain only as Settlement inputs. A new node replays any domain from L1 alone |
| DT-5 | Settlement verifies proofs and never executes a runtime: no WASM, EVM or other VM on L1 |
| DT-6 | One active STF program identity per domain. The proposed global wrapping policy is in §4.9 |
| DT-7 | No watcher role and no challenger mechanics |
| DT-8 | The Phase 1 fee baseline burns 30% of settled developer fees and credits 70%. R5 evaluates proving revenue and S3 attribution |

## 4. Design direction

This section is the current best design. Every part of it is open to change by the research in §5.

### 4.1 Components

| Component | Repo | Language | Owns |
|---|---|---|---|
| Settlement | go-zenon | Go | Input acceptance, input hash chain, SNARK verification, outbox and withdrawals, fees |
| `common/trie` | go-zenon | Go | L1's momentum state root |
| Executor shell | zeno-executor | Go | L1 sync, batch cut points, submission, persistence, supervisor, gateway |
| STF crate | `zeno-stf` (new) | Rust | Codec, executor-state SMT, driver, runtimes, commitments, read-API proofs |
| Prover | zkVM SDK | Rust | Runs the STF crate as a guest and wraps the result into a SNARK |

### 4.2 STF crate layout

```
zeno-stf/
  core/           codec, SMT, driver, commitments, Runtime trait
  runtime-wasm/   interpreter, gas table, structural limits, host functions
  runtime-evm/    (later) revm
  runtime-btc/    (later) Bitcoin SPV ChainVerifier, no interpreter
  worker/         native binary behind the supervisor; owns the state database
  guest/          zkVM entry point; witness-backed state
```

- Each domain builds `core` plus its runtime twice: as a native worker and as a zkVM guest.
- The worker owns executor state. The Go shell never reads or writes it. Worker interface:
  `apply_batch(prev_root, inputs)`, `read(root, path)`, `prove(root, paths)`.
- `apply_batch` returns the witness the guest consumes.
- The gateway's state proofs come from the worker, so the executor side has one tree implementation.
- Rules for `core`: no floats, wall-clock time or randomness; no hash-map iteration on the consensus
  path; no I/O except through the state trait.

### 4.3 Transaction flow

1. Settlement validates and admits each input, assigns its domain ordinal and global index, and
   records the new prefix endpoint under the proposal in §4.10.
2. The executor shell reads accepted inputs from L1 and passes them, in index order, to the worker.
3. The worker applies the batch and returns roots, receipts, the outbox and the witness.
4. The prover runs the guest over the witness and inputs, and produces a SNARK over the public outputs.
5. The shell submits the batch with the proof. Settlement checks its cursor, preceding root, retained
   endpoint, data and resource limits, and the domain and wrap keys. Verification and acceptance
   advance the cursor and apply fee and custody accounting together. Withdrawals use the verified
   outbox root of an accepted batch on canonical L1.

### 4.4 Cross-language boundaries

The input, claim and SMT formats require byte-for-byte conformance across implementations.

1. **Input record.** Settlement and the guest encode the admitted record with the versioned context
   in R9. For the proposed validity profile that context is anchored to an already committed momentum.
2. **Public claim.** Bind the L1 chain, domain, batch, program and verifier profile, submitter,
   exclusive ordinal range and both input-chain endpoints. Bind the proved global indices,
   `preStateRoot`, `postStateRoot`, the relevant input, receipt, event and outbox commitments,
   the approved DA fields, canonical asset flows, `totalBatchFees` and `totalBatchGas`.
   Settlement reconstructs the bytes and chooses the wrapping authority from L1 state. Final
   field order and widths depend on the qualified codec.
3. **SMT format.** The Go, Rust and TypeScript implementations use independent profile-specific
   vectors. Phase 1 uses full-depth SHA3-256. Evaluate singleton compression as in §4.8.

Withdrawals prove messages against `outboxRoot`, a binary Merkle root, so Settlement needs no SMT
verifier for executor state.

### 4.5 Simplifications adopted

| # | Simplification | Removes |
|---|---|---|
| S1 | Canonical L1 acceptance of a verified batch permits release under the validity profile | The Phase 1 submitted/finalized split and its extra withdrawal and fee delay |
| S2 | Round-robin primary per epoch and domain, plus an open fallback: once the oldest unbatched input has waited `T` momentums, any ACTIVE member may submit. Timed-out primaries leave the rotation until they submit again. Proofs bind to the submitter. Design: `improvements/IMP-03-round-robin-proposer.md` | Random proposer schedule, missed-turn records, lapse, activation grace |
| S3 | Permissionless fallback after `T₂ > T`: anyone with a valid proof may submit | The escape hatch and forced-withdrawal mechanics |
| S4 | *Under review.* No on-chain DA commitment and no `inputSource`: every input is an L1 account-block, so L1 already gives order and availability. Current leaning: keep both, since the machinery is built and is reserved for future domains and inputs that do not originate on L1. Design: `improvements/IMP-02-drop-da-commitment-and-input-source.md` | `DAHash`, `DAMode`, `damode_version`, the approved-`DAMode` set, `SetApprovedDAModes`, `MaxDAChunkSize`, `inputSource` |

S3 needs available proof production and affordable L1 inclusion for an eligible fallback sender.
The R1 2,948-byte example needs 221,464 plasma before verification costs. On legacy pricing this
exceeds the 94,500 PoW-only cap and needs 106 QSR at nominal full fusion. Dynamic Plasma deployments
need their own admission and availability checks. Qualify the reward destination for a valid non-pillar
submission. [R1 sizing](../research/proving/R1-zkvm-selection.md#submission-sizing), [R5](../research/proving/R5-proving-economics.md)

### 4.6 Kept as bug containment

A validity proof cannot catch a bug in the guest program or the zkVM. These stay:

- the conservation guard and the fee conservation guard;
- `PAUSE_RELAY` and the emergency pause;
- the per-asset conservation and withdrawal caps. IMP-01 proposes a separate decision on user-issued
  assets. [IMP-01](improvements/IMP-01-uncapped-user-tokens.md)
- the runtime-upgrade delay, as the users' exit window before a runtime or key change;
- verifying-key rotation under the administrator delay.

### 4.7 Proving budget

The verified Phase 1 bounds are 64 inputs and `MaxInputGas = 100_000_000`. A validity batch also needs
an independent `MaxBatchGas` and limits on structural work and witness bytes. R2 proposes measuring
50–200 million gas per batch. The guest checks the sum of authorized budgets and structural allowances
over the authenticated prefix and exposes `totalBatchGas`. Settlement enforces the active cap.
Admission and parameter migration must keep every accepted input batchable by itself.

Metering version 2 uses deterministic static prices calibrated with the qualified guest. Keep the
existing Phase 1 metering and receipts for their profile. Ratios of host SMT timings are insufficient
to set a guest price or proving deadline. [R2 budget](../research/proving/R2-wasm-proving-cost.md)

### 4.8 State commitment

The Phase 3 Go and TypeScript runs agreed on roots and work counts. In their 4,096-leaf fixture,
replaying 930 member paths reduced counted permutations from 239,010 to 13,317 with the tagged
singleton-compressed SHA3-256 profile. The million-leaf depth model independently estimates an
11.51× reduction for that witness count. Guest, persistent-state and wire-format qualification
remain open.

R3 proposes selecting the L1 commitment before StateRootSpork enforcement, giving it a distinct
header and proof version, and rebuilding a versioned derived store from the two committed keyspaces.
Legacy roots and L2 domain profiles remain interpretable under their recorded version. Any L2
transition requires its own root boundary and program-key decision. [R3](../research/proving/R3-smt-hash.md)

### 4.9 Proof policy and key registry

Keep `DomainRecord.StfSpecHash` as the STF identity used by snapshots and gateway clients. Under
`ZK_VALIDITY` it carries the canonical `stfProgramVKey`. Registry entries at `0x11 || registryId`
hold the wrap key, `vk_root` or the backend's equivalent, and the proof and public-input profile.
An activation schedule selects the authorized wrapper. Rotate a compatible wrapper independently of
the domain program key. Select the authority from consensus state and bind the complete claim to it.

For the new commitment profile, independently check `protocol_version`, `outbox_version` and
`damode_version` on L1. The six guest-internal version fields are bound by the authenticated program
or manifest. Clients still check the formats they use. Preserve the nine Phase 1 checks for that
profile. SP1's forked and upstream gnark paths require proof parity and Go toolchain qualification.
[R4](../research/proving/R4-onchain-snark-verify.md), [R8](../research/proving/R8-verifying-key-versioning.md)

### 4.10 Input prefix and fees

On admission, advance the tip hash and persist `inputChainHash[domainId][i+1]` for input ordinal `i`.
For `[s,e)` the guest starts from the consumed cursor's hash `C_s` and proves the corresponding prefix
hash `C_e`. Settlement compares it to the retained endpoint for `e`. Appended inputs change the tip
without invalidating a proof for the same unconsumed prefix. Advance the cursor and store the
verified endpoint before any bounded sweep. Qualify canonical receive discovery and replay before
retiring legacy metadata.

The guest sums the authenticated input fees into `totalBatchFees: u256` and derives the per-asset
deposit and withdrawal flow. Settlement applies that verified aggregate and the independent
conservation guards. R9 models one endpoint lookup in place of up to 128 input-record lookups,
and 45 bytes in place of 186 per pending input when the legacy records can be retired.
[R9](../research/proving/R9-input-chain-records.md)

## 5. Research items

Each item ends in measured data or a decision record in its file under `../research/proving/`.

| Item | Evidence available | Qualification pending |
| --- | --- | --- |
| [R1](../research/proving/R1-zkvm-selection.md) | Backend survey and exact L1 byte pricing model | Select a guest and wrap profile with a qualified fallback lane |
| [R2](../research/proving/R2-wasm-proving-cost.md) | E2-29 input limit and independent batch cap proposal | Measure cycles, resource ceilings and deadlines for metering V2 |
| [R3](../research/proving/R3-smt-hash.md) | Matched host measurements and the pre-activation migration | Qualify guest hashing, proof format and persistent rebuild |
| [R4](../research/proving/R4-onchain-snark-verify.md) | Pinned upstream and fork comparison | Run proof parity and price the bounded Go verifier |
| [R5](../research/proving/R5-proving-economics.md) | Batch economics and S3 admission model | Measure costs and decide funding and reward attribution |
| [R6](../research/proving/R6-zenon-finality-on-ethereum.md) | Pinned election rules and conditional finality model | Authenticate election transitions and qualify bridge security assumptions |
| [R7](../research/proving/R7-guest-verifies-ethereum.md) | Ethereum finality and foreign fact statement | Qualify checkpoint, forks, receipts and recursion for the bridge |
| [R8](../research/proving/R8-verifying-key-versioning.md) | Two-layer key policy and format checks | Qualify activation, rotation, legacy replay and client behavior |
| [R9](../research/proving/R9-input-chain-records.md) | Stable prefix and aggregate fee design | Qualify admission context, discovery, reorg and sweep behavior |

### 5.1 Leads

- Succinct reports real-time Ethereum block proving with SP1 Hypercube (R1, R2 baseline).
- SP1 Helios and RISC Zero receipts are implementation leads for the Ethereum light client.
  Review any audit against the selected source revision (R7).
- zkWasm (Delphinus Lab) is a dedicated WASM prover, an alternative to an interpreter in a RISC-V
  zkVM (R2).

## 6. Open design questions

### 6.1 Must answer before the build starts

| # | Question | Current leaning |
|---|---|---|
| Q-1 | How does a proof bind to L1 inputs? | Use the consumed cursor hash and a retained terminal prefix digest with a versioned, previously committed admission context (§4.10) |
| Q-2 | What revenue pays for proving? | Open until R5. Candidates: a ZNN gas price on calls; a proving surcharge on deploy and storage fees |
| Q-3 | Which SMT profile? | Qualify the tagged singleton-compressed SHA3-256 proposal before StateRootSpork enforcement (R3) |
| Q-4 | Prove every batch, or prove on challenge? | Prove every batch on the validity path. Revisit the roadmap under §7 if R2 and R5 cannot qualify it. |
| Q-5 | Who runs provers? | Compare local and marketplace proof production and qualify L1 inclusion for S3 (R1, R5) |

### 6.2 Can wait for the build

| # | Question | Current leaning |
|---|---|---|
| Q-9 | Batch size and proof aggregation: one proof per batch, or aggregate several batches or domains? | Measure first (R2, R4) |
| Q-10 | Values for `T` and `T₂` in S2 and S3 | Set from measured proving latency |
| Q-11 | How is proving work bounded? | Static metering V2 prices plus independent batch and structural bounds, calibrated in R2 |
| Q-12 | Testnet-to-mainnet transition | Mainnet starts from a fresh genesis; no Phase 1 state carries over |

## 7. Fallback: prove on challenge

If R2 and R5 cannot qualify proving every batch, reconsider the release decision. A separate
prove-on-challenge design could accept a batch provisionally and require a validity proof on challenge.
Such a change needs its own finality policy and review.

- The executor must answer a challenge with a proof within a window; failing that, the batch is rejected.
- It needs no bisection game and no per-runtime referee.
- It reuses the STF crate, the zkVM and Settlement's verifier unchanged. Only finality and a
  lightweight challenge path change.
- Cost: finality waits for a challenge window, and a simple watcher role returns.

The Phase 2 investment carries over to either mode, so the choice can follow the measurements.

## 8. Risks and unknowns

| Risk | Effect | Mitigation |
|---|---|---|
| WASM proving cost (R2) | Proving too slow or expensive for real use | Qualify bounded batch and structural work before release. Revisit the roadmap if necessary (§7). |
| Prover economics (R5) | Operators are not paid for the cost that grows with use | Settle Q-2 before mainnet |
| Guest or zkVM bug | An invalid state is accepted | §4.6 containment; audits; key rotation |
| Two STF implementations during the port | Go executor and Rust crate disagree | Conformance vectors as the byte-equality gate; the Rust crate replaces the Go STF, it does not run beside it long term |
| External zkVM dependency | Licence, maintenance or soundness issues upstream | Choose with R1's maintenance and licence criteria; keep the guest portable across zkVMs |
| Capacity | Rust port, prover integration and bridge work compete for one developer | Keep R6 off the Zeno mainnet path |

## 9. Sequencing

Current thinking, not a plan of record. The improvement drafts come first and are general Phase 1 improvements from feedback and from the second-domain work; the Phase 2 tickets cover the validity-proof work itself.

1. **Runtime-neutral groundwork first.** Freeze input and claim encodings, STF identity and wrapping policy. Preserve the Phase 1 contracts and conformance evidence. Bind proof placement, admission and replay to the authenticated prefix.
2. **The STF crate.** Port the WASM state transition to `zeno-stf` and gate it on the Phase 1 conformance vectors.
3. **The guest and prover.** Run the crate in the zkVM R1 selects; measure R2 and R3.
4. **Settlement verification.** Qualify native proof parity and pricing (R4), then integrate the versioned registry, cursor, fees and cap checks. Rehearse upgrade and fallback behavior before enabling S1–S3. S4 requires its own decision.

ZVM, an EVM rollup on NoM, is the candidate second domain. The aim is for Phase 2 to ship with ZVM support, with its runtime wrapped as a Zeno domain and its applications unchanged. Its integration tests the multi-domain changes and the shared settlement before the prover lands.

## 10. Out of scope

- The ETH bridge and its `ReleaseAdapter` (R6 and R7 are tracked here because they share the zkVM).
- The EVM runtime build.
- Any optimistic or fraud-proof mechanism beyond the §7 fallback.

## 11. Carried over from Phase 1

Items left open at the close of Phase 1. This section owns their resolution; `../phase-1/SPEC.md` §30 and §32 point here.

| Item | What is open | Resolution |
|---|---|---|
| Pre-mainnet parameters | Fee prices and their Core bounds, `MaxBatchWithdrawal` and its ceiling, the network administrator address, the runtime-upgrade delay length. The withdrawal delay leaves with S1 | Set before mainnet, inside the Core hard bounds |
| Deploy-time pricing | `DeployContractFinalize` and `UpgradeContract` run assembly, validation, instrumentation and two engine compiles with no `plasma_limit`; the bytecode fee is the only price | Set `znnPerByteOfBytecode` and its bounds from the pipeline's measured per-byte cost before mainnet |
| OD-4 — returned-blob decode | The pinned executor checks the 64 KiB cap before copying and E2-29 charges 370 gas per started 32 bytes before decode | Calibrate the guest's charged blob and effect work at the cap (R2) |
| OD-5 — per-call work | E2-29 charges for load shape, code bytes and distinct witness keys. Cold preparation, DA bytes and guest witness work still need measurements | Measure cached and uncached paths. Bound witness and DA sizes independently and reprice measured work in V2 (R2) |
| Landing-zone balance | An optional alternative to the automatic refund of an unclaimed deposit: a per-(account, asset) balance the depositor reclaims at will, at the cost of a protocol sub-ledger and a `WithdrawDeposit` method | Recorded so the choice is explicit; not needed for safety |
| `MaxBatchMint` bounds and the `AssetRegistry` schema | A bounds predicate symmetric to `MaxBatchWithdrawal`'s, and the full reserved per-(domain, asset) registry entry (custody mode, foreign binding, four counters) | Needed only before a `MINTED` asset is registered; bridges are out of scope (§10) |
| Administrator migration | The administrator gate compares the sender address only, so a governance-contract administrator sends contract-sends, and a rotation must select the authority by the height it takes effect or pre-rotation calls re-execute to a failure | Settle both when the network administrator address moves to a contract or multisig |
| Escape hatch | Phase 1 records intent. Forced withdrawals remain deferred. | Confirm proving, inclusion and rewards for S3 before relying on it for recovery. |

**Resolution rule for OD-4 and OD-5.** Measure each operation at its consensus bound, including cold-path work
and guest witness handling. Retain the E2-29 baseline results. R2 determines the conservative static prices and
structural caps for `metering_version = 2`.
