# RFC — Compress singleton leaves in the SHA3-256 state tree

**Status** Draft for review

**Author** edgepillar

Propose a tagged, singleton-compressed SHA3-256 commitment for the first authenticated L1 StateRoot. The decision depends on the activation and release checks below. Existing L2 domains and historical proof readers retain the commitment selected for their own execution profile.

## Commitment

The current implementation stores leaves and divergence nodes compactly. Its logical commitment still places every present leaf at depth 256. It hashes a singleton's zero-sibling tail on the way to the root. V1 proofs already omit zero siblings from the wire payload. The proposal shortens the hash computation itself. [Current tree builder](https://github.com/digitalSloth/go-zenon/blob/2835c436b197fece5c76adf4ba8dc1decca2e3ea/common/trie/compute.go), [incremental tree](https://github.com/digitalSloth/go-zenon/blob/2835c436b197fece5c76adf4ba8dc1decca2e3ea/common/trie/compact.go)

Let `H` be FIPS 202 SHA3-256 and `Z` be the 32-byte zero digest. Paths are exactly 32 bytes and are traversed most significant bit first. Apply the following rule to the entries sharing a prefix.

| Entries at a prefix | Digest |
| --- | --- |
| Zero | `Z` |
| One | `H(0x00 ∥ full_path ∥ value)` |
| Two or more | `H(0x01 ∥ left_digest ∥ right_digest)`, splitting at the next path bit |

Keep each multi-leaf prefix on the path, even when all its entries fall on one side. Duplicate full paths are invalid input to a bulk build. An incremental write replaces an existing key's value, and a deletion lifts any remaining singleton. Reserve `Z` for empty subtrees and specify deterministic failure for a nonempty node whose digest equals `Z`. Rebuild and incremental maintenance must agree on the root for the same projected map.

