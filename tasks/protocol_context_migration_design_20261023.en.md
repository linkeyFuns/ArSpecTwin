# Versioned Migration Design for Frozen Protocol and Physical Context

Date: 2026-10-23. Status: design draft, not implemented. Split from item 3 of the engineering remediation plan; the original research plan, frozen artifacts, and rejection behavior remain unchanged.
[中文](protocol_context_migration_design_20261023.md) · [Engineering remediation plan](engineering_audit_20261023.en.md)

## 1. Decision summary

The current evidence cannot fully reconstruct either the old protocol identity or the old physical-context identity. Therefore, do not patch old files, re-sign old hashes, or weaken exact `source_context_id` equality into a warning. Matching current source-record hashes is not proof of the historical identity.

Separate follow-up into two versioned objects:

1. **Protocol replay sidecar**: records old protocol bytes, its declared hash, source-check results, and a new-version replay relationship. It never replaces `protocol.json` or `protocol.sha256`.
2. **Physical context v2 identity**: recomputed from the four bound source roles under an explicit versioned canonicalization rule. Keep the old context ID as a historical reference; do not claim automatic equivalence.

This is a migration/compatibility plan, not a scientific validation or retrospective repair of existing results.

## 2. Evidence baseline and unresolved questions

| Area | Current evidence | Conclusion / limit |
|---|---|---|
| Frozen protocol bytes | Actual SHA256 `d0a946cf…45a0b5cd`; sidecar declares `dd28c282…00d2cd2` | Mismatch; do not re-sign the old sidecar |
| Protocol source records | All 15 current files match their bound hashes | Supports current source-byte identity only, not historical protocol bytes or complete semantics |
| Current-object serialization | Compact JSON + LF reproduces current file; freezer uses indent=2, reconstructed SHA is `c4ce49f5…d1ba3f5` | Neither reconstruction matches the declared sidecar value; cause unresolved |
| Semantic validation | Blocked first by outer protocol hash; direct comparison stops in frozen pixel-ridge report validation | Cannot infer semantic agreement/disagreement |
| Historical protocol copy | No other `protocol.json` found under `reports/` | Historical bytes are currently unavailable |
| Old physical context | Three manifests store `sha256:d9370074…03814af`; four bound source hashes agree across manifests | Current recomputation yields `sha256:72a01a38…8515b5d8`; cause unresolved; old exact-match rejection remains valid |
| Retained implementation snapshots | Current source, wheel-source-v2, installed-prefix-v2..v5 contain six identical `m1_instrument.py` hashes, equal to the old manifest implementation binding | No retained version reproduces the old ID; an earlier missing implementation or later input correction cannot be ruled out |

Full paths, hashes, and command evidence are in steps 171–173 of the [engineering environment report](../docs/notes/engineering_environment_20261023.en.md) and the execution receipt. Hashes above are abbreviated for readability; the machine receipt retains full values.

## 3. Goals and non-goals

**Goal:** establish traceable identities for new protocol/batch versions without mutating frozen parents, and treat compatibility replay and cross-batch physical comparability as separate acceptance questions.

**Non-goals:** recover unavailable historical bytes; guess the old context algorithm; recompute and overwrite old research outputs; auto-merge identities; change the scientific model, sources, frozen validators, quality gates, or research-plan T4/T5.

## 4. Proposed artifacts and identity structure

```text
legacy frozen artifacts (read-only)
  protocol.json + protocol.sha256
  legacy manifests + source_context_id
             │ parent-byte and manifest hashes
             ▼
new, separate migration sidecars (create-new; never overwrite parent)
  protocol-replay-v2.json       context-identity-v2.json
  ├─ actual + declared hashes  ├─ canonicalization/schema version
  ├─ source-record results     ├─ four role→source SHA256 pairs
  ├─ adapter source SHA256     ├─ new context-v2 ID
  └─ replay outputs/hashes     └─ legacy ID + relation status
```

Sidecar names/fields are an implementation-interface draft, not an existing format or a newly adopted quality gate. Create outputs in a new, separate directory; refuse an existing destination.

### 4.1 Minimum fields for `protocol-replay-v2`

