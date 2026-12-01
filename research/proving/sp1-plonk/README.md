# Reproduce the Zeno SP1 checkpoint tail

The fixture covers synthetic batch 1 over `[3,4)`. Use the supplied
handoff manifest and its separately communicated SHA-256. The source
checkpoint, guest ELF, release verification key and two unbound inputs
must match the manifest before setup. Start with a Linux amd64 or arm64
runner, 32 GiB RAM and 106 GiB free disk as initial sizing.

## Check the source and runner inputs

From this directory, set `SOURCE_CHECKOUT` to the checkout containing the
manifest's commit. Use an input directory with `guest.elf`, `plonk_vk.bin`,
`shortened-tail.draft.witness` and `shortened-tail.draft.public`.
Set `TOOLCHAINS` to the directory with the pinned Go and SP1 archives and
`LINUX_ARCH` to `amd64` or `arm64`.

```sh
python3 -B verify_tail_handoff.py "$HANDOFF_MANIFEST" "$HANDOFF_SHA256" \
  "$SOURCE_CHECKOUT" "$INPUTS" --git-source --batch-id 1 \
  --linux-toolchains "$LINUX_ARCH" "$TOOLCHAINS"
```

Use SP1 v6.10.0 at `d83ed91f96701209613720708f36ffce0e98ed33`, the
v6.1.0 PLONK circuit archive and Go 1.25.14. The handoff lists the SP1
lockfile pins and both Go module configurations.

## Derive the program key and bind the fixture

Run the pinned `cargo-prove` with `SP1_PROVER=light` and `RUST_LOG=off`.
Keep its original stdout, command exit and completeness status. Record
the byte count and SHA-256 for the ELF, executable and stdout in the setup
capture. The capture uses `setup_engine`, `elf`, `executable`, and
`command` with `state`, `actual_exit`, `output_complete` and `stdout`.

```sh
SP1_PROVER=light RUST_LOG=off "$CARGO_PROVE" prove vkey --elf "$INPUTS/guest.elf"
python3 -B program_setup.py --capture-receipt "$LINUX_ARCH" "$SP1_CLI_ARCHIVE" \
  "$INPUTS/guest.elf" "$SETUP_CAPTURE" "$SETUP_STDOUT"
```

Retain the exported JSON as `SETUP_RECEIPT`. Export `manifest`, `witness`,
`public` and `digest` with the binder by selecting the corresponding
`OUTPUT_KIND`. Check the bound streams against their declared sizes and
digests. Use the program key from the verified setup receipt.

```sh
python3 -B bind_replay.py "$INPUTS/shortened-tail.draft.witness" \
  "$INPUTS/shortened-tail.draft.public" "$SETUP_RECEIPT" "$OUTPUT_KIND" --batch-id 1
```

## Run the native prover

Verify the archive bytes with `node circuit-archive.mjs --verify-file`.
Retain the observed SHA-256. Verify an existing install with
`python3 -B circuit_stage.py` using the archive, observed SHA-256,
circuit base and budgeted decoded tar byte limit in that order. The base
contains the `v6.1.0` directory with the completed installation marker.

Stage `zeno_shortened_batch.rs` under `crates/sdk/examples/` in the pinned
SP1 checkout. Use the pinned Go executable, a C compiler and libclang for
the native gnark build. Keep the Cargo JSON report and record the native
executable's digest with `prover_build.py` in managed scratch.

```sh
GOTOOLCHAIN=local GOPROXY=off cargo build --manifest-path "$SP1_SOURCE/Cargo.toml" \
  --target-dir "$PROVER_TARGET_DIR" --locked --offline --release --message-format=json \
  -p sp1-sdk --features sp1-sdk/native-gnark --example zeno_shortened_batch \
  > "$CARGO_BUILD_REPORT"
```

Use the verified circuit base as `SP1_PLONK_CIRCUIT_PATH` and set
`SPV_TASK_SCRATCH` to the owned task's scratch directory. Register empty
proof and public output files there. The native example checks the
program key and the independently prepared public values and verifies
the proof before writing the result.

```sh
SP1_CIRCUIT_MODE=release "$PROVER" "$INPUTS/guest.elf" "$BOUND_WITNESS" \
  "$BOUND_PUBLIC" "$PROGRAM_KEY" "$PROOF_OUT" "$PUBLIC_OUT"
```

## Verify in both Go configurations

Repeat the build and checks with `MODFILE` set to `go.mod`, then `sp1.mod`.
Keep the captured binary and the build metadata from `go_build.py`. Set
the verifier environment from the independent manifest and prover output.

```sh
python3 -B go_build.py "$GO" "$MODFILE"
export SP1_PLONK_CLAIM_BYTES=636
export SP1_PLONK_EXPECTED_PUBLIC="$BOUND_PUBLIC"
export SP1_PLONK_EXPECTED_DIGEST="$BOUND_DIGEST"
export SP1_PLONK_PROGRAM_KEY="$PROGRAM_KEY"
export SP1_PLONK_PROVER_PUBLIC="$PUBLIC_OUT"
export SP1_PLONK_WRAPPED_PROOF="$PROOF_OUT"
export SP1_PLONK_KEY="$INPUTS/plonk_vk.bin"
"$VERIFIER" -test.run='^TestPreparedValidityProof$' -test.v
"$VERIFIER" -test.run='^$' -test.bench='^BenchmarkVerifyPreparedValidityProof$' \
  -test.benchmem -test.benchtime=200ms -test.count=5 -test.cpu=1 -test.v
```

Run the benchmark after its corresponding verification succeeds. Keep
separate build, verification and benchmark captures for each profile.
Record each command's actual exit, completeness and stdout fingerprint.
Include the build stderr fingerprint and the benchmark argument list.
Match each benchmark's claim, proof and verifier SHA-256 to its
verification log before comparing the five samples.

Report the exact architecture, toolchain versions, source and input
digests, program key, proof and public-value digests, circuit archive
SHA-256, both Go exits, wall time and peak RAM and disk use. For a failure,
record the last completed step and its exit. Use the synthetic batch 1
result for reproduction and interoperability evidence.