The proposal preserves the [L1 projection](../state-root.md#3-how-it-is-built-and-wired-into-consensus) and its empty-value deletion rule. L2 selects its path and presence conventions through the authenticated execution profile, including support for a present zero-length value.

## Proofs

Assign the encoding a separate proof identifier. The authenticated momentum version selects the L1 commitment profile. The execution profile selects it for L2. A response's proof identifier serves as a consistency check against that selection.

A proof contains the terminal depth `d` in 0–256, the terminal and a root-to-terminal sibling bitmap with one nonzero digest for each set bit. The bitmap has `ceil(d / 8)` bytes with bits ordered most significant first. Bound the depth and value lengths before allocation. Require zero unused bits and exact payload consumption.

| Terminal | Verification |
| --- | --- |
| Member | Hash the queried path and value as a tagged leaf. |
| Empty subtree | Start at `Z` and report absence. |
| Neighbor leaf | Check that its complete path differs from the queried path and shares the first `d` bits. Hash the neighbor opening as a tagged leaf and report absence. |

Fold the terminal and siblings toward the root using the queried path. The immediate sibling of a non-root terminal is nonempty in a canonical tree. Otherwise the singleton would lift or the empty pair would collapse.

An absence proof that opens a neighbor leaf reveals its value under this proposal. If RPC or DA readers should receive a value digest, evaluate a separate leaf commitment such as `H(0x03 ∥ path ∥ H(0x02 ∥ value))` with its own version, conformance vectors and measurements. Resolve the disclosure policy and maximum opening sizes before freezing the format.

## Cost

Go and TypeScript processed the same synthetic paths and 32-byte values. The 4,096-leaf fixture replayed 930 membership paths. Go's median fold time was 66.499 ms for V1 and 3.695 ms with compression. TypeScript's was 779.481 ms and 45.740 ms respectively. Both implementations counted 239,010 and 13,317 permutations. The timings cover the hash fold over materialized siblings. [Benchmark method, samples and sources](r3-smt-bench/README.md)

The SHA3-256 rate is 136 bytes. A byte-aligned preimage of length `m` takes `1 + floor(m / 136)` permutations. Both branch formats fit in one rate block. For a short present value a V1 replay costs 257 permutations and the compressed replay costs `1 + d`, saving `256 - d` padding hashes. For a bulk build, shared branch hashes are counted once. [FIPS 202](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.202.pdf)

For `n` independently uniform paths, the chance a member needs more than `d` bits is approximately `1 - (1 - 2^(-d))^(n - 1)`. Summing over depths 0–255 gives the expected terminal depth for the model.

| Modeled 64-input workload | Replays | Leaves | Mean depth | V1 permutations | Compressed permutations | Ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Illustrative mixed reads | 930 | 1,048,576 | 21.33 | 239,010 | 20,769 | 11.51× |
| High-volume sensitivity point | 369,024 | 2,097,152 | 22.33 | 94,839,168 | 8,610,344 | 11.01× |

The first estimate removes about 235 padding hashes per replay. The second uses 5,766 reads per input as a sensitivity assumption. At depth 256 the branch count can equal V1's. For a 16 KiB opening, either raw-value leaf format can take 121 permutations, for a per-member replay ceiling of 377. At 64 inputs, a 100 million gas ceiling per input and 16,000 gas per charged witness key yield an upper bound of 400,000 such charges before other gas costs. A one-member-replay-per-charge model gives a ceiling of 150.8 million permutations for those replays. Absence, root updates, decoding and unmetered input types need their own resource accounting. [E2-29 gas table](https://github.com/Zeno-L2/zeno-executor/blob/a14bf0e08dad8eabeb1a0e0add9bbaf1e2adac9f/plugins/wasm/internal/module/wasm-gas-table-v1.json)

Persistent L1 storage can share work and reuse cached nodes. The benchmark excludes those costs. For the zkVM, the estimates describe the hash workload. Instrument guest cycles, hash operations and input handling on the same accepted batches before using the ratios to size a proving budget.

## Migration before activation

On December 1, 2026 at 02:30 UTC, two registered mainnet RPCs returned the same version-1 momentum at height 14,758,756 before and after querying the seven reported spork entries. Each header's recomputed digest, Ed25519 signature and producer address matched. The sampled header had no StateRoot. The activation decision requires the governance creation ID, an authenticated enforcement record, checkpoint ancestry and producer eligibility. [Pinned endpoint registry](https://github.com/zenon-network/zenon-node-database/blob/a4a368c6320047c4cf1ac751b6b0fa8cb2471b48/rpc-nodes-mainnet.json)

1. Confirm the actual chain state and activation identifier before assigning a new commitment version. Keep the signed rules for each existing momentum version. The reviewed implementation consults the parent momentum store, so a first eligible parent at height `E` permits the first root-bearing child at `E + 1`. Test this boundary and its interaction with the version-2 price fields. If old roots are already authenticated, use a later, separately versioned transition. [Parent activation rule](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/chain/cache/spork.go#L17-L37), [momentum hash](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/chain/nom/momentum.go#L118-L131)
2. Derive the new tree from the projected entries in a canonical snapshot anchored by height and momentum hash, or recover those entries through canonical replay. Build into a separate store format and retain the old derived store.
3. Compare independently produced projections and roots at the same anchor. Catch up to the canonical frontier. Commit its identity and root together. Exercise interrupted rebuild, live insert, restart, reorg, historical proofs and pruning against both formats.
4. Upgrade the producer, verifier, proof RPC, Go and TypeScript readers together. Bind cached roots and proofs to chain, momentum identity and profile. Keep prior proof codecs for their own root versions.
5. Schedule Settlement only after its state-proof dependency is available. Treat any L2 change as a separate execution-profile decision covering the STF identity, boundary root, witness formats, history and verifying key.

Before enforcement, the rollout can stop with the original history and stores available. After enforcement, software must continue to verify the compressed headers already committed by the chain.

## Release checks

- Independent Go and TypeScript implementations agree on empty, present-empty, singleton, shared-prefix, delete, overwrite, membership and absence cases. Check the maximum depth, leaf padding boundaries and exact encoding.
- Rebuild and incremental roots agree on a pinned representative L1 snapshot and an activation rehearsal. Record resource use and verify rollback across the boundary.
- Producers and clients select each commitment from authenticated version information and verify proofs before and after the transition. Governance confirms the activation evidence and enforcement height.
- Measure guest costs separately before adopting the profile for Phase 2 L2 validity proofs.