- `schema_version`, tool/adapter identifier, and adapter source SHA256.
- Parent protocol identifier, actual-byte SHA256, and old sidecar-declared SHA256; preserve both values verbatim.
- Per-source-record results: role/path, protocol-declared SHA, current actual SHA, existence and match status.
- Semantic replay canonicalization version, input manifest/report parent hashes, output inventory and per-file SHA256.
- `legacy_status: unresolved_hash_mismatch`; never `validated` unless the existing frozen validator succeeds on the original or an approved isolated copy under its original semantics.
- `replay_status` distinguishes `blocked`, `replayed`, and `rejected`; replay success does not clear the legacy protocol status.

### 4.2 `context-identity-v2` rules

- List exactly and in order four roles: `source_demo_manifest`, `atomic_snapshot`, `line_selection`, `preview_config`, with relative source identifiers and actual SHA256 values.
- Specify canonical JSON encoding, character encoding, ordering, null/missing-field behavior, digest algorithm, and schema/version prefix. Do not depend on Python dict insertion order or hidden defaults.
- Derive the new ID from a version prefix and the four role/hash pairs. Proposed display: `sha256:<digest>` plus a separate `identity_schema: context-v2`; finalize the field layout before implementation so the digest cannot lose its algorithm version.
- Record `legacy_context_id` and `legacy_relation: not_proven`. Only a trusted creation-time snapshot that can independently reproduce the old ID could support a later equivalence review; current evidence is insufficient, so preserve the unproven status by default.
- Preserve exact identity protection in `compare_prior_designs`. Only the same context-v2 identity may proceed to existing cross-batch checks; legacy/v2 mixtures, different IDs, or missing fields continue to reject. No warning-only downgrade.

## 5. Incremental implementation plan and acceptance

| Slice | Work | Observable acceptance | Stop condition |
|---|---|---|---|
| M0 Design freeze | Confirm sidecar schema/path, parent hashes, state enum and context-v2 canonical form | Document field table maps one-to-one to JSON Schema/type model; legacy input/output unchanged | If old-file semantics or quality gates must change, present a draft and wait for user confirmation |
| M1 Read-only parser | Add parsing of old identities and sidecar-schema validation; do not alter the old validator | Preserve differing actual/declared hashes; reject unknown fields/missing roles/bad hashes; parent bytes unchanged | Stop any attempt to “fix” old hashes without a trusted source copy |
| M2 Context-v2 calculation | Implement version-prefixed canonical fingerprint and unit tests | Key/field reordering is stable; any role/source hash/schema change changes ID or is rejected; old ID unchanged | Do not infer legacy equivalence from v2 equality |
| M3 Separate replay sidecar | Use the corrected v2 report-order adapter; call frozen validators in a temporary mirror and write a new directory | Parent manifest/report/source/renderer/numeric tampering is rejected under frozen rules; sidecar binds all inputs and outputs | If any frozen consumer fails for a reason beyond ordering, mark `blocked` and investigate; do not bypass validator |
| M4 New-batch integration | Create versioned batches using context-v2; keep legacy batches read-only | Only exact matching v2 identities proceed; legacy-v2/different v2 inputs explicitly reject; test both accept and reject cases | Historical mapping requires creation-time input snapshot or human-reviewed mapping; without it, do not merge |
| M5 Review and delivery | Five-axis code review, focused tests, bilingual docs and machine receipt | Record command/cwd/exit code, parent hashes before/after, scope; no parent rewrite and no automatic commit/push | Report whole-suite, cross-platform and full-tree testing separately; unrun is not pass |

Target about 2–5 implementation/test files per slice, refined after review. This is a work breakdown, not a time estimate. The M0 document field contract is complete; machine schema/type models and M1–M5 are not implemented.

## 6. Draft verification matrix

| Scenario | Expected |
|---|---|
| Actual old protocol SHA differs from declared SHA | Preserve both; old state unresolved; re-signing cannot make validation pass |
| All 15 current source hashes match | Report current-source match only; do not upgrade overall protocol status |
| Any v2 sidecar parent protocol/manifest byte changes | Sidecar validation fails |
| v2 report key order changes without semantic data changes | Explicit v2 adapter renders stably; frozen parent stays unchanged |
| Numeric/source/renderer/output tampering | Reject; recomputing output hashes alone cannot legitimize changed inputs |
| context-v2 role order or JSON key order changes | ID stable after canonicalization |
| Any role hash, role set, or schema changes | ID changes or parsing rejects |
| Legacy ID differs from current recomputation | `not_proven`; cross-batch comparison rejects |
| Two new batches have the same exact context-v2 ID and parameter conditions | Proceed through existing exact-match checks; this is not a claim of IID independence |

These are design-level observable behaviors. They must become tests before implementation is claimed complete; this does not alter project quality gates.

