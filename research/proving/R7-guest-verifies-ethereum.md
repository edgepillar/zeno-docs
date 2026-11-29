# R7 — Can the guest verify Ethereum?

**Status** Draft Ethereum light-client integration. Recursion and fixture qualification pending.

**Spec** [Phase 2 §5 R7](../../phase-2/SPEC.md#5-research-items)

## Findings

Compare SP1 Helios recursive verification and an equivalent RISC Zero receipt path under R1's candidate backends. Pin the guest program, verifier identity, wrapper and Ethereum fork configuration. The light-client construction maintains a trusted checkpoint and sync committee and proves advances from it. SP1 Helios distinguishes a finalized execution-state root from a mode that also commits the execution block hash and receipts root. The choice depends on what the bridge proves. [SP1 Helios](https://github.com/succinctlabs/sp1-helios), [RISC Zero recursion](https://dev.risczero.com/api/recursion)

## Foreign statement

- Bootstrap with a chain-specific trusted finalized beacon checkpoint, its current sync committee commitment, and fork parameters. Bind the Ethereum genesis validators root and chain context to the registered source. Define checkpoint freshness and the authorized recovery path.
- Verify the sync aggregate signature in the correct domain, signer participation, next-committee proofs, finality branch and fork-specific execution payload linkage from the finalized beacon header. Require a finalized update under the bridge's participation policy. Advance monotonically from the currently accepted state. A stale or optimistic update cannot authorize an asset action. [Ethereum light-client sync protocol](https://ethereum.github.io/consensus-specs/specs/altair/light-client/sync-protocol/)
- For a storage claim, verify the account and storage proof under the finalized execution state root. For a log, verify the receipt under the finalized execution receipts root and bind the emitting contract, event, transaction index and log index. Check the configured asset mapping, recipient, quantity and source event identifier. The identifier is consumed once by the Zeno domain.

The recursive statement must bind the pinned inner verifier and digest, the previous accepted light-client state, the successor state and the foreign fact used by the STF. A source RPC can provide update data. Its reported state carries authority only after the pinned verifier checks it. Choose proof-carrying update inputs with sufficient witness data for replay. A library or program upgrade changes the foreign proof profile and requires an explicit activation boundary. [R8](R8-verifying-key-versioning.md)

## Qualification

Use release-matched fixtures for normal finalized advancement, a sync-committee handoff, a supported fork transition, receipt and storage inclusion, and stale or unfinalized updates. Compare each final state against an independent Ethereum light client at the same checkpoint. Measure update cadence, receipt or compressed-proof size, recursive verification cycles, witness transport and bridge pricing. Use dated source snapshots when recording the accepted fork range. Keep this qualification separate from the Zeno mainnet release.
