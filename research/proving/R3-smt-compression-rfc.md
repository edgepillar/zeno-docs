# RFC — Compress singleton leaves in the SHA3-256 state tree

**Status** Draft for review

**Author** edgepillar

Propose a tagged, singleton-compressed SHA3-256 commitment with pre-hashed values for the first authenticated L1 StateRoot. The decision depends on the activation and release checks below. Existing L2 domains and historical proof readers retain the commitment selected for their own execution profile.

## Commitment

The current implementation stores leaves and divergence nodes compactly. Its logical commitment still places every present leaf at depth 256. It hashes a singleton's zero-sibling tail on the way to the root. V1 proofs already omit zero siblings from the wire payload. The proposal shortens the hash computation itself. [Current tree builder](https://github.com/digitalSloth/go-zenon/blob/2835c436b197fece5c76adf4ba8dc1decca2e3ea/common/trie/compute.go), [incremental tree](https://github.com/digitalSloth/go-zenon/blob/2835c436b197fece5c76adf4ba8dc1decca2e3ea/common/trie/compact.go)

Let `H` be FIPS 202 SHA3-256 and `Z` be the 32-byte zero digest. Paths are exactly 32 bytes and are traversed most significant bit first. Apply the following rule to the entries sharing a prefix.

| Entries at a prefix | Digest |
| --- | --- |
| Zero | `Z` |
| One | `H(0x00 ∥ full_path ∥ H(0x02 ∥ value))` |
| Two or more | `H(0x01 ∥ left_digest ∥ right_digest)`, splitting at the next path bit |

Keep each multi-leaf prefix on the path, even when all its entries fall on one side. Duplicate full paths are invalid input to a bulk build. An incremental write replaces an existing key's value, and a deletion lifts any remaining singleton. Reserve `Z` for empty subtrees and specify deterministic failure for a nonempty node whose digest equals `Z`. Rebuild and incremental maintenance must agree on the root for the same projected map.

