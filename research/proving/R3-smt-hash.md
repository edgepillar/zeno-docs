# R3 — Keep SHA3-256 for the SMT?

**Status** Host benchmark complete. Commitment and activation decision open.

**Spec** [Phase 2 §4.8 and §5](../../phase-2/SPEC.md#48-state-commitment)

## Findings

Keep FIPS 202 SHA3-256 in the comparison. The current Go tree compacts singleton storage but hashes a leaf at depth 256. `padLeaf`, `padSubtree` and `padDiskLeaf` fold its zero-sibling tail into the root. V1 proofs already compress zero siblings on the wire. The candidate compresses the commitment as well. At a prefix with one leaf, use `H(0x00 || path || value)` with the full 32-byte path. At a prefix with multiple leaves, use `H(0x01 || left || right)`. The empty subtree is zero32. Shared multi-leaf prefixes still hash one node per branch level. [FIPS 202](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.202.pdf)

## Phase 3 host results

Matched Go 1.25.14 and TypeScript on Node 26.5.0 agreed on four fixture roots and all counted work. The Go full-depth model reproduced the pinned Go reference and incremental roots. The pinned TypeScript verifier accepted 17 valid V1 proofs. Both runs used the same synthetic paths and 32-byte leaf values. Timing used five samples on macOS arm64.

| Operation | Full-depth permutations | Compressed permutations | Go median | TypeScript median |
| --- | ---: | ---: | --- | --- |
| Build 1,024 leaves | 253,043 | 2,522 | 70.770 → 0.781 ms | 823.530 → 8.689 ms |
| Build 4,096 leaves | 1,003,822 | 10,106 | 276.419 → 3.180 ms | 3,266.804 → 34.933 ms |
| Replay 930 member paths in 4,096 leaves | 239,010 | 13,317 | 66.499 → 3.695 ms | 779.481 → 45.740 ms |

Source pins are go-zenon `1111520d228e52037949438e9e11efd99da44530` and znn-typescript-sdk `8b5a8d1da1a4db90c5516f6ae23384037afa9f05`. Workloads are in-memory builds and folds over known siblings. Persistent-store I/O, full proof parsing and guest execution require separate measurements.

A present short value costs `257` permutations per V1 replay and `1 + d` in the compressed tree, where `d` is its first unique prefix depth. The uniform-path model at 1,048,576 leaves gives mean depth 21.33 and about 235 fewer padding hashes per replay. That projects 239,010 → 20,769 permutations for 930 paths, or 11.51×. For 369,024 modeled replays at 2,097,152 leaves it gives 94,839,168 → 8,610,344. Depth 256 remains possible, so the modeled ratios give workload estimates. Large values can span multiple SHA3 blocks.

## Activation and proof compatibility

- Qualify the compressed profile before the first authenticated StateRoot. On November 29, 2026, two public mainnet endpoints reported the same height 14,751,413 and version 1 with no StateRoot value. Obtain a fresh authenticated checkpoint and verify the actual spork identity and enforcement status before an activation decision. [Mainnet endpoint registry](https://github.com/zenon-network/zenon-node-database/blob/master/rpc-nodes-mainnet.json)
- Assign a distinct consensus root version and proof profile. Rebuild the two whitelisted L1 keyspaces from a canonical snapshot or replay into a new store format. Compare independent builds at the same height and hash. Keep historical roots, proof codecs and snapshots usable under their original profiles. [L1 StateRoot coverage](../state-root.md)
- Verify a bounded terminal depth and sibling bitmap against the authenticated root. Absence may end at an empty subtree or a different leaf under the same prefix. The latter exposes the raw neighbor value under this candidate. Resolve disclosure for RPC and DA before freezing the wire profile. A value-hashed leaf alternative needs its own measurements and fixtures.
- Keep a separate deployment decision for L2. Bind the chosen SMT and proof formats to the STF identity, migrate any live domain explicitly and test reorgs, cold rebuilds, pruning and cross-language absence. Phase 1 retains its recorded root profile.

R2 should measure guest permutations, cycles and the SMT share of complete proving time before setting a proving limit. The hash choice does not by itself set a guest speedup or choose the zkVM.
