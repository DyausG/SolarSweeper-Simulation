# Review progress and resumption

Branch `review/simulation-stabilization-ui-overhaul`. Starting GitHub main `7ada8ab76a7aa37429a91c46c2b601295a9cbdff`. The original main ref and locked data were preserved.

## Recovered

- `3320f2a` fixed procedural glare and heavy-dust wet targeting. `7e6032e` corrected state-aware control, scenario scheduling, reply handling, stop evidence and the fleet workload. `e0e86af` separated viewer and perception cameras. `2b7e104` contains the first workbench and its Playwright checks.
- The headless baseline recorded 19/21. The recovered headless review recorded 21/21. The latest completed Python discovery collected 55 tests with 7 native prerequisites skipped. The 15 freshness checks and two historical replay checks passed. Evidence is in `.artifacts/review-evidence/`.
- Draft audits and current-status changes were recovered in the working tree. No remote review branch or draft PR had been published when work resumed. A non-forced push dry run authenticated successfully.
- A browser run exposed intermittent inability to leave E03 even after simulated outputs were inhibited. An independent step trace showed the boot ID advancing every 240 ms because a scheduled firmware hang remained asserted after reboot. This repeatedly invalidated the settling observation. Preserve the fault latch and extend the test beyond multiple watchdog periods.

## Resumed

- Reopened the inherited workbench in Edge, verified Ready, Start and Pause, and captured the interrupted workbench.
- Corrected the recurring watchdog reset. The extended watchdog regression and the headless E03 run pass with one reboot, correct fault attribution and outputs inhibited.
- Rendered three distinct concepts and selected the full-width Scene & Instruments layout. The implementation now has the new viewer, instrument deck, paired inspection feed, inspector and viewport controls.
- The final headless run passed 21/21, the Edge run reached all 21 expected terminal results, and Python passed 49 with seven native cases skipped. The 15 browser freshness checks and two archived replay probes passed. [Evidence and reproduction record](evidence/validation.md)
- Implementation commits added during resumption are `bf98a1a`, `0d4568c`, `a9e6b59` and `82a1e33`. Final reports, before/after images, scenario results and concept studies are in the branch.

## Next action

The branch and draft PR are the review handoff. If execution stops before handoff, resume from this branch and check `.artifacts/review-evidence/handoff-browser/browser-results.json` for all 21 cases and the reconnect and compact-layout checks. Publish the existing review ref and open a draft only if it is still missing.

Review the draft against main and personally run A03 and C03 using the [plain-English launch guide](../../PLAIN_ENGLISH_REVIEW.md). Linux native/ONNX parity and causal native stop evidence still need their own integration run. Mechanical correlation remains a separate future profile. The merge is pending owner review and approval.
