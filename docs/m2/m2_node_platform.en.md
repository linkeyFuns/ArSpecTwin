# Saved direct temperature forwards in the existing platform

2026-10-28 · [中文](m2_node_platform.zh.md)

This change exposes completed direct forwards at Te=2.25, 2.5 and 2.75 eV under two onset policies: six saved cases. Selection reads stored arrays; it performs no cross-section averaging, CR solving, temperature interpolation or fitting.

```mermaid
flowchart LR
    A[2.5 eV completed v0.1.1] --> C[Exact manifest and all source/output hashes]
    B[2.25/2.75 eV completed v0.1.1] --> C
    C --> D[Six read-only views]
    D --> E[Temperature/policy/language selection]
    D --> F[8192 detector pixels and 29 branches]
    D --> G[Parameters/provenance/registered downloads]
    H[Existing unified platform and mechanism/mixing routes] --> E
```

## Launch and display scope

The explicit launcher retains existing configuration, port ownership and session lifecycle. Check ports8770/8771/8772 first; occupied services are neither taken over nor terminated. Replace `<new-session>` with a nonexistent directory; the acceptance session must not be reused.

```powershell
# Project root
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_node_platform reports/m2_archive_compatibility_20261024_v0.1.0 <new-session>
```

The printed hub URL contains a direct-node entry, at relative path `/nodes/2.5/zero_onset/index.en.html`. Temperature selection preserves policy; policy/language selection preserves temperature. All8192 stored pixels are drawn without decimation or peak interpolation. Counts are absolute expectations; each selection has its own vertical scale, which must be read when comparing temperatures.

The view includes density, both beta factors, air-wavelength windows, pixel count, FWHM, exposure, peak, all29 source branches and both saved-report identities. Original composite PNGs are explicitly labeled as multiple cases. Ten registered downloads comprise two manifests, requests, line tables, NPZs and PNGs. Raw cross sections, candidate BSR tables and rate inventories are not download entries.

Conditions remain ne=10¹⁶ m⁻³, beta1s4=0.01, beta1s2=0.1, source640–1200nm, detector650–1100nm,8192pixels, Gaussian FWHM0.1nm and exposure0.1s. The reduced model has15states/139processes/29optical branches and34 upward stepwise channels. This is neither free density/beta adjustment nor unrestricted continuous-Te simulation/inference. Source branches beyond1100nm remain in the line table and are not detector observations.

## Implementation and rejection behavior

- `m2_saved_nodes.py`: two exact completed identities,304 merged source bindings and all40 parent-output hashes; six cases only from successful v0.1.1 versions. Failed v0.1.0 is inadmissible. Returned data is deep-copied.
- `m2_node_assets.py`: existing styles, escaped server-rendered text, bilingual tables and SVG; no new frontend dependency.
- `m2_node_runtime.py`: extends the latest mixing runtime, delegating legacy routes; adds entries on the hub and mixing landing pages. Read-only writes405; invalid Host/Origin/Sec-Fetch-Site403; unknown temperature/policy404; unregistered download or drift409. Unknown temperatures never fall back to a nearby node.
- `serve_m2_node_platform.py`: explicit new launcher without changing frozen workflows or parent bytes.

Provenance verification is not physical approval: source_review_status remains unreviewed. Onset policies are not physical uncertainty bounds. Existing mixing/mechanism/five-temperature capabilities continue through their original routes.

## Verification and limitations

Actual commands, staged results and full-runtime HTTP evidence are recorded in the [validation receipt](../../reports/m2_node_platform_evidence_20261028_v0.1.0/validation.json).

Initial checks identified an explicit CSS export and long lines, now fixed. The first full-runtime script failed during imports because project-root PYTHONPATH was missing; the corrected environment is recorded separately. Self-review also corrected delegation of legacy mixing PUT requests and added an actual HTTP regression. No gate changed.

No new physics, noise, fit or experimental-accuracy claim. Full suite/CI, wheel installation and other platforms were not tested. Browser visual/mobile/accessibility audits were not run; HTTP checks do not establish those. The acceptance session is closed after verification; launch a separate session to view it.

Next: expose the already saved2.5eV holdout query versus neighboring candidates, distinguishing fixed/free brightness with raw SSE and residuals. Reuse scores without scans or new confidence gates. Recommended model: Sol high reasoning; Luna can handle bounded bilingual wording.
