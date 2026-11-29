# R4 — Can an embedded contract verify the SNARK?

**Status** Both Go configurations verified SP1 v6.0.0 and v6.1.0 PLONK fixtures on Darwin arm64. Node integration and verifier pricing pending.

**Spec** [Phase 2 §4.4 and §5](../../phase-2/SPEC.md#44-cross-language-boundaries)

## Findings

The pinned node targets Go 1.23. SP1 v6.10.0 pins `gnark v0.14.0` through a replacement, `github.com/p4u/gnark v0.0.0-20251217225531-cd7874155e26`, with `gnark-crypto v0.19.3-0.20251115174214-022ec58e8c19`. Upstream gnark v0.14.0 declares `gnark-crypto v0.19.0`. Both gnark choices and the SP1 Go module declare Go 1.24.0. Test a toolchain upgrade separately from the verifier selection. [SP1 module](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/go.mod), [upstream module](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/go.mod), [fork module](https://raw.githubusercontent.com/p4u/gnark/cd7874155e26/go.mod)

| Go configuration | Purpose | Evidence |
| --- | --- | --- |
| SP1's pinned fork and crypto dependency | Reference for SP1's native BN254 PLONK path | Verified both published proofs with their release keys and a pure-Go adapter. |
| Upstream gnark v0.14.0 and upstream crypto dependency | Evaluate an upstream-only dependency | Verified the same proofs, release keys and five-input statements. |
| Upstream gnark with SP1's crypto dependency | Diagnose compatibility if the other configurations diverge | Available for follow-up if a fixture exposes a discrepancy. |

SP1's Go CLI helper calls native `Proof.ReadFrom` before `plonk.Verify`. The SDK on-chain format carries a four-byte wrap-key prefix and three 32-byte words for exit code, `vk_root` and nonce, followed by the encoded proof. That envelope requires explicit translation to the pinned native codec if chosen for Settlement. The wrapper prefix aids dispatch, and the full registry key determines verification. Prefer a single format in the consensus API. [SP1 Go helper](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/sp1/verify.go), [SP1 SDK PLONK verifier](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/verifier/src/plonk/mod.rs)

The two reviewed BN254 `ReadFrom` implementations read the same proof fields in the same order. The Solidity encoding omits the linearization evaluation that the native verifier expects. The fixture adapter reconstructs it from the pinned verification key, statement and transcript, then calls the regular gnark verifier. [Upstream native codec](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/backend/plonk/bn254/marshal.go), [Solidity proof encoding](https://github.com/Consensys/gnark/blob/v0.14.0/backend/plonk/bn254/solidity.go#L1225)

The five field inputs are `stfProgramVKey`, the committed public-values digest, success exit code, registered `vk_root` and the proof nonce. Build the public values from the canonical claim and authenticated L1 state. Pin the digest rule, including any field conversion, to the selected wrap profile. Resolve the complete key and expected success code from policy and enforce exact lengths and canonical encodings. Validate shape and activation before expensive verification and update Settlement state atomically after success. Avoid bringing the CLI's filesystem, CGO entry points or panic behavior into consensus.

## Published proof measurement

SP1 SDK v6.10.0 uses the v6.1.0 wrapping circuit. The v6.1.0 test used the SASH project's published TinyLlama PLONK fixture with Succinct's 34,368-byte release verification key. The key SHA-256 `5a093a2fcb46394f5cadfe55c44d4d572fad9cec7aeb38026b0278322ef07fac` matches the wrapper's full verifier hash. The fixture carries the matching four-byte selector and `vk_root`. The test reconstructs the five field inputs using the wrapper's masked SHA-256 rule for the 32 public-value bytes and verifies the proof in both Go configurations. [TinyLlama fixture](https://github.com/AbdelStark/verifiable-inference-ethereum/blob/79e53c451c8db1acbd82dd22bab19cdd3a36a8d7/contracts/fixtures/tinyllama.plonk.json), [v6.1.0 release key](https://github.com/succinctlabs/sp1/blob/d454975ac7c1126097e36eceda9bce2cb9899da4/crates/verifier/vk-artifacts/plonk_vk.bin), [v6.1.0 wrapper](https://github.com/succinctlabs/sp1-contracts/blob/d3629729c3216eb51bd4859d027a8eb729399fa4/contracts/src/v6.1.0/SP1VerifierPlonk.sol)

Both published fixtures measured 964 wrapped bytes, an 864-byte Solidity proof body and a 584-byte compressed native proof. For each fixture, the two Go configurations produced matching native SHA-256 digests, verified again after native decoding and recovered the original Solidity body byte for byte. The v6.1.0 native proof digest is `ac9dcdbb31f49b1c25720339961ea0ff70548cd3bb9753a482f95a87e4ae0849`. The v6.0.0 native proof digest is `e3b1bef0ec6fe897df93f22a83c2a9e0e8b16723f1b4f13dab375bafb69ac916`. [Succinct's v6.0.0 fixture](https://github.com/succinctlabs/sp1-contracts/blob/d3629729c3216eb51bd4859d027a8eb729399fa4/contracts/test/SP1VerifierPlonkV6.t.sol), [v6.0.0 release key](https://github.com/succinctlabs/sp1/blob/f87f8d6ff005d542db22e241928319f5e96a4609/crates/verifier/vk-artifacts/plonk_vk.bin)

| Wrap circuit | Go configuration | Native verify, median | Solidity body decode and verify, median | Allocations/op, verify / decode and verify |
| --- | --- | ---: | ---: | ---: |
| v6.1.0 | SP1 fork | 1.128 ms | 1.171 ms | 820 / 910 |
| v6.1.0 | Upstream gnark | 1.096 ms | 1.177 ms | 820 / 910 |
| v6.0.0 | SP1 fork | 1.052 ms | 1.054 ms | 821 / 912 |
| v6.0.0 | Upstream gnark | 1.095 ms | 1.104 ms | 821 / 912 |

Each median uses five samples on Go 1.25.14, Darwin arm64, with `CGO_ENABLED=0` and one Go CPU. The November 30 v6.1.0 tests ran on a virtualized Apple M4 Max. Both verification tests, benchmarks and their enclosing commands exited successfully. In the earlier v6.0.0 measurement the tests and benchmark subprocesses exited successfully and the enclosing command's incomplete result was retained. The timings exclude verification-key loading, envelope checks and public-value hashing.

## Qualification

Run the verifier with `CGO_ENABLED=0` on the supported node architectures and qualify the node's Go toolchain upgrade. Check the complete Zeno Settlement statement and the consensus decoding bounds in the node. Measure verification and allocation costs under the accepted input limits before selecting a dependency or setting the verifier surcharge.

The 15 KiB commitment cap and 16 KiB ABI cap both apply. Measure the wrapped proof bytes and keep the verifier cost as a separate explicit L1 plasma component. Vendor EVM verifier gas cannot price this Go path. [R1 byte and plasma budget](R1-zkvm-selection.md#submission-sizing), [R8 key selection](R8-verifying-key-versioning.md)
