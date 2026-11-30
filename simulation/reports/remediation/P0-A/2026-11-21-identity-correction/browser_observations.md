# Boot and session validation in the live browser

21 November 2026. The in-app browser loaded the dashboard from a disposable loopback simulator running SCN-A01. The review server used the production dashboard and state payload. A review-only switch let it resend a saved response without changing its revision or identities.

| Browser step | Visible result |
|---|---|
| Start and E-STOP in the first controller session | `Stop: outputs off confirmed by serial · Model settling: quiet for 100 ms (synthetic)` |
| Inject `Pico Hang (WD)` from the dashboard | `Stop: requested / UNCONFIRMED · Model settling: unknown` |
| Reset the simulator and start a replacement session | `Stop: not requested · Model settling: not yet established (synthetic)` |
| Serve the saved affirmative response from the superseded session repeatedly | `Stop: stale · Model settling: stale`. The fixture logged replay of world 1, publication 74. |
| Restore live responses from the replacement session | `Stop: outputs off confirmed by serial · Model settling: quiet for 100 ms (synthetic)` |

All five visible transitions passed. The exact deadline and response ordering were tested with a controlled clock. The browser tab and test server were closed and the disposable copy removed. The server reported connection-aborted writes during shutdown after the browser closed.
