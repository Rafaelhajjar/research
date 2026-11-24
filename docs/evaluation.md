# Choosing the evaluator

The shared runner enforces bookkeeping, artifact confinement, and bounded execution.
Each project must supply its substantive evaluator before enabling execution.

## Mathematics

For formal proofs, run a pinned prover against the exact assigned statement and audit
assumptions and definitions. Compilation of some theorem is not enough. For numerical
work, use known reference cases, residuals, error bounds or convergence checks where
applicable; finite cases and floating-point agreement do not prove general statements.

## Machine learning

Freeze data versions, split rules, preprocessing boundaries, primary metrics, baseline
implementations, and comparison budgets. Develop on training/validation data. Keep the
final test set outside the iterative worker loop, ideally under separate access control.
Choose seeds, repeat counts, and uncertainty analysis for the actual experimental unit;
rows from the same participant are not independent participants. Save predictions,
not just a reported aggregate score. Verify both improvements and negative outcomes.

## Science

Distinguish evidence from simulations, observational datasets, and interventions.
Check units, provenance, calibration, conservation or consistency laws, relevant
reference cases, measurement error, and competing explanations. Do not claim causality
from an unsupported comparison. Physical experiments need real instruments or a human
handoff; software completion is not evidence that a measurement occurred.

## Limits of this starter

The default execution policy is disabled and no domain evaluator is selected. The demo
checks an approximation to sqrt(2), not a formal proof or novel scientific finding.
Python evaluators run as ordinary local programs, not a hardened security boundary.
Codex workspace isolation is not a substitute for containers or separate credentials
when workers should not read sensitive datasets. An independent evaluator can still
contain a scientific bug; review it and validate it against known failures.
