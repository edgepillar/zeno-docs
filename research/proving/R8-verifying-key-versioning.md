# R8 — Can the verifying key replace `stfSpecHash` and Settlement's version checks?

**Status** Draft two-layer registry and versioning decision. Verifier integration pending.

**Spec** [Phase 2 §4.9 and §5](../../phase-2/SPEC.md#49-proof-policy-and-key-registry)

## Findings

In the verified node, `DomainRecord.StfSpecHash` identifies the configured STF. The executor recovery path checks it against snapshot tags. The gateway uses it when opening a snapshot and surfaces it to clients. Phase 1 `decodeBatchCommitment` checks all nine version fields and requires empty `proofData`. The registry at `validityKeyRegistryPrefix = 0x11` reserves an entry keyed by a 32-byte identifier. The reserved schema does not power verification yet.

## Program identity and wrapping policy

| Layer | Authority | Update rule |
| --- | --- | --- |
| Domain STF | Keep `DomainRecord.StfSpecHash`. For a validity domain the value is its canonical `stfProgramVKey`. | A delayed domain update selects the new program key and its allowed state transition. Bind the runtime, metering, input, SMT and result profiles to a registered manifest digest tied to the key. |
| Global verifier registry | Key `0x11 || registryId` selects an immutable record with the proof format, `zkVMWrapKey`, `vk_root` or the backend's control-root equivalent, and the public-input rules. | A scoped activation schedule selects an approved entry at a consensus height. A compatible wrap update preserves domain program keys. |

Bind each identifier to a canonical encoding of the full key and profile parameters. Resolve the registry from L1 state and confirm the public statement matches the selected entry and the domain's program key. For an SP1 candidate, supply the pinned `stfProgramVKey`, the independently rebuilt claim digest, the expected success code, the registered `vk_root` and the canonical proof nonce to the wrap verifier. A short selector in proof bytes is a consistency check. Use the complete registry key to select the authority. [R4](R4-onchain-snark-verify.md)

A delayed wrap rotation supports a compatible zkVM revision and allows grace only for explicitly authorized profiles. An emergency pause covers acceptance under an affected verifier. Historical verification resolves the registry entry in force at the original acceptance height. Pruning and grace policy must preserve that fact. If the new backend or release changes the program key, qualify a separate delayed domain rekey and explicit snapshot and root linkage. Reuse of the same executable alone does not establish identity compatibility.

## Version checks

Keep independent L1 checks for `protocol_version`, `outbox_version` and `damode_version` because the node decodes the envelope, proves or relays withdrawals and validates DA mode policy. Under the new validity profile, remove the independent L1 checks for the six guest-internal versions below. The program and manifest bind their semantics and the explicit codec version still gates decoding.

- `runtime_profile_version` and `metering_version`.
- `serialization_version` and `statediff_version`.
- `executionresult_version` and `receipt_version`.

Version-aware clients, gateway and workers continue to check the formats they parse. For any internal fields retained on the wire, authenticate them against the selected manifest and bind them to the verified claim. Allocate a distinct commitment profile as part of the validity upgrade. Account for the Phase 1 reservation of `protocol_version = 2` for a mint-flow format before assigning the validity version. Preserve Phase 1 decoding and snapshot identity under its recorded profile.

## Qualification

Trace every reader of STF identity and every wire-format check. Test a compatible wrap rotation with the same program key, a domain upgrade with an explicit root boundary and a historic snapshot reopened under its original identity. Qualify deterministic rejection of wrong keys, wrong claim context, unapproved wrapping profiles and unsupported external formats. Verify the administrator delay, pause, reorg and historical lookup boundaries independently.
