# Validation record

The starting revision was `7ada8ab76a7aa37429a91c46c2b601295a9cbdff`. The verification environment was Windows with Python 3.13.12, Node 24.18.1 and Microsoft Edge 158.0.4370.45 with software WebGL.

| Check | Outcome |
| --- | --- |
| Python scenario runner | Baseline 19/21. Review 21/21. |
| Python discovery | 49 passed, seven skipped. Skips require the external C++ daemon and Linux native setup. The optional MuJoCo offscreen renderer smoke test passed. |
| Browser freshness unit tests | 15 passed. |
| Historical watchdog and superseded-session probes | Two passed. |
| Edge operator flows | 21 scenario selections via the toolbar. Twelve expected completions, eight expected faults and one expected emergency stop. The one browser network error was an intended HTTP 409 controller refusal. Zero uncaught errors or unexpected error responses. |
| Lifecycle and control checks | Reset and switch, repeated execution, concurrent starts, rejected stale-world requests, allowed and blocked operation states, eight fault controls, stop from pause, evidence expiry and reconnection. |
| Visual checks | 1440 × 965, 1024 × 768 and 430 × 900. The final framing shows the complete EC01 assembly. The compact instrument deck wraps and remains readable with vertical scrolling. Browser checks covered keyboard navigation inside the viewport, focus return from popovers, view selections and the camera pairing. Five sampled foreground/surface pairs measured 5.33:1 to 13.84:1 contrast. |
| Provenance and docs | All 100 locked EC01 checksums passed. Locked paths, CAD and historical verification paths have a clean Git diff. All 462 local Markdown links passed. The historical import verifier produced the same `export_cad.py` hash mismatch in the starting archive and on the review branch. |

The new regression assertions failed against the archived implementation in four places. For heavy dust, the wet zone mask was `7` and should have been `2`. For glare, the mask was `7` and should have been `0`. With the motion reply dropped, the daemon was still in `DRY_CLEANING` where controlled inhibition was expected. With the watchdog checked across several periods, the boot ID reached `10` where `2` was expected. Those assertions pass on the review branch.

The last browser run delivered 2.29 mL exclusively to Zone B in A03 and 0.53 mL before leak shutdown in D02. E03 latched `WATCHDOG_RESET` and the next scenario loaded. F01 replayed 120 cached measurements. F03 produced 2,500 validated packets from 50 virtual nodes in its five-second sampling window. Each fleet node settled after shutdown.

[Baseline browser observations](baseline-browser.json) · [Final headless JSON](headless-results.json) · [Final browser JSON](browser-results.json) · [All scenarios in one table](scenario-comparison.csv) · [Screenshots](../screenshots/README.md)

Baseline browser observations end after the original time budget. The last sampled phase of a long case may precede its terminal condition. The review browser run required the expected terminal condition and reset eligibility for every case. Its polling traces are sampled, so a fast transition can appear in the event list between samples.
