# R6 — How does Ethereum learn Zenon finality?

**Status** Conditional bridge finality design. Common-prefix assumption and guest cost unqualified.

**Spec** [Phase 2 §5 R6](../../phase-2/SPEC.md#5-research-items)

## Findings

The pinned go-zenon configuration has 30 ten-second slots in an election tick. The election samples 15 from the 30 highest-ranked eligible pillars, then 15 from the remaining eligible pool, which includes the unselected ranked pillars. It shuffles the selected producers into slots. With fewer than 30 eligible pillars it can repeat producers. `consensus/election_algorithm.go` uses a deterministic seed derived from the proof momentum height. Each valid momentum has one Ed25519 signature over its canonical hash. The signature authenticates the scheduled producer and its header. The node has no on-chain aggregate finality certificate in this path.

## Verify election transitions

Start from a trusted Zenon checkpoint with the chain identity, header rules, and authenticated election state. The guest verifies linked heights and parents, header hash and signature, producing-address derivation, eligible slot and fork-version rules before using a momentum's StateRoot. Pin election ordering, tie breaking and PRNG semantics to the consensus revision. The epoch and election tick are distinct. For tick `t >= 2` the pinned election obtains its proof snapshot from the momentum before the end of tick `t - 2`. Qualify bootstrap and skipped-slot handling against go-zenon.

Verify each election transition, including one that crosses a membership or producing-key change. `ComputePillarDelegations` obtains the active Pillar registration list, delegates' assignments and ZNN balances from that snapshot. Those balances and embedded-contract storage lie within StateRoot's two whitelisted keyspaces. A set of individual membership proofs can authenticate supplied rows. Completeness needs an authenticated enumeration of the whole eligible registration and delegation set. The current sparse tree hashes database keys, so an application-level prefix cannot be enumerated by just proving a few members.

Use either a versioned, consensus-recomputed election snapshot commitment with a count and canonical ordering, or a proven state replay from the trusted checkpoint. For a snapshot commitment, include eligible identities, producing addresses, and weights derived from the full backed delegation map and committed balances. Compare the reconstructed snapshot and resulting schedule across epochs and ticks against native go-zenon. Bind the proof's snapshot to the canonical proof momentum and its authenticated root. Mixed-version deployments need an explicit initial checkpoint after StateRoot is available. [StateRoot coverage](../state-root.md), [SMT profile](R3-smt-hash.md)

## Conditional confirmation threshold

For a sensitivity calculation with `N >= 30` eligible pillars, let `a` be the compromised count among the top 30 and `b` the count outside that group. If both draws were uniform conditional on the first result, the first compromised seat count would be `X ~ Hypergeom(30, a, 15)`. Given `X = x`, the second count would be `Y ~ Hypergeom(N - 15, a + b - x, 15)`. Summing the joint probabilities for `X + Y >= f` gives a seat-tail estimate for any threshold `f` in that idealized model. The pinned deterministic sampler needs its own schedule and dependency analysis before this calculation can inform a security bound.

Define a bridge risk budget `ε` per accepted checkpoint. Let `L` be a conservative lower bound on the canonical lead over any viable conflicting suffix at that decision. Count eligible canonical progress under the pinned fork-choice rules, accounting for possible unseen progress and the bootstrap horizon. Let `q < 1/2` bound the conditional probability that the competing suffix gains one unit at the next observed comparison step, given prior steps and the qualified stake, network and scheduling assumptions. Let `δ` bound failure of those assumptions and of the initial lead estimate over the decision horizon.

In the resulting one-step lead model, the probability of ever returning from lead `L` to zero is bounded by `(q / (1 - q))^L`. With conditional step bounds, the same bound follows by stopping the corresponding exponential supermartingale at zero. A sufficient threshold is

```text
L >= ceil(log(ε - δ) / log(q / (1 - q)))
0 < q < 1/2 and 0 <= δ < ε < 1
```

For illustration, `q = 1/4` and `ε - δ = 10^-9` give `L >= 19` modeled progress units. A production value requires evidence for the lead estimate and conditional step bound. The tick schedule is deterministic and can repeat identities. Committee sampling and slot correlations must enter the bound. A signer threshold gains a finality meaning only under a qualified checkpoint vote rule. Track cumulative risk across accepted checkpoints with a union bound for the planned service lifetime.

## Ethereum acceptance

Advance only from the verifier contract's current trusted checkpoint to a strictly newer authenticated checkpoint meeting the chosen policy. Bind network identity, start and end checkpoints, epoch/tick transitions, and the exact StateRoot proof profile in the public statement. Prove the Settlement record against the state root of the qualifying header. For a withdrawal, also bind the batch, outbox root, recipient, asset, amount and replay identity. Retain a monotonic consumed-message record and qualify reorg and pause behavior before custody use.

R6 is a bridge dependency. Establish the finality premises or adopt an explicit governed checkpoint policy before using it for asset release. Measure Ed25519 verification, complete election witness cost and Ethereum gas for the verified proof separately from Phase 2 Zeno batch costs.
