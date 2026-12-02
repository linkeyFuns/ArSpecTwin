# Instrument configuration and external calibration inputs

`generic_silicon_oes_v1.yaml` is a broad OES simulation assumption, not a measured calibration.
Do not copy its electronics or response values into an experimental snapshot.

## Detector electronics snapshot

Create this YAML only after preserving the exact calibration/certificate/export source. Every
numeric field must come from that source or a separately documented derivation; this repository
does not supply defaults.

```yaml
schema_version: "1.0.0"
snapshot_id: <unique detector-electronics snapshot ID>
review_status: <pending|approved|rejected>
reviewer: <identified reviewer or null>
reviewed_at: <ISO-8601 timestamp with timezone or null>
source_name: <certificate, calibration export, or derivation name>
source_version: <source version>
access_date: <YYYY-MM-DD>
source_sha256: <64 lowercase hexadecimal characters for the exact source file>
license_status: <reviewed|restricted|unknown>
applicability_statement: <asset, settings, date range, and limitations>
conversion_counts_m2_sr_per_joule: <reviewed positive value>
conversion_relative_standard_uncertainty: <reviewed non-negative value>
dark_rate_counts_s: <reviewed non-negative value>
read_noise_std_counts: <reviewed non-negative value>
full_well_counts: <reviewed positive value>
adc_bits: <integer from 1 to 32>
nonlinearity_curvature: <reviewed value strictly between -1 and 1>
```

Validate the completed snapshot against its exact source:

```powershell
.venv\Scripts\arspec instrument validate-electronics <snapshot.yaml> <source-file>
```

## Experimental instrument compile policy

The compiler config binds one exact completed electronics snapshot:

```yaml
schema_version: "1.0.0"
compilation_id: <unique compilation ID>
review_status: <policy review status>
electronics_snapshot_sha256: <64 lowercase hex for the snapshot YAML>
pixel_edge_method: center_midpoint_linear_endpoint
require_scientific_approval: true
```

The public `compile_calibrated_instrument_context` API combines this policy, the source-validated
electronics snapshot, and one prepared observation. It performs no fit and no calibration
extrapolation. Development contexts can set `require_scientific_approval: false`, but the resulting
context still records `approved_for_scientific_use: false`.
