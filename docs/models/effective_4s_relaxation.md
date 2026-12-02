# Effective 4s relaxation input

The closed 15-state Ar I model needs one aggregate first-order return rate from each 4s state to
the ground reservoir. ArSpecTwin deliberately does not ship default values: the effective rate
depends on pressure, gas composition, geometry, diffusion, wall interaction, and quenching data.

Each YAML snapshot must record a source name and version, access date, source-content SHA-256,
rights status, applicability statement, and exactly four positive rates in s-1. The following is a
field guide, not valid data and not a runnable configuration:

```yaml
schema_version: 1.0.0
snapshot_id: <unique snapshot ID>
review_status: <review state>
source_name: <measurement, literature model, or declared assumption>
source_version: <version>
access_date: <YYYY-MM-DD>
source_sha256: <64 lowercase hexadecimal characters>
redistribution_allowed: false
applicability: <pressure, composition, temperature, geometry, and boundary assumptions>
rates:
  - process_id: <stable process ID>
    from_state: <one 4s state ID>
    to_state: ar-i-ground
    rate_s: <positive first-order rate in s-1>
    mechanism: effective_first_order
    source_reference: <exact source location or derivation>
```

Run `arspec model validate-relaxation <snapshot.yaml> <topology.yaml> <source-or-derivation-file>`
before simulation. The command verifies both topology coverage and the source-content hash. The M2
result records the relaxation snapshot ID. Setting the existing
`effective_4s_to_ground` process override to false provides the required ablation path; for the
four independent 4s sinks this normally makes the closed steady system underdetermined, which is
reported as a rank failure.

Before a rate snapshot exists, generate and validate the no-values evidence request:

```powershell
arspec model prepare-relaxation-request <request.yaml> <topology.yaml> <atomic.yaml> <new_bundle>
arspec model validate-relaxation-request <bundle>
```

The current request and missing-evidence audit are documented in
`reports/m11_ar_i_4s_relaxation_evidence_request_v0.1.0/INSPECTION.md`. The request is not a
relaxation snapshot and cannot be substituted for one.
