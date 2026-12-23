# Proposed upgrades, held off `main`

This branch exists to hold work that is deliberately **not** on `main`.

An outside review on 23 December 2026 proposed six upgrades: a USDC slice reader,
bot rules for triage, a deposit check, venue outcome attestations, a chain view in
the console, and two benchmarks. The code for them is real, and it is not on
`main` for two reasons:

1. The Unstop page does not say whether code written before the event may be
   used, and the Round 1 entry says these things will be built in the 24 hours.
   Shipping them before the event would make that statement false.
2. None of it has been reviewed against the engine's own rules, and the triage
   change would alter the tier a ring is given.

The patch itself, `tracex-upgrades.patch`, is held by the team and is not
committed here. Do not merge `main` into this branch and do not deploy it.
