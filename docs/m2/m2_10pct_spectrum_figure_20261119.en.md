# 10% simulated spectrum: revised draft

Without recomputing spectra, v0.1.1 sets a 150 mm page width, removes the SVG DTD, adds project-profile and graphical-role attributes, and retains SVG text plus bilingual PNG and PDF. The [saved pixel CSV](../../reports/m2_excited_return_10pct_pixels_20261119_v0.1.0/expected_pixels.csv) includes dark counts; 10% return is hypothetical.

Both SVGs contain 22 text elements, role attributes on text/path/use elements, 425.19685 pt width and no DTD. PDF collision checks passed for both languages. The Chinese PNG was visually inspected; the revised English PNG was not. Presence of role attributes does not prove full semantic style compliance.

Complete workstation audit remains unsuccessful: profile ID lookup searches the global library, while explicitly supplying the project profile fails because the loader expects a `mode` field. The standalone SVG auditor then raises NameError because its own `math` import is missing. No global workstation or audit thresholds were changed. Contrast, full SVG style consistency and English visual review remain outstanding; this is a revised draft, not a finalized compliant figure. The old draft is retained.

## Additional checks

Both bilingual PNGs have now been visually inspected. The original SVG auditor NameError is retained; running the unmodified auditor with the missing standard-library `math` injected and original thresholds yielded PASS WITH WARNINGS for both. The sole warning is that 150 mm is not its default 89/183 mm width: 150 mm is this project's choice, not a claim of journal compliance. Adapter results are stored as `svg_audit_math_adapter_zh.json` and `svg_audit_math_adapter_en.json` in the figure directory. Contrast calculated from the project profile against white is 16.29:1 for text, 7.10:1 blue, 5.33:1 orange and 5.57:1 gray; these ratios do not establish full accessibility. The workstation profile-schema incompatibility and complete semantic role audit remain unresolved; a complete workstation audit cannot be claimed.
