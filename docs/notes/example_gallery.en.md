# Representative spectrum examples: use and verification

[中文](example_gallery.zh.md) · [English gallery](../../reports/m2_example_gallery_20261028_v0.1.0/index.en.html) · [Chinese gallery](../../reports/m2_example_gallery_20261028_v0.1.0/index.zh.html)

The gallery brings completed temperature, density and resonance-escape-factor contrasts into one view. Selection changes saved arrays only: no CR, rate averaging, new spectrum forward or full-platform startup.

## Cases and reference

Each onset policy has six cases, twelve total. Every case is compared with the **same-policy Te2.5eV,ne1e16m⁻³,beta1s4=.01,beta1s2=.1** reference.

| Key | Sole change from reference | Purpose |
|---|---|---|
| base | None | Reference and units |
| te_low | Te2.25eV | Brightness and shape changes on cooling |
| te_high | Te2.75eV | Brightness and shape changes on heating |
| ne_x2 | ne2e16m⁻³ | Distinguish dominant brightness change from smaller shape change |
| beta4_x2 | beta1s4=.02 | Conditional1s4 resonance-return response |
| beta2_x2 | beta1s2=.2 | Weaker conditional1s2 response |

`zero_onset` and `clipped_table` retain their original threshold treatments. Policy selection also selects its corresponding reference. Finite contrasts are not local derivatives and do not establish unique parameter recovery.

The instrument remains650–1100nm in air,8192pixels,0.1s. Two plots show expected counts and dark-subtracted, sum-normalized shape. Select the full interval or745–825nm. Every pixel inside the interval is plotted, without peak extraction or downsampling.

## Metrics

For candidate counts c, reference q and known dark d=.2×.1=.02counts/pixel, retain the original floating-point value without rounding:

- Total-signal ratio: Σ(c−d)/Σ(q−d).
- Normalized-shape relative L2: independently divide(c−d) and(q−d) by their sums, take the L2 norm of their difference, then divide by the reference normalized-spectrum norm. The page multiplies by100 for percent.

Normalization removes total-signal scale to expose relative shape. It is not a confidence interval, noise-significance test or measured-accuracy assessment. CSV preserves original floating-point metrics; text display uses formatted significant digits.

## Files and use

[Export directory](../../reports/m2_example_gallery_20261028_v0.1.0). Keep the folder intact for language and CSV links.

| File | Contents |
|---|---|
| index.zh.html / index.en.html | Interactive pages with embedded data, script and styles |
| cases.json | Shared8192-point axis,12 full count arrays,coordinates,metrics,29 branches and provenance |
| case-summary.csv | Twelve coordinate/metric rows |
| case-lines.csv | 348 line-integral rows |
| examples.manifest.json | Completed status,402 source bindings,five output hashes,zero new physical calculations |

“Download selected request” emits JSON accepted by the existing single-condition CLI. “Download selected pixels” includes its coordinates,8192 counts,axis and provenance. Viewing saved examples does not require rerunning requests. For a genuinely new condition, use the [existing calculation entry](configured_startup.en.md).

No external libraries or fetch-based data loading are used. The built-in browser permits HTTP/HTTPS only; direct `file://` opening was rejected by its URL policy and remains unverified. Browser interactions were checked through a temporary loopback preview that served only five generated artifacts, with no directory browsing, arbitrary-file route or calculation endpoint. That preview was closed after acceptance.

To export again to a **fresh** directory, run from the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.export_m2_example_gallery reports/example_gallery_NEW
```

Existing outputs are not overwritten; source identities and checks are retained.

## Evidence and limits

[Evidence directory](../../reports/m2_example_gallery_evidence_20261028_v0.1.0) records:

- 28 focused tests passed in the final run; three-file Ruff/format and two-implementation mypy passed.
- All98,304 count values and348 line radiances match source NPZ arrays elementwise; the shared axis matches. Six control metrics equal the original reports exactly.
- Browser selection covered all twelve cases,8192 points per full-range curve,1457 per zoom curve,and Chinese/English navigation. No console errors were observed.
- Actual request/pixel downloads were checked: the original coordinate validator accepts the request, and all8192 counts and wavelengths equal the exported case.
- 64 historical file identities are unchanged; zero new averaging,CR or spectrum forwards. No runtime/old-launcher changes,quality gates or commit/push.

The full three-service startup was not repeated. Full suite,CI and installed-wheel checks were not run. HTTP preview success is not reported as direct `file://` success.
