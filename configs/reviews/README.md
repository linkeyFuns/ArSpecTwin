# Physical-input review decisions

The machine-generated packet is evidence for an identified human reviewer. It is not an approval.
Do not edit the packet. Create a separate YAML decision only after checking the exact source files
and every packet checklist item.

The decision must use this structure and must copy the packet's exact `packet_id`,
`content_sha256`, and checklist item IDs:

```yaml
schema_version: "1.0.0"
decision_id: replace-with-a-unique-human-decision-id
packet_id: replace-from-packet
packet_content_sha256: replace-from-packet-without-sha256-prefix
overall_decision: approved-or-rejected
reviewer: replace-with-identified-reviewer
reviewed_at: replace-with-timezone-aware-ISO-8601-time
items:
  - item_id: replace-from-packet
    decision: approved-or-rejected
    notes: replace-with-review-evidence-or-reason
```

Validate it without modifying either file:

```powershell
arspec review validate-physical-input-decision path\to\packet.json path\to\decision.yaml
```

An approved decision does not create rate coefficients, calibration, experimental evidence, or an
M2/G2 scientific pass. Those remain separate gate inputs.