## 7. Risks, rollback, and open decisions

- **False identity merge:** distinct physical conditions could be grouped. Mitigation: default `not_proven`, retain the exact guard, and disallow old/new mixed comparison.
- **Unavailable history:** if original protocol bytes and context creation-time inputs remain unavailable, those legacy identities stay unreproducible. Rollback means stop migration, not change parent files.
- **Sidecar self-attestation:** a sidecar is not a trust root. Validate parent hashes, implementation source hash, each source, and frozen validator results. Rehashing outputs does not prove valid inputs.
- **Scope confusion:** migration could be mistaken for relaxed scientific acceptance. It only establishes new identities and isolated replay; it does not approve merging data or physical equivalence.

No new quality gate is proposed in this slice. If implementation requires a quality-gate change, a separate draft will be presented for confirmation first. Recommended engineering direction: under new v2 identities, read-only/unproven legacy status, and continued exact rejection, convert the M0 text contract into machine schema/reference tests before the M1 read-only parser.

## 8. Execution boundary for this slice

This slice creates only the bilingual design and synchronizes project status/logs. No tests were run, no sidecar was generated, and no source, protocol, manifest, context ID, T4/T5, or quality gate was changed. No commit or push.

## 9. M0: Field contract and context-v2 specification

This section freezes an **implementation-interface draft**. It adds no project quality gate; M1 will enforce these format rules through schema validation. Field names use snake_case, consistent with project JSON artifacts. Use JSON Schema Draft 2020-12, `additionalProperties: false`, and enabled format checks. Enum values use lowercase snake_case. Errors expose stable machine codes, not user-facing prose as a contract.

### 9.1 Protocol replay sidecar `arspectwin.protocol-replay/2.0.0`

Required top-level fields:

| Field | Type/constraint | Meaning |
|---|---|---|
| `schema` | Constant `arspectwin.protocol-replay/2.0.0` | Sidecar format identity |
| `parent_protocol` | Object | `path`, `actual_sha256`, `declared_sha256`; path is relative to the project root; SHA is `sha256:` plus 64 lowercase hexadecimal characters |
| `legacy_status` | Constant `unresolved_hash_mismatch` or `unresolved_semantics` | Legacy evaluation, never overridden by replay state |
| `source_records` | Non-empty object array | Each has `role`, `path`, `declared_sha256`, `actual_sha256` (null if missing), `status`; status is `matched`/`missing`/`mismatched`, role unique |
| `replay` | Object | `state`=`blocked`/`passed`/`failed`, `adapter` object (`id` and source `sha256`), `inputs` and `outputs` arrays; each input/output has a project-root-relative `path` and actual `sha256` |
| `created_utc` | RFC 3339 UTC date-time ending in `Z` | Creation metadata, excluded from every content-identity digest |

Constraints: reject unknown fields at all levels; a missing file requires null `actual_sha256` and `missing` status; bind each source record's role/path/SHA to the parent's `source_records`, with unique roles. All paths are project-root-relative, not absolute, and cannot contain `..`; at runtime, resolved targets must not escape the project root through symlinks. Input/output paths cannot repeat. Outputs cannot overwrite any parent. Preserve differing parent actual/declared hashes verbatim. `legacy_status` only allows unresolved values, never `validated`. `replay.state=passed` means only that the isolated v2 replay passed; it does not validate the old protocol or scientific content. If the frozen validator does not pass under its original rules due to legacy hash/report semantics, use `blocked` or `failed`, never skip it and report `passed`.

Illustrative only (hashes are placeholders, not actual values):

```json
{
  "schema": "arspectwin.protocol-replay/2.0.0",
  "parent_protocol": {
    "path": "reports/legacy/protocol.json",
    "actual_sha256": "sha256:<64-lowercase-hex>",
    "declared_sha256": "sha256:<64-lowercase-hex>"
  },
  "legacy_status": "unresolved_hash_mismatch",
  "source_records": [
    {
      "role": "example_source",
      "path": "../sources/example.dat",
      "declared_sha256": "sha256:<64-lowercase-hex>",
      "actual_sha256": "sha256:<64-lowercase-hex>",
      "status": "matched"
    }
  ],
  "replay": {
    "state": "blocked",
    "adapter": {"id": "protocol-replay-v2", "sha256": "sha256:<64-lowercase-hex>"},
    "inputs": [],
    "outputs": []
  },
  "created_utc": "2026-10-23T00:00:00Z"
}
```

