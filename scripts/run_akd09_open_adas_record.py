from __future__ import annotations

import json

from scripts.akd_common import ROOT, sha256_file, write_json, write_yaml

FILES = [
    (
        "cllike_dcg07_ar1.dat",
        "ADF04 term-resolved Ar II electron-impact excitation (cannot split J)",
        "https://open.adas.ac.uk/download/adf04/cllike/cllike_dcg07][ar1.dat",
        "parser unsupported: parent-list/advanced header in STRG1",
    ),
    (
        "ssh42_cs_ic_ar1.dat",
        "ADF04 fine-structure Ar II electron-impact excitation candidate",
        "https://open.adas.ac.uk/download/adf04/copssh][18/ssh42_cs_ic][ar1.dat",
        "parser unsupported: parent-list/advanced header in STRG1",
    ),
    (
        "szd97_ar_ar1.dat",
        "ADF07 Ar II -> Ar III electron-impact ionization (3 reactions parsed)",
        "https://open.adas.ac.uk/download/adf07/szd97][ar/szd97][ar_ar1.dat",
        "parsed with existing parse_adf07; 3 reactions; scientific review pending",
    ),
    (
        "dere07_ar.dat",
        "ADF07 Ar I -> Ar II electron-impact ionization stage table (18 charge-stage reactions)",
        "https://open.adas.ac.uk/download/adf07/dere/dere07][ar.dat",
        "parsed with parse_adf07; 18 reactions; stage-to-stage/ground only; review pending",
    ),
    (
        "ca09_ar.dat",
        "ADF07 CADW Ar I -> Ar II ionization stage table (18 charge-stage reactions)",
        "https://open.adas.ac.uk/download/adf07/cadw/ca09_ar.dat",
        "parsed with parse_adf07; 18 reactions; stage-to-stage/ground only; review pending",
    ),
    (
        "ssh42_cs_ic_ar2.dat",
        "ADF04 fine-structure Ar III excitation candidate (993 levels/492149 transitions)",
        "https://open.adas.ac.uk/download/adf04/copssh][18/ssh42_cs_ic][ar2.dat",
        "parsed with research ADF04 adapter; production parser unsupported; review pending",
    ),
    (
        "scd89_ar.dat",
        "ADF11 SCD effective ionization coefficient (resolved/metastable format)",
        "https://open.adas.ac.uk/download/adf11/scd89/scd89_ar.dat",
        "parser unsupported: resolved/metastable ADF11; effective coefficient only",
    ),
    (
        "acd89_ar.dat",
        "ADF11 ACD effective recombination coefficient (resolved/metastable format)",
        "https://open.adas.ac.uk/download/adf11/acd89/acd89_ar.dat",
        "parser unsupported: resolved/metastable ADF11; effective coefficient only",
    ),
]

raw_dir = ROOT / "data/raw/open_adas"
files_payload = []
for name, role, url, parser_status in FILES:
    path = raw_dir / name
    if not path.is_file():
        raise FileNotFoundError(path)
    files_payload.append(
        {
            "path": path.relative_to(ROOT).as_posix(),
            "filename": name,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "source_url": url,
            "role": role,
            "parser_status": parser_status,
            "review_status": "locally_downloaded_pending_human_scientific_review",
            "tracked_in_release": False,
        }
    )

manifest = {
    "schema_version": "1.0.0",
    "manifest_id": "open-adas-ar-personal-research-20261224",
    "permission_status": "owner_authorized_personal_research_use_2026-12-24",
    "permission_reference": "owner_instruction_2026-12-24_personal_research_terms",
    "source": {
        "name": "OPEN-ADAS",
        "url": "https://open.adas.ac.uk/",
        "terms_url": "https://open.adas.ac.uk/terms-and-conditions",
        "access_date": "2026-12-24",
        "rights_summary": (
            "personal research use; redistribution/commercial use requires written "
            "permission; no redistribution or production admission by this manifest"
        ),
        "authorization_scope": (
            "local personal academic research only; raw files remain under data/raw and "
            "are not tracked/released; this is owner authorization for personal-use "
            "download, not a claim of redistribution permission from OPEN-ADAS"
        ),
    },
    "files": files_payload,
    "validation": {
        "adf07_parse": (
            "success with existing parse_adf07: szd97 3 Ar II->Ar III reactions; "
            "dere07/ca09 18 Ar stage reactions each; scientific review pending"
        ),
        "adf04_parse": (
            "cllike/ssh42 ar1/ar2 parsed with research-only adapter; existing production "
            "parser remains unsupported for advanced headers; no production snapshot"
        ),
        "adf11_parse": (
            "not supported by existing parser for resolved/metastable format; "
            "effective coefficients only as independent cross-check"
        ),
        "state_mapping": (
            "not performed yet; ADF04 candidate state/J mapping remains pending human "
            "scientific review"
        ),
        "production_admission": False,
    },
    "limitations": [
        "OPEN-ADAS personal-use terms: no redistribution/commercial use; raw files only local.",
        (
            "ADF04 term-resolved cllike data must not be split into individual J rates; "
            "ssh42 fine-structure mapping to NIST Ar II states is not yet unique."
        ),
        (
            "ADF11 SCD/ACD are effective coefficients and must not be decomposed into "
            "state-resolved rates or double-counted with elementary processes."
        ),
        (
            "ADF07 is Ar II -> Ar III ionization, not Ar I -> Ar II ionization; "
            "do not use for wrong charge channel."
        ),
        "No production admission, no new physical formulas, no E4-E6 experimental validation.",
    ],
    "evidence_level": "E1/E2 local data acquisition and format/provenance audit only",
}
manifest_path = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"
write_yaml(manifest_path, manifest)
record = {
    "schema_version": "akd-open-adas-download-record/1.0.0",
    "generated_date": "2026-12-24",
    "manifest": manifest_path.relative_to(ROOT).as_posix(),
    "manifest_sha256": sha256_file(manifest_path),
    "files": files_payload,
    "total_bytes": sum(item["bytes"] for item in files_payload),
    "file_count": len(files_payload),
    "authorization": manifest["permission_status"],
    "rights_and_use": manifest["source"]["rights_summary"],
    "validation": manifest["validation"],
    "limitations": manifest["limitations"],
}
write_json(ROOT / "docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json", record)
print(
    json.dumps(
        {
            "manifest": record["manifest"],
            "file_count": record["file_count"],
            "total_bytes": record["total_bytes"],
            "files": [
                (item["filename"], item["bytes"], item["sha256"][:16])
                for item in files_payload
            ],
        },
        indent=2,
    )
)
