# R3 SHA3-256 benchmark

The November 29, 2026 run measured the same synthetic workloads in Go 1.25.14 with `golang.org/x/crypto v0.31.0` and TypeScript on Node.js 26.5.0 with `@noble/hashes 1.8.0`. The host was Darwin arm64 on a virtualized Apple M4 Max.

Each path and 32-byte value comes from SHA3-256 of a fixture label and a big-endian index. The build starts from presorted entries. The fold uses 930 precomputed membership sibling lists and excludes sorting, proof parsing, storage and I/O. The instrumented pass counts permutations by preimage length. Counters are inactive during timed runs.

| Operation | Leaves | V1 → compressed permutations | Go median, ms | TypeScript median, ms |
| --- | ---: | ---: | ---: | ---: |
| Build | 1,024 | 253,043 → 2,522 | 70.770 → 0.781 | 823.530 → 8.689 |
| Build | 4,096 | 1,003,822 → 10,106 | 276.419 → 3.180 | 3,266.804 → 34.933 |
| Replay 930 paths | 4,096 | 239,010 → 13,317 | 66.499 → 3.695 | 779.481 → 45.740 |

Each timing cell is the median of five samples. [Raw samples, allocation counts, fixture roots and projected workloads](results.json)

Both languages agreed on the four fixture roots and permutation counts. The Go full-depth model also compared against `RootOfLeaves`, the incremental `CompactTree`, and a generated member proof per fixture size. The TypeScript harness checked 17 valid inclusion and absence proofs from the SDK fixture. A subsequent run against the published SDK baseline reproduced all four roots, permutation counts and 17 positive cases. Mainnet database rebuilds and guest proving require separate measurements. [Compression RFC](../R3-smt-compression-rfc.md)

## Reproduce

Set `BENCHMARK_DIR` to the absolute path of this directory and `BENCHMARK_OUTPUT` to a writable directory for build outputs. Use locked dependencies from the relevant source tree. The published baselines below provide the positive reference APIs and vectors used by the harness. The original run used the source candidates recorded in [the Phase 2 proving draft](https://github.com/Zeno-L2/zeno-docs/pull/1).

Run the Go harness from the [go-zenon baseline](https://github.com/digitalSloth/go-zenon/tree/2835c436b197fece5c76adf4ba8dc1decca2e3ea) with its dependencies available.

```sh
GOWORK=off go test -c -mod=readonly -o "$BENCHMARK_OUTPUT/smtbench.test" \
  "$BENCHMARK_DIR/smt_bench_test.go"
"$BENCHMARK_OUTPUT/smtbench.test" -test.run='^TestPhase3Model$' -test.v
GOMAXPROCS=1 "$BENCHMARK_OUTPUT/smtbench.test" -test.run='^$' \
  -test.bench='^BenchmarkPhase3$' -test.benchtime=180ms -test.count=5 \
  -test.benchmem -test.cpu=1
```

Run the TypeScript harness from the [TypeScript SDK baseline](https://github.com/digitalSloth/znn-typescript-sdk/tree/75cd2565bd388c1df6b441bfcc1670e8da483c77) with its locked dependencies available.

```sh
node node_modules/typescript/bin/tsc --noEmit --strict --skipLibCheck \
  --target ES2022 --module NodeNext --typeRoots node_modules/@types --types node \
  "$BENCHMARK_DIR/smt-bench.mts"
node_modules/.bin/esbuild src/state/smt.ts --bundle --format=esm --platform=node \
  --outfile="$BENCHMARK_OUTPUT/sdk-smt.mjs"
node "$BENCHMARK_DIR/smt-bench.mts" "$PWD" "$BENCHMARK_OUTPUT/sdk-smt.mjs"
```

The TypeScript runner warms each operation and alternates case order across five samples. Each sample runs at least 180 ms or stops at 1,024 iterations.
