# Experiment Reliability portfolio summary

I built a Python, FastAPI and React workbench to examine how randomized experiments behave when conversions are rare. The analysis distinguishes a weighted average-effect question from the stronger claim that assignment changes no individual outcome. The API communicates unsupported and degenerate results directly to client applications.

In a 48,000-trial confirmation study, the Wald test exceeded the nominal 5% level by the pointwise Wilson criterion in 8 of 20 null settings. In one blocked scenario with 1,200 participants, the rejection rate reached 10.95% (95% Monte Carlo interval 9.66% to 12.39%). The subsequent study compared finite-sample bounds and an exploratory restricted bootstrap. The universal sparse weighted weak-null calibration problem remains unresolved. The bootstrap is not a production correction.

## Resume bullets

- Evaluated multi-arm inference across 48,000 confirmation trials in 24 settings, identifying excess Wald rejection in 8 of 20 null settings at nominal 5%.
- Verified exact conditional randomization probabilities and tie counts for five small experiments under two allocation designs, then compared label and count samplers at 399, 999 and 9,999 draws.
- Added machine-readable inference safeguards across FastAPI and React, expanded the passing Python suite from 202 to 225 tests, and verified the frontend production build.

[Confirmation evidence](../reports/rare_event_final_audit.md) and [hardening results](../reports/rare_event_hardening.md) describe synthetic experiments. These metrics do not measure business impact or deployed service performance.
