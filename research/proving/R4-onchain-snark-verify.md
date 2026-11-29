# R4 — Can an embedded contract verify the SNARK?

**Status** Source comparison complete. Native proof parity and verifier pricing pending.

**Spec** [Phase 2 §4.4 and §5](../../phase-2/SPEC.md#44-cross-language-boundaries)

## Findings

The pinned node targets Go 1.23. SP1 v6.10.0 pins `gnark v0.14.0` through a replacement, `github.com/p4u/gnark v0.0.0-20251217225531-cd7874155e26`, with `gnark-crypto v0.19.3-0.20251115174214-022ec58e8c19`. Upstream gnark v0.14.0 declares `gnark-crypto v0.19.0`. Both gnark choices and the SP1 Go module declare Go 1.24.0. Test a toolchain upgrade separately from the verifier selection. [SP1 module](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/go.mod), [upstream module](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/go.mod), [fork module](https://raw.githubusercontent.com/p4u/gnark/cd7874155e26/go.mod)

| Lane | Purpose | Evidence required |
| --- | --- | --- |
| SP1's pinned fork and crypto dependency | Reference for SP1's native BN254 PLONK path | Parse and verify an authentic release-matched proof and registered key with a pure-Go adapter. |
| Upstream v0.14.0 and upstream crypto dependency | Test an upstream-only consensus dependency | Verify the same key, proof and five-input transcript. Compare outcomes, canonical parsing and allocations. |
| Upstream gnark with SP1's crypto dependency | Diagnose dependency compatibility if the upstream-only lane diverges | Isolate curve serialization and transcript behavior with the same benign fixtures. |

SP1's Go CLI helper calls native `Proof.ReadFrom` before `plonk.Verify`. The SDK on-chain format carries a four-byte wrap-key prefix and three 32-byte words for exit code, `vk_root` and nonce, followed by the encoded proof. That envelope requires explicit translation to the pinned native codec if chosen for Settlement. The wrapper prefix aids dispatch, and the full registry key determines verification. Prefer a single format in the consensus API. [SP1 Go helper](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/recursion/gnark-ffi/go/sp1/verify.go), [SP1 SDK PLONK verifier](https://raw.githubusercontent.com/succinctlabs/sp1/v6.10.0/crates/verifier/src/plonk/mod.rs)

The two reviewed BN254 `ReadFrom` implementations read the same proof fields in the same order. The crypto module versions and verification behavior still need the paired fixture test to establish compatibility. [Upstream native codec](https://raw.githubusercontent.com/Consensys/gnark/v0.14.0/backend/plonk/bn254/marshal.go), [fork native codec](https://raw.githubusercontent.com/p4u/gnark/cd7874155e26/backend/plonk/bn254/marshal.go)

The five field inputs are `stfProgramVKey`, the committed public-values digest, success exit code, registered `vk_root` and the proof nonce. Build the public values from the canonical claim and authenticated L1 state. Pin the digest rule, including any field conversion, to the selected wrap profile. Resolve the complete key and expected success code from policy and enforce exact lengths and canonical encodings. Validate shape and activation before expensive verification and update Settlement state atomically after success. Avoid bringing the CLI's filesystem, CGO entry points or panic behavior into consensus.

## Qualification

Start with official release-matched valid proof and key files. Verify their digests and record which distinction between native and wire encoding each fixture covers. Test both module graphs with `CGO_ENABLED=0` on the supported node architectures. Check that the verifier matches SP1 on the complete public-input statement and terminates predictably on invalid formats. Report representative and bounded verify time, allocations and decode cost. This revision checked the Go source interfaces and manifests. It leaves proof equivalence and a node-grade adapter open.

The 15 KiB commitment cap and 16 KiB ABI cap both apply. Measure the wrapped proof bytes and keep the verifier cost as a separate explicit L1 plasma component. Vendor EVM verifier gas cannot price this Go path. [R1 byte and plasma budget](R1-zkvm-selection.md#submission-sizing), [R8 key selection](R8-verifying-key-versioning.md)
