# Paired SMT verification benchmark

This benchmark verifies the same 930 members of a 4,096-leaf synthetic
state under three SHA3-256 commitments. The TypeScript runner generates
all three inputs from the public Phase 3 fixture labels and indices.
The generated inputs matched the earlier Go-backed fixtures byte for byte.

## Reproduce the Node.js run

From the repository root, use Node.js 26.5.0.

```sh
reference=research/proving/settlement-claim/testdata/compressed-multiproof-reference.mts
node "$reference" --synthetic-host-benchmark
```

Each run records five samples per profile with a minimum of 180 ms per
sample. Each operation decodes a preloaded witness, verifies the root and
checks a SHA-256 digest over the authenticated results. Fixture generation
is outside the timer. The JSON report records the number of operations
and elapsed nanoseconds for each sample.

To check individual witness bytes without running the benchmark, select
`V1/phase3`, `ZMP1/phase3` or `ZMV1/phase3`. The command streams the
input to stdout.

```sh
node "$reference" --synthetic-input V1/phase3 | shasum -a 256
```

## Recorded host results

Each row summarizes ten samples from two Node.js 26.5.0 runs on Darwin
arm64. All three profiles used the same ordered paths and values. The input
sizes include the root and query paths. The SHA3-256 counts cover root
authentication.

| Profile | Input bytes | SHA3-256 permutations | Median ms per group | Observed range in ms |
| --- | ---: | ---: | ---: | ---: |
| Full-depth V1 | 160,217 | 230,536 | 217.53 | 199.28–360.25 |
| Compressed raw leaf (`ZMP1`) | 163,544 | 4,940 | 6.41 | 5.31–13.95 |
| Compressed value-committed leaf (`ZMV1`) | 163,544 | 5,870 | 6.49 | 6.01–9.77 |

[Raw samples and input hashes](paired-host-results.json)

The paired Go timing and SP1 guest cycle measurements remain pending.
Earlier Go and TypeScript benchmarks cover builds and separate proof
folds. [Phase 3 build and fold results](README.md)
