# R9 — Can the input hash chain replace per-input assignment records?

**Status** Draft input-prefix commitment, fee aggregation and storage accounting.

**Spec** [Phase 2 §4.10 and §5](../../phase-2/SPEC.md#410-input-prefix-and-fees)

## Findings

Phase 1 `admitInput` saves a `DomainInputOrdinal` record and an `AssignedIndexRecord` per input. `collectBatchInputs` loads both records per ordinal. A full batch therefore performs up to 128 lookups of those record types. It then checks deposits and passes the already loaded records to `accrueBatchFees` to sum fees. The fee function updates the epoch and pillar records. Its current loop adds CPU work and performs no additional per-input reads.

## Commit and prove a stable prefix

Use zero-based input ordinals per domain and exclusive prefix endpoints. Keep the admitted count and tip hash together, and the consumed count and prefix hash in the batch cursor. Let `C₀` be a domain-separated hash of the chain identity, domain identity and input-chain version. For the admitted input at ordinal `i`, compute:

```text
C[i + 1] = SHA3-256(chain_link_tag || C[i] || canonicalInputRecord[i])
inputChainHash[domainId][i + 1] = C[i + 1]
```

The commitment uses a fixed tag, big-endian integers and length-prefixed variable fields under its versioned codec. The record binds the domain, ordinal, assigned global index, accepted send hash, sender, input kind, canonical payload, authenticated deposit asset and amount, developer fee and applicable L2 gas budget. Consensus constructs the record only on successful admission from the same values used for custody and fee collection.

Use a versioned admission context in the new STF. Bind the height, time and hash of the already committed momentum acknowledged by the embedded receive. `vm/supervisor.go` supplies that store to the VM. Carry its StateRoot or authenticate it from that header when consensus parameters such as withdrawal caps need a proof. The guest must check those values against the selected context. The hash of the momentum whose changes include the append would make the chain commitment circular. Preserve the actual confirmation height for backlog age through authenticated receive discovery. The two heights serve different purposes.

For a claimed range `[s, e)`, Settlement checks `s == consumedCount`, `s < e <= admittedCount` and the maximum input count. It obtains `C_s` from the cursor and reads `inputChainHash[domainId][e]`. The guest recomputes `C_e` from exactly those canonical inputs, derives their first and last global indices and binds the indices and endpoints to the claim. New admissions only extend the tip. A proof for the same unconsumed prefix can still be used after a suffix arrives. A different accepted prefix invalidates the old start, and a reorg can change the authenticated endpoint.

## Fees and conservation

The guest sums the authenticated fee amounts into checked `totalBatchFees: u256` and computes the receipt, outbox and flow commitments. For each asset, deposit credit is the sum of the authenticated input deposits. Withdrawal debit includes the committed contract withdrawals and runtime refunds under the Phase 1 accounting rules. Bind `totalBatchFees`, `totalBatchGas`, the exact sorted asset flow and both endpoints to the proof. Settlement validates the known domain, current program and wrap profile, sender, batch number, preceding root and terminal hash. Keep custody and outbox bounds and ensure independent fee accounting can never allocate more than the available collected amount. Fee accrual by batch cursor is atomic with acceptance. Retrying an accepted cursor cannot credit the batch again. [Asset flow](../../phase-1/SPEC.md#184-assetflowsummary)

Pass the verified aggregate to `accrueBatchFees` without reading or iterating input records. Keep the cumulative fee guards, correct epoch bookkeeping and S3 reward policy. The guest must account for every deposit and its refund under the agreed asset conservation rules. A compact input chain does not transfer the L1 authorization and withdrawal checks to an RPC or prover.

## Reads, storage and record retirement

An accepted range replaces up to 128 input-record lookups with one terminal-prefix lookup. This compares only the interval check. Cursor, domain, verifier policy, per-asset and fee records still have their own reads. The sweeper performs bounded deletion work.

| Per admitted input | Raw key bytes | ABI value bytes | Total |
| --- | ---: | ---: | ---: |
| Phase 1 ordinal map plus assigned-index record | 26 | 160 | 186 |
| One prefix digest, with no consensus ordinal record | 13 | 32 | 45 |

The modeled saving is 75.8% of raw key/value payload. It requires reconstructable input discovery from canonical L1 history. It excludes LevelDB overhead, cursor and batch metadata, historical retention, and the cost of any node-local index. If both the legacy ordinal record and the prefix digest remain, the proposed total is 122 bytes and the saving is 34.4%. Measure both paths before removing the ordinal record.

Advance the cursor and store the terminal hash and accepted range in batch history before retiring input-chain entries. Sweep only consumed entries below or at the accepted endpoint, under the selected rollback and archive retention rule. Keep the live start hash in the cursor and all possible endpoints above the cursor. A reorg must restore the cursor, tip, pending prefixes and fee state together.

Index successful canonical Settlement receives and their sends, with global and domain order, confirmation height and context. A node-local index can accelerate this replay. Check the reconstructed sequence against authenticated endpoint hashes and the admitted counter, including when serving pruned nodes. Freeze and qualify the discovery path before removing `DomainInputOrdinal`.

## Qualification

Exercise a prefix proof across concurrent admissions, gaps in global indices between domains, two candidate batches for one cursor, reorgs around the end ordinal, retirement and restart. Check fee and deposit totals against Phase 1 accounting over a common synthetic ledger. Measure actual DB operations and disk bytes, including sweeps and rebuilds. Show that recovery and DA reconstruction work from L1 history after old entries retire and that the context and serialized claim match Go and the guest byte for byte.
