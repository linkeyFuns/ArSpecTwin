# Configured-spectrum platform: full startup and use

[中文](configured_startup.zh.md) · [Parameter and calculation contract](configured_web.en.md)

This is the complete platform entry for configured noninteger-temperature web forwards. It runs the existing hub, simulation and prediction services and retains saved spectra, mechanisms, mixing, rankings and residual pages. Calculations reuse the existing single-condition CR/instrument forward; no physical model or rate interpolation is added.

## Start

From PowerShell at the project root, inspect the plan, then start:

```powershell
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
.\Start-ArSpecTwin-Configured.ps1
```

`-CheckOnly` prints a plan without creating a session, starting services or calculating spectra. Normal startup creates a fresh `reports/configured_session_timestamp_random/`. Use `-SessionDirectory` for a different, nonexistent path. Absolute script invocation also works from another working directory; quote paths containing spaces.

Historical source verification may take several minutes. Wait for the platform URL; the default hub is `http://127.0.0.1:8770/`, subject to the printed address. The home page contains bilingual configured-spectrum links. Direct paths are:

- Chinese: `/configured/index.zh.html`
- English: `/configured/index.en.html`
- Saved reference and comparisons: `/nodes/2.5/zero_onset/index.en.html`
- Existing integer-temperature simulation: `/m2/index.en.html`

Startup does not open a browser, install dependencies or calculate spectra. An occupied port leaves a failed session for diagnosis; do not kill unknown processes or take over another service.

## Calculate and stop

Select Te2.25,2.5 or2.75eV; set ne, beta1s4, beta1s2 and onset policy. Existing bounds remain ne1e15–1e17m⁻³ and beta0–1. See the [calculation guide](configured_web.en.md) for fixed instrument/model details.

Results show submitted coordinates, diagnostics, configured/reference spectra and eleven registered downloads. CSV and NPZ preserve line strengths, populations, matrices and spectra. Failed jobs retain state/logs without automatic retry.

Configured and legacy simulations exclude concurrent work. While work is active, another calculation and session stop are refused. Once idle, use the hub session stop control. Terminal Ctrl+C retains the original behavior. Only owned services close. Session files persist, but automatic catalog import after restart is not implemented.

## Integration repair

An isolated page test does not establish compatibility with the composed platform. W4 found that the new handler's `m2_allowed` shadowed legacy token validation: valid legacy catalog tokens returned403. Its `m2_reply` also hid the saved-page comparison/residual response wrappers.

`m2_configured_integration.py` chooses validation/reply ownership using the original request namespace, captured before route rewriting. Token domains stay isolated and legacy response wrappers remain active. `serve_m2_configured_integrated` uses this repair; services, queues and solvers remain shared. W1–W3 files and old launchers are preserved. Use the new script on this page for the repaired complete platform. The older `serve_m2_configured` and its guide remain historical version records.

## Evidence

[W4 evidence directory](../../reports/m2_configured_startup_evidence_20261028_v0.1.0).

- `tests.first.xml` preserves two first-round failures: stop assertions ran after a POST response was written but before the request handler released its lock, correctly triggering the active-POST guard. The test now waits for that lock before checking active-work rejection; production locks and error expectations were not weakened.
- Initial token-shadow reproduction: one failed, one passed. Nine composed-handler tests passed after the repair.
- `runtime.json` records complete-platform startup time, pages, rejections, actual calculation, downloads and owned shutdown.
- `tests.final.xml` records actual PowerShell preflight/failure behavior and old-launcher regression; `validation.json` records static checks and limits.

Complete-platform acceptance does not establish full-suite, CI, installed-wheel or interactive Ctrl+C coverage. No quality or physical-precision gate is introduced.

Final observations:45 tests passed in49.60s; four-file Ruff/format,two-implementation mypy and PowerShell syntax passed. Complete runtime started in263.07s with1732 sources;13 pages/assets,nine rejections and11 byte-identical downloads passed. Actual Te2.75,ne1.5e16,beta(0.015,0.1),clipped_table:oneCR/one forward,peak1841.2997235434. HTTP stop succeeded,no live threads,57 historical files unchanged. Total acceptance duration856.36s includes a240s browser window and a controlled busy hold; it is not a single-forward performance measurement. Browser home,entry and completed-job list confirmed; the result click met scheduled service closure,so complete browser result display remains unconfirmed. Normal long-running PowerShell child launch and interactive Ctrl+C remain unverified; preflight and complete Python runtime were tested separately.
