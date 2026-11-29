# R4 — Can an embedded contract verify the SNARK?

**Status** SP1 v6.0.0 fixture parity measured on Darwin arm64. Current circuit parity and verifier pricing pending.

**Spec** [Phase 2 §4.4 and §5](../../phase-2/SPEC.md#44-cross-language-boundaries)

## Findings

The pinned node targets Go 1.23. SP1 v6.10.0 pins `gnark v0.14.0` through a replacement, `github.com/p4u/gnark v0.0.0-20251217225531-cd7874155e26`, with `gnark-crypto v0.19.3-0.20251115174214-022ec58e8c19`. Upstream gnark v0.14.0 declares `gnark-crypto v0.19.0`. Both gnark choices and the SP1 Go module declare Go 1.24.0. Test a toolchain upgrade separately from the verifier selection. [SP1 module](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/go.mod), [upstream module](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/go.mod), [fork module](https://raw.githubusercontent.com/p4u/gnark/cd7874155e26/go.mod)

| Lane | Purpose | Evidence required |
| --- | --- | --- |
| SP1's pinned fork and crypto dependency | Reference for SP1's native BN254 PLONK path | Parse and verify an authentic release-matched proof and registered key with a pure-Go adapter. |
| Upstream v0.14.0 and upstream crypto dependency | Test an upstream-only consensus dependency | Verify the same key, proof and five-input transcript. Compare outcomes, canonical parsing and allocations. |
| Upstream gnark with SP1's crypto dependency | Diagnose dependency compatibility if the upstream-only lane diverges | Isolate curve serialization and transcript behavior with the same benign fixtures. |

SP1's Go CLI helper calls native `Proof.ReadFrom` before `plonk.Verify`. The SDK on-chain format carries a four-byte wrap-key prefix and three 32-byte words for exit code, `vk_root` and nonce, followed by the encoded proof. That envelope requires explicit translation to the pinned native codec if chosen for Settlement. The wrapper prefix aids dispatch, and the full registry key determines verification. Prefer a single format in the consensus API. [SP1 Go helper](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/sp1/verify.go), [SP1 SDK PLONK verifier](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/verifier/src/plonk/mod.rs)

The two reviewed BN254 `ReadFrom` implementations read the same proof fields in the same order. The Solidity encoding omits the linearization evaluation that the native verifier expects. The fixture adapter reconstructs it from the pinned verification key, statement and transcript, then calls the regular gnark verifier. [Upstream native codec](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/backend/plonk/bn254/marshal.go), [Solidity proof encoding](https://github.com/Consensys/gnark/blob/v0.14.0/backend/plonk/bn254/solidity.go#L1225)

The five field inputs are `stfProgramVKey`, the committed public-values digest, success exit code, registered `vk_root` and the proof nonce. Build the public values from the canonical claim and authenticated L1 state. Pin the digest rule, including any field conversion, to the selected wrap profile. Resolve the complete key and expected success code from policy and enforce exact lengths and canonical encodings. Validate shape and activation before expensive verification and update Settlement state atomically after success. Avoid bringing the CLI's filesystem, CGO entry points or panic behavior into consensus.

## Published proof measurement

The paired test used Succinct's published v6.0.0 PLONK proof and matching release key. It checked the full verification-key hash and the wrapper's expected recursion root. The layout was 964 wrapped bytes, an 864-byte Solidity proof body and a 584-byte compressed native gnark proof. Both module graphs accepted the same five-field statement and emitted the same native proof SHA-256, `e3b1bef0ec6fe897df93f22a83c2a9e0e8b16723f1b4f13dab375bafb69ac916`. Both verified again after native re-decoding and recovered the exact original Solidity proof body. [Official fixture](https://github.com/succinctlabs/sp1-contracts/blob/d3629729c3216eb51bd4859d027a8eb729399fa4/contracts/test/SP1VerifierPlonkV6.t.sol), [v6.0.0 key](https://github.com/succinctlabs/sp1/blob/f87f8d6ff005d542db22e241928319f5e96a4609/crates/verifier/vk-artifacts/plonk_vk.bin)

| Module graph | Native verify, median | Solidity body decode and verify, median |
| --- | ---: | ---: |
| SP1's pinned fork with its crypto dependency | 1.052 ms | 1.054 ms |
| Upstream gnark v0.14.0 with its crypto dependency | 1.095 ms | 1.104 ms |

These are five-sample local medians on Go 1.25.14, Darwin arm64, with `CGO_ENABLED=0` and one Go CPU. Both verification tests and both benchmark subprocesses reported exit 0. The enclosing managed command ended with an incomplete record after those subprocesses exited. The timing scope excludes key loading and public-value decoding. The v6.10.0 SDK release uses the v6.1.0 wrapping circuit and a different key. Verify a valid proof with that key before choosing a dependency or pricing the consensus verifier. [v6.1.0 key](https://github.com/succinctlabs/sp1/blob/d83ed91f96701209613720708f36ffce0e98ed33/crates/verifier/vk-artifacts/plonk_vk.bin)

## Qualification

Extend the paired test to official valid proof and key files for the current wrapping circuit. Verify their digests and record the native and wire encodings. Test both module graphs with `CGO_ENABLED=0` on the supported node architectures. Confirm that the verifier matches SP1 on the complete public-input statement and that the chosen decoder enforces the consensus bounds. Report representative and bounded verify time, allocations and decode cost.

The 15 KiB commitment cap and 16 KiB ABI cap both apply. Measure the wrapped proof bytes and keep the verifier cost as a separate explicit L1 plasma component. Vendor EVM verifier gas cannot price this Go path. [R1 byte and plasma budget](R1-zkvm-selection.md#submission-sizing), [R8 key selection](R8-verifying-key-versioning.md)
