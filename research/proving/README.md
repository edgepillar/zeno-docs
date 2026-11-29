# Proving

Phase 2 validity-proof research. `../../phase-2/SPEC.md` §5 defines each item: the question, the method and the data to collect. One file per item holds its findings and ends in measured data or a decision record.

| Item | Question | File | Status |
|---|---|---|---|
| R1 | Which zkVM? | [Candidate survey](R1-zkvm-selection.md) | Source and ABI baseline refreshed |
| R2 | What does proving WASM cost? | [Proving budget](R2-wasm-proving-cost.md) | Batch bounds proposed; guest measurements pending |
| R3 | Which SHA3-256 SMT profile? | [Host measurements and migration](R3-smt-hash.md) | Host benchmarks complete; activation decision open |
| R4 | Can an embedded contract verify the SNARK? | [Go verifier comparison](R4-onchain-snark-verify.md) | Both Go configurations verified and benchmarked the v6.1.0 fixture. Node qualification pending. |
| R5 | Who pays for proving? | [Proving economics](R5-proving-economics.md) | Cost model drafted |
| R6 | How does Ethereum learn Zenon finality? | [Zenon finality policy](R6-zenon-finality-on-ethereum.md) | Conditional model drafted |
| R7 | Can the guest verify Ethereum? | [Ethereum light client](R7-guest-verifies-ethereum.md) | Proof statement drafted |
| R8 | How do program and wrap keys change? | [Key registry](R8-verifying-key-versioning.md) | Two-layer rotation proposed |
| R9 | How does the input chain preserve an in-flight prefix? | [Input records](R9-input-chain-records.md) | Stable prefix and storage model drafted |

R6 and R7 serve an Ethereum bridge and are not on the mainnet path; they are tracked here because they share the zkVM.