### 9.2 Context identity sidecar `arspectwin.context-identity/2.0.0`

Required fields: `schema` is constant `arspectwin.context-identity/2.0.0`; `legacy_context_id` preserves the original string; `legacy_relation` is constant `not_proven` (must not be `equivalent` with current evidence); `identity` contains `schema_version`=`context-v2`, `hash_algorithm`=`sha256`, `id`=`sha256:<64 lowercase hex>`, and four `roles`; `created_utc` is metadata excluded from the ID.

`roles` must contain exactly four entries in this fixed order: `source_demo_manifest`, `atomic_snapshot`, `line_selection`, `preview_config`. Each entry requires `role` and `sha256`; optional `source_ref`, if present, is project-root-relative. Paths are provenance only and excluded from the ID, so moving identical content does not change identity; changing source bytes changes the source SHA and therefore the ID. Missing, duplicate, extra roles or invalid SHA are rejected.

The strict sidecar model and read-only loader are implemented: the old ID is retained as supplied and `legacy_relation` only accepts `not_proven`; the loader validates role/new-ID consistency and resolves every nonempty `source_ref` within the project root before checking its current file SHA. Empty `source_ref` remains allowed by contract and does not mean the source file was rechecked. The loader does not write files, create sidecars, or establish old/new identity equivalence.

**Canonical preimage (single specification):** construct `{"identity_schema":"context-v2","hash_algorithm":"sha256","roles":[{"role":"source_demo_manifest","sha256":"<hex>"}, ...]}`. Preserve the role array order above; sort object keys by Unicode code point; encode JSON as UTF-8, `ensure_ascii=false`, no whitespace around `,` and `:`, reject NaN/Infinity, no BOM, no trailing newline. The ID is `sha256:` followed by lowercase SHA-256 hex of those exact bytes. Only role names and source-content SHA enter the preimage; paths, timestamps, legacy IDs, and other metadata do not. The `context-v2` schema version is included in the preimage; any later rule change requires a new version, never reuse the same version identifier.

Normalization pseudocode:

```python
preimage = {
    "identity_schema": "context-v2",
    "hash_algorithm": "sha256",
    "roles": [
        {"role": role, "sha256": digest_hex}
        for role, digest_hex in FIXED_ROLE_ORDER
    ],
}
canonical = json.dumps(
    preimage, ensure_ascii=False, sort_keys=True,
    separators=(",", ":"), allow_nan=False,
).encode("utf-8")
identity = "sha256:" + hashlib.sha256(canonical).hexdigest()
```

The pseudocode defines only the hash preimage; it is not an existing implementation. Validate JSON Schema, SHA format, and role order before trusting the sidecar. Changing any role SHA must change the ID; changing schema version changes the preimage and ID. Changing `source_ref` leaves the ID unchanged, while changing source bytes changes the SHA and ID.

### 9.3 Stable rejection codes

M1 should expose stable codes while allowing message text to evolve: `SIDECAR_SCHEMA_INVALID`, `PARENT_HASH_MISMATCH`, `SOURCE_RECORD_MISSING`, `SOURCE_HASH_MISMATCH`, `CONTEXT_ROLE_SET_INVALID`, `CONTEXT_ID_MISMATCH`, `DESTINATION_EXISTS`, `DESTINATION_OVERLAPS_PARENT`, `LEGACY_IDENTITY_UNPROVEN`. Existing rejection must never become a warning or automatic retry. M1 tests should assert codes and rejection scenarios, not prose.

### 9.4 M0 exit criteria and open point

The strict protocol/context models, two read-only loaders, protocol in-memory audit-report API, and protocol stdout CLI are implemented. Protocol entry point: `arspec audit protocol-replay <sidecar> --project-root <root>`. The context loader preserves the old ID and fixes `legacy_relation=not_proven`; it checks only supplied source refs and does not write files or establish identity equivalence. The protocol report separates current binding-integrity checks, unresolved legacy status, and replay state; a passing hash check is not proof of historical protocol or scientific validity. Neither loader writes files, invokes a frozen validator, or migrates batches. After path resolution, loaders reject targets outside the project root; protocol outputs may not resolve to a parent/source/input file. A real Windows symlink test was blocked because the process lacks symlink-creation privilege; escape rejection was tested by substituting the resolved target. Any future write path still needs a separate filesystem race/link review. `source_ref` remains a project-root-relative provenance hint excluded from the ID.