The proposal preserves the [L1 projection](../state-root.md#3-how-it-is-built-and-wired-into-consensus) and its empty-value deletion rule. L2 selects its path and presence conventions through the authenticated execution profile, including support for a present zero-length value.

## Proofs

Assign the encoding a separate proof identifier. The authenticated momentum version selects the L1 commitment profile. The execution profile selects it for L2. A response's proof identifier serves as a consistency check against that selection.

A proof contains the terminal depth `d` in 0–256, the terminal and a root-to-terminal sibling bitmap with one nonzero digest for each set bit. The bitmap has `ceil(d / 8)` bytes with bits ordered most significant first. Bound the depth and value lengths before allocation. Require zero unused bits and exact payload consumption.

| Terminal | Verification |
| --- | --- |
| Member | Hash the supplied value under tag `0x02`, then authenticate the queried path and value digest under tag `0x00`. |
| Empty subtree | Start at `Z` and report absence. |
| Neighbor leaf | Check that its complete path differs from the queried path and shares the first `d` bits. Use its fixed 32-byte value digest to reconstruct the tagged leaf and report absence. |

Fold the terminal and siblings toward the root using the queried path. The immediate sibling of a non-root terminal is nonempty in a canonical tree. Otherwise the singleton would lift or the empty pair would collapse.

A neighbor opening carries the full path and a fixed 32-byte value digest.
The opening cost is independent of the neighbor value size. A digest is
not a hiding commitment for a low-entropy value. The raw-leaf alternative
uses `H(0x00 ∥ path ∥ value)` and discloses the neighbor value. Both encodings
require separate profile identifiers. The earlier `0x03` value-leaf
experiment also has a distinct root and proof profile. Its results do not
define the proposed `0x00` profile.

## Cost

The SHA3-256 rate is 136 bytes. Each preimage uses
`1 + floor(length / 136)` permutations. The table uses a depth-zero
singleton, with a seven-byte proof header and a two-byte member value
length. The neighbor path is 32 bytes. At nonzero depth add the bitmap
and encoded siblings to both proofs, and one branch permutation per level.

| Value bytes | Terminal | Raw proof bytes | Proposed proof bytes | Raw leaf permutations | Proposed leaf permutations |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32 | Member | 41 | 41 | 1 | 2 |
| 32 | Neighbor absence | 73 | 71 | 1 | 1 |
| 16,384 | Member | 16,393 | 16,393 | 121 | 122 |
| 16,384 | Neighbor absence | 16,425 | 71 | 121 | 1 |

Earlier Go and TypeScript build and fold measurements used the raw-leaf
alternative. The 4,096-leaf fixture replayed 930 membership paths and
counted 239,010 V1 and 13,317 raw compressed permutations. For the same
short values, the proposed commitment adds 930 value-hash permutations
to that fold. On the modeled 1,048,576-leaf mixed-read workload, the
membership estimate is 21,699 permutations versus 239,010 in V1.
Persistent storage I/O, guest cycles and production snapshot rebuilds
require separate measurement. [FIPS 202](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.202.pdf)

The [TypeScript control](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/snapshots/7976bd05066fa7fb3bdd48f5acbe85821809d412/research/proving/r3-smt-bench/leaf-openings.test.mts)
and [Go control](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/snapshots/7976bd05066fa7fb3bdd48f5acbe85821809d412/research/proving/r3-smt-bench/leaf_openings_test.go) cover the same
opening sizes and permutation model. The archived [tree-wide results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/results.json)
measure the earlier raw-value profile. The paired run below adds
same-fixture measurements for the pre-hashed profile.

### Depth-nine opening controls

Go and TypeScript agreed on the reconstructed roots and verification
permutation counts for a three-leaf tree. The terminal sits at depth
nine and the proof carries a two-byte bitmap and two sibling hashes.
The encoded sizes below include the header, bitmap, sibling hashes
and terminal payload. Permutation counts include all nine branch folds.

| Value bytes | Opening | Raw bytes | Pre-hashed bytes | Raw permutations | Pre-hashed permutations |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32 | Member | 107 | 107 | 10 | 11 |
| 32 | Neighbor absence | 139 | 137 | 10 | 10 |
| 16,384 | Member | 16,459 | 16,459 | 130 | 131 |
| 16,384 | Neighbor absence | 16,491 | 137 | 130 | 10 |

The pre-hashed profile adds one permutation in the measured member
openings and keeps the neighbor opening at 137 bytes for both value
sizes. The controls count hashing work and model encoded size before the
proof identifier is assigned. [Paired results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/leaf-opening-results.json)

### Host fold timings

The table reports median microseconds per opening across five samples on
Darwin arm64. Each operation starts with a prepared opening, computes
the terminal hash and folds all nine branches. The Go runner uses
Go 1.25.14 with one Go CPU. The TypeScript runner uses Node.js 26.5.0
and reverses case order across alternate samples.

| Value bytes | Opening | Go raw, µs | Go pre-hashed, µs | Node raw, µs | Node pre-hashed, µs |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32 | Member | 2.11 | 2.32 | 7.63 | 8.68 |
| 32 | Neighbor absence | 2.19 | 2.14 | 7.79 | 7.61 |
| 16,384 | Member | 19.26 | 19.54 | 24.53 | 25.25 |
| 16,384 | Neighbor absence | 19.84 | 2.18 | 24.06 | 7.66 |

Measurements cover the three-leaf synthetic tree. Proof decoding,
database access, production snapshot rebuilds and guest cycles require
separate measurements. [Raw samples and allocation counts](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/leaf-opening-timings.json)

### Tree-wide measurements

Go and TypeScript used the same 4,096 pre-sorted keys and the same 930
membership paths for all three profiles. They agreed on each root,
depth and permutation count. The V1 and raw-value models reproduced the
archived results. Times are medians of five samples on Darwin arm64.

| Profile | Build permutations | Replay permutations | Go build, ms | Go replay, ms | Node build, ms | Node replay, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 | 1,003,822 | 239,010 | 279.23 | 67.30 | 3267.12 | 784.10 |
| Raw compressed | 10,106 | 13,317 | 3.27 | 3.89 | 34.03 | 45.27 |
| Pre-hashed compressed | 14,202 | 14,247 | 4.67 | 4.11 | 47.28 | 49.19 |

The pre-hashed profile uses 5.96% of V1's verification permutations
on this fixture and adds one permutation per membership opening
relative to raw compression. Whole-tree replay uses
32-byte values. The separate depth-nine measurements cover 16 KiB values
and neighbor absence. [Paired tree results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/tree-profile-results.json)

### Mixed-value batch

The same 4,096 keys form a second fixture in which every eighth sorted
value has 16 KiB. Each group of 930 openings uses 116 of those large
values. The neighbor queries terminate at distinct leaves under their
shared prefixes. Go and TypeScript agreed on each root, modeled size
and permutation count. Host times are five-sample medians of
replaying a full group of prepared openings.

| Profile | Opening | Modeled bytes | SHA3-256 permutations | Go, ms | Node, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| Raw compressed | Member | 2,304,153 | 27,237 | 7.45 | 88.53 |
| Raw compressed | Neighbor absence | 2,333,913 | 27,237 | 7.63 | 88.81 |
| Pre-hashed compressed | Member | 2,304,153 | 28,167 | 7.96 | 91.06 |
| Pre-hashed compressed | Neighbor absence | 435,221 | 13,317 | 3.87 | 46.36 |

The pre-hashed neighbor batch uses 18.65% of the raw profile's
modeled bytes for this distribution. The pre-hashed membership batch
carries the same bytes and adds one permutation per opening.
[Mixed fixture results and raw samples](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/mixed-opening-results.json)

The pinned TypeScript SDK verified 930 serialized V1 membership
proofs and 930 serialized V1 absence proofs on the same mixed-value
fixture. The absence queries differ from their neighbors at the final
path bit. A later TypeScript benchmark serialized the 930 member and
930 neighbor openings in each compressed profile and folded all of
them back to their fixture roots. Both profiles matched the byte
counts and SHA3-256 permutations in the table. The ordered byte
streams have separate SHA-256 fingerprints. Go 1.25.14 reproduced
each compressed profile's root, byte counts and ordered member and
neighbor proof-stream digests. The benchmark uses a local encoding.
The release wire profile remains open.
[Serialized compressed openings](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/mixed-serialized-openings-results.json)

| V1 opening | Serialized bytes | SHA3-256 permutations |
| --- | ---: | ---: |
| Member | 2,389,646 | 252,930 |
| Neighbor absence | 489,094 | 238,080 |

The proposed member batch uses 11.1% of the V1 fold permutations.
For neighbor absence, the proposed encoding uses 11.0% fewer bytes
and 94.4% fewer fold permutations. Go 1.24.1 independently issued
and verified the V1 absence proofs in the same query order. The root
and ordered proof-stream SHA-256 matched the TypeScript run. Go
1.25.14 also reproduced the root and the ordered digest for all 930
serialized V1 membership proofs. [Go results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/go-wire-and-regression-results.json)
[V1 mixed opening results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/v1-mixed-opening-results.json) ·
[Go absence parity](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/v1-absence-parity-results.json)

### Verification from encoded bytes

Node.js 26.5.0 read, hashed and checked the prepared proof streams in
memory. It used the pinned SDK for V1 and the benchmark decoder for
compressed profiles. Each median is from five samples of 930 proofs.
Fixture generation, encoding and I/O are outside the timed workload.

Go 1.25.14 ran the matching encoded workloads on Darwin arm64 with
one Go CPU and five samples per workload. Go used the pinned node
implementation for V1 and the experimental Go decoders for both
compressed profiles.

| Profile | Go member, ms | Go neighbor absence, ms | Node member, ms | Node neighbor absence, ms |
| --- | ---: | ---: | ---: | ---: |
| V1 | 86.43 | 84.59 | 1,056.45 | 961.06 |
| Raw compressed | 10.45 | 8.67 | 91.75 | 92.43 |
| Pre-hashed compressed | 9.67 | 4.54 | 94.67 | 47.37 |

The raw compressed neighbor batch took 1.91 times as long as the
pre-hashed batch in Go and 1.95 times as long in Node. Both runs measure
host verification of prepared bytes. The release decoder and guest
performance still require qualification. [Go timing samples](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/go-wire-and-regression-results.json)
[Timing samples, runtime and source pins](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/mixed-wire-verification-timings.json)

### Paired Linux amd64 verification

Go 1.25.14 and Node.js 26.5.0 checked matching ordered proof streams
on one Linux amd64 CPU. The medians cover five samples of 930 encoded
openings per case. Timing includes decoding and root verification.
Fixture generation, serialization and I/O occur outside the timed
workload.

| Profile | Go member, ms | Go neighbor absence, ms | Node member, ms | Node neighbor absence, ms |
| --- | ---: | ---: | ---: | ---: |
| V1 full depth | 89.233 | 80.820 | 1,784.789 | 1,606.225 |
| Raw compressed | 8.602 | 8.587 | 166.433 | 166.459 |
| Pre-hashed compressed | 8.811 | 4.325 | 172.452 | 88.461 |

The raw compressed neighbor batch took 1.99 times as long as the
pre-hashed batch in Go and 1.88 times as long in Node. Both compressed
profiles carried 2,304,153 membership bytes. The pre-hashed profile
reduced neighbor bytes from 2,333,913 to 435,221 and increased
membership fold permutations from 27,237 to 28,167. These are host
measurements for the experimental encoding. Guest costs and release
wire qualification remain open.
[Proof-stream digests and timing samples](https://github.com/edgepillar/zeno-phase2-experiments/blob/625d16df97fc936cde18a9d6358f40707f50c9df/research/proving/r3-smt-bench/paired-linux-amd64-wire-results.json) · [Paired Linux run](https://github.com/edgepillar/zeno-phase2-experiments/actions/runs/47241518625/attempts/1)

## Migration before activation

The latest stable node release checked, `v0.0.10-alphanet`, and the
sampled upstream `dev` commit omit the StateRoot header field. The
pinned Zeno implementation includes the field and uses a placeholder
for the StateRoot spork ID. The production pin requires the governance
creation hash in a released node build.
[Stable node source](https://github.com/zenon-network/go-zenon/blob/e8986a63f164259053e0342ceaf9a68cb85d649e/chain/nom/momentum.go) ·
[Development source](https://github.com/zenon-network/go-zenon/blob/e4d3b59dc1a1edc8db43a4abc7bcb93bf8dc1254/chain/nom/momentum.go) ·
[Zeno spork declaration](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/common/types/spork.go#L70-L95)

On December 2, 2026 at 9:44 UTC, two registered mainnet RPCs agreed on the signed
version-1 momentum at height 14,766,252 before and after the spork
query. Its header has no StateRoot. Both endpoints reported 7
spork records, with no StateRoot-named entry. This is an endpoint
observation. The activation decision requires the governance creation
ID, an authenticated enforcement record, checkpoint ancestry and
producer eligibility. [Release and signed-header observations](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/state-root-release-readiness.json)

1. Confirm the actual chain state and activation identifier before assigning a new commitment version. Preserve the signed rules for each existing momentum version. If old roots are already authenticated, use a later, separately versioned transition. See the [parent-state boundary](#parent-state-boundary) for the producer and verifier checks.
2. Derive the new tree from the projected entries in a canonical snapshot anchored by height and momentum hash, or recover those entries through canonical replay. Build into a separate store format and retain the old derived store.
3. Compare independently produced projections and roots at the same anchor. Catch up to the canonical frontier. Commit its identity and root together. Exercise interrupted rebuild, live insert, restart, reorg, historical proofs and pruning against both formats.
4. Upgrade the producer, verifier, proof RPC, Go and TypeScript readers together. Bind cached roots and proofs to chain, momentum identity and profile. Keep prior proof codecs for their own root versions.
5. Schedule Settlement only after its state-proof dependency is available. Treat any L2 change as a separate execution-profile decision covering the STF identity, boundary root, witness formats, history and verifying key.

### Parent-state boundary

Let `E` be the governance enforcement height and `P` the first
authenticated parent at or above `E` whose store contains the matching
activated spork. The first eligible root-bearing child is at
`P + 1`. If the activation record is present at `E`, this is
`E + 1`. Use the candidate's own authenticated parent on each
branch. [Parent activation rule](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/chain/cache/spork.go#L17-L37)

In the pinned implementation the producer selects version 3 only if
both the spork and its local state tree are ready. A verifier selects
version 3 from the activated parent. Qualify the required store on
eligible producers before enforcement. At an eligible parent, a
producer with an unavailable or stale store must wait for a verified
store before producing the required root-bearing child. The release
rehearsal covers this condition and the version-2 price-field
transition. [Producer readiness](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/pillar/worker_momentum.go#L11-L33) ·
[Verifier version selection](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/verifier/momentum.go#L168-L186) ·
[Momentum hash](https://github.com/digitalSloth/go-zenon/blob/a818308382ca23e280bc14e9481889bb13ceb604/chain/nom/momentum.go#L118-L131)

Proof RPCs select the codec from the authenticated header version.
For a header without an authenticated StateRoot, return an explicit
unavailable result for state-root proofs. After a reorg, recheck
activation against the replacement branch's parent and invalidate
canonical cache entries for replaced momenta. Keep historical proofs
bound to their original momentum identity and profile. Verify
committed headers using their original version after enforcement.

### In-memory checkpoint rehearsal

Go and TypeScript started from the same 4,096-entry synthetic snapshot
and built it incrementally in reverse sorted path order. Each of ten
checked states matched a fresh sorted rebuild and the other runtime.
The replay overwrote a 16 KiB value, split a pair after 255 shared bits,
lifted the remaining singleton, removed a member and checked that an
absent deletion left the tree unchanged. Restoring the original
checkpoint recovered its exact root before an alternate update
sequence, which includes a present empty value as a tree-level case.
[Checkpoint roots and source pins](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/checkpoint-replay-results.json)

This control establishes in-memory commitment parity for the proposed profile.

### LevelDB restart rehearsal

Seven fresh read-only Go processes reopened a synthetic LevelDB store.
A partial snapshot persisted 2,048 rows while the previous published
frontier remained readable. The completed snapshot then published its
height, identity and root as one synchronized batch with its rows.
The test reopened a replacement at the same height, recovered the
previous sibling by identity and restored the original frontier.
Each published root matched the independent TypeScript replay.
[Restart results and source pins](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/checkpoint-reopen-results.json)

The fixture covers logical publication and process restart. Release
qualification still covers the node's derived store, interrupted
production rebuilds, signed activation and historical proof service.

### Synthetic node projection

The retained Go audit fixture contains 128 synthetic account-store rows.
Go and TypeScript reproduced the archived V1 and raw compressed roots.
The proposed commitment also matched between both runtimes and between
a sorted rebuild and incremental insertion. Each profile replayed all
128 membership paths in each runtime. Rebuilding from hashed paths took
32,032 SHA3 permutations for V1, 301 for raw compression and 429 for the
proposal. [Projection results](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/node-projection-results.json)

### Signed synthetic checkpoint

A local Ed25519 fixture envelope binds the height, identity and V1 root
of the same 128-row projection. Go and TypeScript verify the signature
and agree on the reconstructed V1 root, proposed value-hashed root and
SHA-256 of the signed message. The Go V1 reconstruction uses the pinned
node trie. The fixture uses its own envelope format. The native signed
activation check remains a release requirement.
[Signed-checkpoint control](https://github.com/edgepillar/zeno-phase2-experiments/blob/52f5e1567ea790f1ac83ebb9f2f338976ee9c987/research/proving/r3-smt-bench/signed-checkpoint-native-results.json)

## Release checks

- Independent Go and TypeScript implementations agree on empty, present-empty, singleton, shared-prefix, delete, overwrite, membership and absence cases. Check the maximum depth, leaf padding boundaries and exact encoding.
- Rebuild and incremental roots agree on a pinned representative L1 snapshot and an activation rehearsal. Record resource use and verify rollback across the boundary.
- Producers and clients select each commitment from authenticated version information and verify proofs before and after the transition. Governance confirms the activation evidence and enforcement height.
- Measure guest costs separately before adopting the profile for Phase 2 L2 validity proofs.
