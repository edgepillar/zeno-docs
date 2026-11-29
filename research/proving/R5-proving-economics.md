# R5 — Who pays for proving?

**Status** Draft cost and incentive model. Cost observations pending.

**Spec** [Phase 2 §5 and §6](../../phase-2/SPEC.md#5-research-items)

## Findings

Phase 1 funds the settled reward from deployment and storage fees, with 30% burned and 70% credited. An ordinary call has an authorized L2 gas budget and pays its L1 account-block plasma. These are separate ledgers. A prover who serves a busy call-only domain needs a revenue source that scales with the work. [Phase 1 fee settlement](../../phase-1/SPEC.md#224-fee-settlement)

## Batch cost and payment

Measure native execution and witness preparation, proof generation and wrapping, DA delivery, L1 submission, retry work, and capacity reserved for fallback. Use one accounting currency at a dated exchange rate for comparisons. Record fused QSR as resource collateral with an opportunity cost. Separately measure the cost and latency of any PoW contribution. Report median and tail cost per accepted batch and per input under light and saturated load, including wasted work when different provers attempt the same cursor.

For a batch with total cost `C`, existing operator revenue `R` and metered service units `G > 0`, break-even additional retained revenue per unit is `max(0, C - R) / G`. If only 70% of the new fee is retained, divide by `0.70` as well. Include fixed work for deployment and the cost of admitted inputs that fail execution. A fee based on successful contracts alone would skip work performed on failures.

| Option | Conditions to test |
| --- | --- |
| Service charge on calls | Bind collection and refunds to authenticated inputs. Check low-value calls and failures against measured proving costs. |
| Surcharge on deployment and storage | Test recurring call-heavy domains whose developers rarely deploy or buy storage. |
| Domain subsidy or prover marketplace | Price capacity and availability during bursts. Specify who can fund fallback and who receives the batch reward. |

## Permissionless fallback

For the R1 2,948-byte sizing case, `221,464` plasma is the data-derived requirement before a verification surcharge. That is 2.34× the legacy PoW-only maximum. Full fusion at the legacy conversion requires 106 QSR under the nominal assumptions in R1. Dynamic plasma policy and available account plasma affect actual inclusion. Measure submission access explicitly for fallback accounts and for the smaller envelope options. [R1 submission sizing](R1-zkvm-selection.md#submission-sizing)

Bind the eligible submitter and reward destination to the verified claim. The Phase 1 fee path credits an executor pillar. S3 needs an explicit policy for a valid non-pillar submission, including reward attribution and conservation when a third party funds inclusion. The fee model should cover enough independently usable prover and submission capacity to keep S3 practical.

R2 guest and wrap results plus real admission cost determine the per-batch decision. Phase 3 in-memory SMT timings inform the work mix. Run the same batch distribution through the local and marketplace lanes before setting a token price or funding model.
