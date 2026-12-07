# Configured noninteger-temperature web forward

[中文](configured_web.zh.md)

This entry exposes the existing single-condition forward through the local research hub. Select temperature, electron density, two resonance escape factors and onset policy, then explicitly submit. The page shows job status, submitted coordinates, diagnostics, spectrum and eleven registered downloads. Viewing a page never starts a calculation; failed jobs remain recorded without automatic retries.

## Run

Run from the project root in PowerShell. The session path must not exist. The original Research-Demo launcher still serves saved results; use this new module for configured calculations.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_configured reports/m2_archive_compatibility_20261024_v0.1.0 reports/configured_session_NEW
```

Open `/configured/index.en.html` on the hub; Chinese is `/configured/index.zh.html`. The hub defaults to port8770; use its actual startup state. Existing pages retain their paths.

| Input | Existing domain |
|---|---|
| Te | Exact saved2.25,2.5,2.75eV rates; no temperature interpolation |
| ne | 1e15–1e17m⁻³ |
| beta1s4,beta1s2 | 0–1, externally prescribed |
| Onset | zero_onset / clipped_table |

The fixed generic instrument covers650–1100nm with8192pixels and0.1s exposure. Curves are deterministic expected counts. Each submitted condition calls the existing `run_m2_noninteger_node` for139-process CR and instrument forward, without fresh cross-section averaging. This reduced conditional model establishes neither unique parameter recovery nor measured accuracy.

## Implementation and provenance

`m2_configured_jobs.py` defines the distinct request/manifest contract and reuses the old queue lifecycle, catalog, single-worker and allowlisted downloads. `m2_configured_runtime.py` delegates only the new namespace through existing local Host/Origin/capability, busy/stop and bounded-JSON checks. The old integer-temperature API remains with its parent handler. Requests, result identities and source bindings are checked before display/download. The new runtime extends the saved-result platform and reuses its admitted nodes; no new physical solver is introduced.

Session records live under `configured-jobs/job-*/`: `config.json`, `job.state.json`, `run.log`, and `result/`. Importing job catalogs after restart is not implemented; persisted files do not imply automatic catalog recovery.

## Evidence and limits

29 focused tests passed in25.29s, including fixture queue behavior, real loopback HTTP and existing M2 route regression. Five-file Ruff and four-implementation mypy passed. The real queue admitted308 source bindings. HTTP submitted Te2.5,ne2e16,beta(0.02,0.1),zero_onset: all nine core arrays equal the prior PN condition element for element; eleven downloads are byte-identical;45 old source/input identities are unchanged. Peak1588.7738993067 counts/pixel.

The acceptance service uses the actual new handler and scientific queue, without starting the complete inherited three-service platform. Complete new-runtime startup, full suite,CI and installed wheel remain unverified; the old launcher was not updated. Browser observations are recorded in [evidence](../../reports/m2_configured_web_evidence_20261028_v0.1.0/browser.json). The acceptance service is closed after use. No quality gates or commit/push introduced.

Additional browser calculation: the English form submitted Te2.25,ne2e16,beta(0.02,0.1),clipped_table, completed and displayed peak656.5949760504;139 processes and11 download links. Two conditions total:2CR/2forwards/zero new averages.
