# ruff: noqa: E501
"""AKD-12: local research-data intake and source-gap closure.

Adds all locally available authorized data sources to a research-only intake
catalog, exports normalized candidate tables under the local run directory, and
reclassifies the AKD gap priorities so remaining research blockers are source
insufficiency only. Raw and derived restricted/OPEN-ADAS/LXCat values remain
local and untracked; production admission stays False.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import time
from pathlib import Path
from typing import Any

import yaml

from arspectwin.atomic.adf_parsers import parse_adf07
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import (
    parse_adf04_research,
    parse_adf11_research,
)
from scripts.run_akd11_adf07_reaction_audit import _comment_designations

MANIFEST_DIR = ROOT / "data/manifests"
OPEN_ADAS_MANIFEST = MANIFEST_DIR / "open_adas_personal_research_20261224.yaml"
NIFS_PHOTOABS_MANIFEST = MANIFEST_DIR / "nifs_photoabsorption_ar_20261224.yaml"
KEY_GAP_CSV = (
    ROOT
    / "outputs/akd01-akd07/runs/akd08-d6e7f8a9b0c1/akd_key_gap_priorities.csv"
)
TRACKED_INDEX = ROOT / "docs/AKD_LOCAL_DATA_INTAKE_INDEX.json"

AUTHORIZATION_DEFAULTS = {
    "local_research_only": True,
    "production_admission": False,
}


def _load_yaml(name: str) -> dict[str, Any]:
    payload = yaml.safe_load((MANIFEST_DIR / name).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"manifest is not a mapping: {name}")
    return payload


def _sha256_plain(value: Any) -> str:
    text = str(value)
    return text[7:] if text.startswith("sha256:") else text


def _verify_file(path: Path, expected_sha256: str | None = None) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    digest = sha256_file(path)
    if expected_sha256 is not None and digest != _sha256_plain(expected_sha256):
        raise ValueError(f"SHA-256 mismatch for {path}: {digest} != {expected_sha256}")
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": digest,
    }


def _nist_authorization(manifest: dict[str, Any]) -> dict[str, Any]:
    rights = str(manifest.get("source", {}).get("rights_status", "review_required"))
    return {
        **AUTHORIZATION_DEFAULTS,
        "authorization_class": "public_scientific_data_with_review",
        "local_research_use_allowed": True,
        "redistribution_allowed": "review_required",
        "commercial_use_allowed": "review_required",
        "license_statement": "NIST ASD public scientific data; review required before redistribution or commercial use.",
        "rights_status": rights,
        "raw_tracked_in_release": bool(
            manifest.get("raw_artifact", {}).get("tracked_in_release", False)
        ),
    }


def _lxcat_authorization(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        **AUTHORIZATION_DEFAULTS,
        "authorization_class": "restricted_local_research_only",
        "local_research_use_allowed": True,
        "redistribution_allowed": bool(manifest.get("redistribution_allowed", False)),
        "commercial_use_allowed": bool(manifest.get("commercial_use_allowed", False)),
        "human_review_granted": bool(manifest.get("human_review_granted", False)),
        "review_status": str(manifest.get("review_status", "unknown")),
        "license_statement": "LXCat manifest restricts redistribution/commercial use; raw and derived files remain local-only.",
        "raw_tracked_in_release": False,
    }


def _open_adas_authorization(manifest: dict[str, Any]) -> dict[str, Any]:
    source = manifest["source"]
    return {
        **AUTHORIZATION_DEFAULTS,
        "authorization_class": "owner_authorized_personal_research_only",
        "local_research_use_allowed": True,
        "permission_status": manifest.get("permission_status"),
        "permission_reference": manifest.get("permission_reference"),
        "redistribution_allowed": False,
        "commercial_use_allowed": False,
        "written_license_received": False,
        "license_statement": source.get("rights_summary"),
        "authorization_scope": source.get("authorization_scope"),
        "raw_tracked_in_release": False,
    }


def _nifs_authorization(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        **AUTHORIZATION_DEFAULTS,
        "authorization_class": "public_scientific_data_with_review",
        "local_research_use_allowed": True,
        "redistribution_allowed": "review_required",
        "commercial_use_allowed": "review_required",
        "license_statement": str(manifest["source"]["rights_statement"]),
        "rights_status": str(manifest["source"]["rights_status"]),
        "raw_tracked_in_release": False,
    }


def _fac_authorization() -> dict[str, Any]:
    return {
        **AUTHORIZATION_DEFAULTS,
        "authorization_class": "independent_local_theoretical_candidate",
        "local_research_use_allowed": True,
        "redistribution_allowed": "review_required",
        "commercial_use_allowed": "review_required",
        "tool_license": "FAC/pfac GPL-3.0 independent WSL environment",
        "license_statement": "FAC/pfac outputs are unvalidated theoretical candidates; keep local and do not admit to production.",
        "raw_tracked_in_release": False,
    }


def _export_adf04(
    dataset: Any,
    output_dir: Path,
    prefix: str,
    *,
    source_id: str,
    compress_transitions: bool = False,
) -> list[dict[str, Any]]:
    level_rows = [
        {
            "level_index": level.index,
            "raw_state": level.raw_state,
            "configuration_key": level.configuration_key,
            "parity": level.parity,
            "multiplicity": level.multiplicity,
            "orbital_l": level.orbital_l,
            "last_coupling_value": level.last_coupling_value,
            "excitation_energy_cm1": level.excitation_energy_cm1,
            "excitation_energy_eV": level.excitation_energy_eV,
            "term_text": level.term_text or "",
            "source_id": source_id,
            "production_admission": False,
        }
        for level in dataset.levels
    ]
    levels_path = output_dir / f"{prefix}_levels.csv"
    write_csv(levels_path, level_rows)
    suffix = ".csv.gz" if compress_transitions else ".csv"
    transitions_path = output_dir / f"{prefix}_transitions{suffix}"
    n_temp = len(dataset.temperatures_K)
    header = [
        "upper_index",
        "lower_index",
        "einstein_a_s",
        "bethe_limit",
        *[f"effective_collision_strength_T{index:02d}" for index in range(1, n_temp + 1)],
        "source_id",
        "production_admission",
    ]
    opener = gzip.open if compress_transitions else open
    with opener(transitions_path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for transition in dataset.transitions:
            writer.writerow(
                [
                    transition.upper_index,
                    transition.lower_index,
                    transition.einstein_a_s,
                    transition.bethe_limit
                    if transition.bethe_limit is not None
                    else "",
                    *transition.effective_collision_strengths,
                    source_id,
                    False,
                ]
            )
    return [
        {"role": "normalized_candidate", **_verify_file(levels_path)},
        {"role": "normalized_candidate", **_verify_file(transitions_path)},
    ]


def _export_nifs_photoabsorption(
    path: Path, output_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        tokens = line.split()
        if len(tokens) != 5:
            continue
        try:
            values = [float(token.replace("D", "E")) for token in tokens]
        except ValueError:
            continue
        rows.append(
            {
                "energy_eV": values[0],
                "df_dE_eV-1": values[1],
                "photoabsorption_cross_section_Mb": values[2],
                "mass_absorption_coefficient_cm2_g": values[3],
                "wavelength_A": values[4],
                "quantity": "photoabsorption_cross_section",
                "source_id": "nifs_photoabsorption_ar",
                "production_admission": False,
            }
        )
    if len(rows) < 10:
        raise ValueError("NIFS photoabsorption table parse produced too few rows")
    if any(b["energy_eV"] <= a["energy_eV"] for a, b in zip(rows, rows[1:], strict=False)):
        raise ValueError("NIFS photoabsorption energy grid is not strictly increasing")
    if any(
        row["photoabsorption_cross_section_Mb"] < 0.0
        or row["mass_absorption_coefficient_cm2_g"] < 0.0
        for row in rows
    ):
        raise ValueError("NIFS photoabsorption contains negative values")
    output_path = output_dir / "nifs_photoabsorption_ar_normalized.csv"
    write_csv(output_path, rows)
    meta = {
        "row_count": len(rows),
        "energy_min_eV": rows[0]["energy_eV"],
        "energy_max_eV": rows[-1]["energy_eV"],
        "note": "NIFS-DATA-109 total photoabsorption cross section for ground Ar atom; total/absorption, not partial state-resolved photoionization",
    }
    return [
        {"role": "normalized_candidate", **_verify_file(output_path)}
    ], meta


def _export_adf11(
    dataset: Any, output_dir: Path, prefix: str, *, source_id: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for block in dataset.blocks:
        for t_index, row in enumerate(block.log10_coefficients):
            for d_index, value in enumerate(row):
                rows.append(
                    {
                        "stage": block.stage,
                        "kind": block.kind,
                        "date": block.date,
                        "iprt": block.iprt,
                        "igrd": block.igrd,
                        "log10_temperature_eV": dataset.log10_temperature_eV[t_index],
                        "log10_density_cm3": dataset.log10_density_cm3[d_index],
                        "log10_coefficient": value,
                        "quantity": "effective_cr_rate",
                        "effective_coefficient_only": True,
                        "state_resolved_decomposition_allowed": False,
                        "source_id": source_id,
                        "production_admission": False,
                    }
                )
    path = output_dir / f"{prefix}_effective_coefficients.csv"
    write_csv(path, rows)
    return [{"role": "normalized_candidate", **_verify_file(path)}]


def _export_adf07(
    dataset: Any,
    designations: dict[int, Any],
    output_dir: Path,
    *,
    source_id: str,
    prefix: str = "adf07_szd97",
) -> list[dict[str, Any]]:
    reaction_rows = []
    rate_rows = []
    for reaction in dataset.reactions:
        info = designations.get(reaction.selection, {})
        reaction_rows.append(
            {
                "selection": reaction.selection,
                "initial_charge": reaction.initial_charge,
                "final_charge": reaction.final_charge,
                "channel_is_ArII_to_ArIII": (
                    reaction.initial_charge == 1 and reaction.final_charge == 2
                ),
                "initial_metastable_code": reaction.initial_metastable,
                "final_metastable_code": reaction.final_metastable,
                "raw_initial_designation": info.get("initial_designation", ""),
                "raw_final_designation": info.get("final_designation", ""),
                "ionisation_potential_cm1": reaction.ionisation_potential_cm1,
                "temperature_count": len(reaction.temperatures_eV),
                "endpoint_mapping_performed": False,
                "production_admission": False,
                "source_id": source_id,
            }
        )
        for temperature, rate in zip(
            reaction.temperatures_eV, reaction.rate_coefficients_cm3_s, strict=True,
        ):
            rate_rows.append(
                {
                    "selection": reaction.selection,
                    "temperature_eV": temperature,
                    "rate_cm3_s": rate,
                    "rate_m3_s": rate * 1e-6,
                    "unit": "cm3/s converted to m3/s by 1e-6",
                    "production_admission": False,
                    "source_id": source_id,
                }
            )
    reactions_path = output_dir / f"{prefix}_reactions.csv"
    rates_path = output_dir / f"{prefix}_rates.csv"
    write_csv(reactions_path, reaction_rows)
    write_csv(rates_path, rate_rows)
    return [
        {"role": "normalized_candidate", **_verify_file(reactions_path)},
        {"role": "normalized_candidate", **_verify_file(rates_path)},
    ]


GAP_CLASSIFICATION: dict[str, dict[str, Any]] = {
    "ArII_electron_impact_deexcitation": {
        "asset_ids": [
            "open_adas_adf04_cllike",
            "open_adas_adf04_ssh42",
            "fac_pfac_ar_ii",
        ],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "ADF04 excitation candidates added; reverse deexcitation via detailed balance requires scientific review; cllike cannot split J; ssh42 mapping ambiguous.",
    },
    "ArII_electron_impact_excitation": {
        "asset_ids": [
            "open_adas_adf04_cllike",
            "open_adas_adf04_ssh42",
            "fac_pfac_ar_ii",
        ],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "ADF04 cllike (term-resolved) and ssh42 (fine-structure candidate) added as local research candidates; mapping/unit review pending, no production admission.",
    },
    "ArII_excitation_data_validated": {
        "asset_ids": [
            "open_adas_adf04_cllike",
            "open_adas_adf04_ssh42",
            "fac_pfac_ar_ii",
        ],
        "data_availability": "local_research_candidate_added_review_pending",
        "remaining_research_blocker": "none",
        "caveat": "Source data locally available and added; scientific validation/review is separate from source availability.",
    },
    "dielectronic_recombination": {
        "asset_ids": ["open_adas_adf11_acd89"],
        "data_availability": "partial_effective_coefficient_added",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "ADF11 ACD effective coefficient added as aggregate cross-check only; no state-resolved Ar II->Ar I DR source.",
    },
    "electron_impact_ionization_ArII_ArIII": {
        "asset_ids": ["open_adas_adf07_szd97", "open_adas_adf11_scd89"],
        "data_availability": "partial_local_research_candidate_added",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "ADF07 3 Ar II->Ar III term/unresolved reactions and ADF11 SCD effective table added; state-resolved final Ar III coverage is still source-insufficient.",
    },
    "electron_impact_ionization_ground": {
        "asset_ids": ["open_adas_adf07_dere07", "open_adas_adf07_ca09"],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "ADF07 dere07/ca09 ground-stage Ar I->Ar II ionization candidates added as research tables; no excited-state stepwise source; review pending.",
    },
    "electron_impact_stepwise_ionization": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local Ar I excited-state/stepwise ionization source; parameterized baseline only.",
    },
    "public_54_channel_mixing": {
        "asset_ids": ["lxcat_4s_mixing"],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "LXCat 4s-mixing candidate already in local research dataset; unreviewed/restricted license remains an authorization and review flag.",
    },
    "public_54_channel_stepwise": {
        "asset_ids": ["lxcat_ngfsrdw_ar"],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "LXCat NGFSRDW stepwise candidate already in local research dataset; unreviewed/restricted license remains an authorization and review flag.",
    },
    "radiative_dielectronic_recombination_ArIII": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local Ar III RR/DR state-resolved source; NIST Ar III data are structure/lines only.",
    },
    "radiative_recombination": {
        "asset_ids": ["open_adas_adf11_acd89"],
        "data_availability": "partial_effective_coefficient_added",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "ADF11 ACD effective coefficient added as aggregate cross-check only; no state-resolved Ar II->Ar I RR source.",
    },
    "three_body_recombination": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local state-resolved Ar II->Ar I TBR source; effective ACD is not a TBR substitute.",
    },
    "three_body_recombination_ArIII": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local Ar III TBR source.",
    },
    "ArIII_excitation": {
        "asset_ids": ["nist_ar_iii_vacuum", "open_adas_adf04_ssh42_ar2"],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "NIST Ar III structure/lines plus ADF04 ssh42 ar2 fine-structure excitation candidate added; mapping/review pending, no production admission.",
    },
    "photoionization": {
        "asset_ids": ["nifs_photoabsorption_ar"],
        "data_availability": "partial_photoabsorption_candidate_added",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "NIFS-DATA-109 total photoabsorption cross section added as Ar I ground photoabsorption/photoionization partial candidate; partial channel branching/state-resolved photoionization and excited-state photoionization still source-insufficient.",
    },
    "photoionization_ArII_ArIII": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local Ar II photoionization source.",
    },
    "photoionization_excited": {
        "asset_ids": [],
        "data_availability": "source_insufficient",
        "remaining_research_blocker": "source_insufficient",
        "caveat": "No local excited-state Ar I photoionization source.",
    },
    "public_54_channel_ground": {
        "asset_ids": ["lxcat_puech_ar"],
        "data_availability": "local_research_candidate_added",
        "remaining_research_blocker": "none",
        "caveat": "LXCat Puech ground-state candidate already in local research dataset; restricted license remains an authorization flag.",
    },
}


def _build_gap_rows() -> list[dict[str, Any]]:
    import csv

    with KEY_GAP_CSV.open(encoding="utf-8", newline="") as stream:
        base_rows = list(csv.DictReader(stream))
    if len(base_rows) != 18:
        raise ValueError(f"expected 18 gap rows, found {len(base_rows)}")
    rows: list[dict[str, Any]] = []
    for base in base_rows:
        category = base["process_category"]
        if category not in GAP_CLASSIFICATION:
            raise KeyError(f"unclassified gap category: {category}")
        classification = GAP_CLASSIFICATION[category]
        rows.append(
            {
                "priority": base["priority"],
                "process_category": category,
                "original_status": base["status"],
                "example_from": base["example_from"],
                "example_to": base["example_to"],
                "target_sensitivity": base["target_sensitivity"],
                "local_research_assets": ";".join(
                    classification["asset_ids"]
                ),
                "data_availability": classification["data_availability"],
                "remaining_research_blocker": (
                    classification["remaining_research_blocker"]
                ),
                "caveat": classification["caveat"],
                "production_admission": False,
            }
        )
    return rows


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    nist_i = _load_yaml("ar_i_nist_asd_5.12_full_vacuum_20261211.yaml")
    nist_ii = _load_yaml("ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml")
    nist_iii = _load_yaml("ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml")
    puech = _load_yaml("lxcat_puech_ar_complete_20260911.yaml")
    ngfsrdw = _load_yaml("ar_i_ngfsrdw_stage157_v0.2.0.yaml")
    mixing = _load_yaml("ar_i_4s_mixing_stage158_v0.2.0.yaml")
    open_adas = _load_yaml("open_adas_personal_research_20261224.yaml")
    open_files = {str(item["filename"]): item for item in open_adas["files"]}

    run_id, output_dir = new_run_dir("akd12", run_id)

    nist_i_raw = nist_i["raw_artifact"]
    nist_ii_raw = nist_ii["raw_artifact"]
    nist_iii_raw = nist_iii["raw_artifact"]
    puech_raw = puech["raw_artifact"]
    open_authorization = _open_adas_authorization(open_adas)

    assets: list[dict[str, Any]] = [
        {
            "asset_id": "nist_ar_i_vacuum",
            "source": "NIST ASD 5.12 Ar I",
            "data_class": "atomic_structure_and_lines",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(
                        ROOT / nist_i_raw["path"],
                        nist_i_raw["sha256"],
                    ),
                }
            ],
            "authorization": _nist_authorization(nist_i),
            "research_role": "Ar I state/line/A reference and Ar I 15-state CR candidate anchor",
            "production_admission": False,
        },
        {
            "asset_id": "nist_ar_ii_vacuum",
            "source": "NIST ASD 5.12 Ar II",
            "data_class": "atomic_structure_and_lines",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(
                        ROOT / nist_ii_raw["path"],
                        nist_ii_raw["sha256"],
                    ),
                }
            ],
            "authorization": _nist_authorization(nist_ii),
            "research_role": "Ar II line/state reference and NIST identity mapping anchor",
            "production_admission": False,
        },
        {
            "asset_id": "nist_ar_iii_vacuum",
            "source": "NIST ASD 5.12 Ar III",
            "data_class": "atomic_structure_and_lines",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(
                        ROOT / nist_iii_raw["path"],
                        nist_iii_raw["sha256"],
                    ),
                }
            ],
            "authorization": _nist_authorization(nist_iii),
            "research_role": "Ar III boundary structure/lines reference (no collision rates)",
            "production_admission": False,
        },
        {
            "asset_id": "lxcat_puech_ar",
            "source": "LXCat Puech Ar",
            "data_class": "electron_collision_cross_sections",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(
                        ROOT / puech_raw["path"],
                        puech_raw["sha256"],
                    ),
                }
            ],
            "authorization": _lxcat_authorization(puech),
            "research_role": "Ar I ground-state 14 excitation channels in existing 15-state research candidate",
            "production_admission": False,
        },
        {
            "asset_id": "lxcat_ngfsrdw_ar",
            "source": "LXCat NGFSRDW Ar",
            "data_class": "electron_collision_cross_sections",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(ROOT / item["path"], item["sha256"]),
                }
                for item in ngfsrdw["files"]
            ],
            "authorization": _lxcat_authorization(ngfsrdw),
            "research_role": "Ar I stepwise 34 channels in existing 15-state research candidate; unreviewed",
            "production_admission": False,
        },
        {
            "asset_id": "lxcat_4s_mixing",
            "source": "LXCat NGFSRDW 4s-mixing Ar",
            "data_class": "electron_collision_cross_sections",
            "files": [
                {
                    "role": "raw_source",
                    **_verify_file(ROOT / item["path"], item["sha256"]),
                }
                for item in mixing["files"]
            ],
            "authorization": _lxcat_authorization(mixing),
            "research_role": "Ar I 4s-mixing 6 channels in existing 15-state research candidate; unreviewed",
            "production_admission": False,
        },
    ]

    # OPEN-ADAS ADF04 cllike
    cllike_path = _verify_file_path(
        ROOT / open_files["cllike_dcg07_ar1.dat"]["path"],
        open_files["cllike_dcg07_ar1.dat"]["sha256"],
    )
    cllike = parse_adf04_research(
        cllike_path.read_text(encoding="utf-8", errors="replace"),
        filename=cllike_path.name,
        source_sha256=sha256_file(cllike_path),
    )
    cllike_outputs = _export_adf04(
        cllike, output_dir, "adf04_cllike", source_id="open_adas_adf04_cllike",
    )
    assets.append(
        {
            "asset_id": "open_adas_adf04_cllike",
            "source": "OPEN-ADAS ADF04 cllike_dcg07",
            "data_class": "electron_impact_excitation_term_resolved",
            "files": [
                {"role": "raw_source", **_verify_file(cllike_path)},
                *cllike_outputs,
            ],
            "authorization": open_authorization,
            "research_role": "Term-resolved Ar II excitation candidate; cannot split J; NIST multiplet-group consistency only",
            "production_admission": False,
        }
    )

    # OPEN-ADAS ADF04 ssh42
    ssh42_path = _verify_file_path(
        ROOT / open_files["ssh42_cs_ic_ar1.dat"]["path"],
        open_files["ssh42_cs_ic_ar1.dat"]["sha256"],
    )
    ssh42 = parse_adf04_research(
        ssh42_path.read_text(encoding="utf-8", errors="replace"),
        filename=ssh42_path.name,
        source_sha256=sha256_file(ssh42_path),
    )
    ssh42_outputs = _export_adf04(
        ssh42, output_dir, "adf04_ssh42", source_id="open_adas_adf04_ssh42",
    )
    assets.append(
        {
            "asset_id": "open_adas_adf04_ssh42",
            "source": "OPEN-ADAS ADF04 ssh42_cs_ic",
            "data_class": "electron_impact_excitation_fine_structure_candidate",
            "files": [
                {"role": "raw_source", **_verify_file(ssh42_path)},
                *ssh42_outputs,
            ],
            "authorization": open_authorization,
            "research_role": "531-level fine-structure excitation candidate; NIST mapping not unique; raw/normalized local-only",
            "production_admission": False,
        }
    )

    # OPEN-ADAS ADF07 szd97
    adf07_path = _verify_file_path(
        ROOT / open_files["szd97_ar_ar1.dat"]["path"],
        open_files["szd97_ar_ar1.dat"]["sha256"],
    )
    adf07_text = adf07_path.read_text(encoding="utf-8", errors="replace")
    adf07 = parse_adf07(adf07_text)
    adf07_outputs = _export_adf07(
        adf07,
        _comment_designations(adf07_text),
        output_dir,
        source_id="open_adas_adf07_szd97",
    )
    assets.append(
        {
            "asset_id": "open_adas_adf07_szd97",
            "source": "OPEN-ADAS ADF07 szd97",
            "data_class": "electron_impact_ionization_ArII_to_ArIII",
            "files": [
                {"role": "raw_source", **_verify_file(adf07_path)},
                *adf07_outputs,
            ],
            "authorization": open_authorization,
            "research_role": "3 Ar II->Ar III term/unresolved candidate reactions; no Ar I->Ar II; endpoint mapping not performed",
            "production_admission": False,
        }
    )

    # OPEN-ADAS ADF07 Ar I ionization stage tables
    for asset_id, filename, source_label, prefix in (
        ("open_adas_adf07_dere07", "dere07_ar.dat", "OPEN-ADAS ADF07 dere07", "adf07_dere07"),
        ("open_adas_adf07_ca09", "ca09_ar.dat", "OPEN-ADAS ADF07 ca09 CADW", "adf07_ca09"),
    ):
        path = _verify_file_path(
            ROOT / open_files[filename]["path"],
            open_files[filename]["sha256"],
        )
        text = path.read_text(encoding="utf-8", errors="replace")
        parsed = parse_adf07(text)
        normalized = _export_adf07(
            parsed, {}, output_dir, source_id=asset_id, prefix=prefix,
        )
        assets.append(
            {
                "asset_id": asset_id,
                "source": source_label,
                "data_class": "electron_impact_ionization_stage_table",
                "files": [
                    {"role": "raw_source", **_verify_file(path)},
                    *normalized,
                ],
                "authorization": open_authorization,
                "research_role": "Stage-to-stage electron-impact ionization candidate; ISEL 1 is Ar I->Ar II ground stage; no excited-state stepwise source; local-only",
                "production_admission": False,
            }
        )

    # OPEN-ADAS ADF04 Ar III fine-structure excitation candidate
    ar2_path = _verify_file_path(
        ROOT / open_files["ssh42_cs_ic_ar2.dat"]["path"],
        open_files["ssh42_cs_ic_ar2.dat"]["sha256"],
    )
    ar2 = parse_adf04_research(
        ar2_path.read_text(encoding="utf-8", errors="replace"),
        filename=ar2_path.name,
        source_sha256=sha256_file(ar2_path),
    )
    ar2_outputs = _export_adf04(
        ar2,
        output_dir,
        "adf04_ssh42_ar2",
        source_id="open_adas_adf04_ssh42_ar2",
        compress_transitions=True,
    )
    assets.append(
        {
            "asset_id": "open_adas_adf04_ssh42_ar2",
            "source": "OPEN-ADAS ADF04 ssh42_cs_ic ar2",
            "data_class": "electron_impact_excitation_ArIII_fine_structure_candidate",
            "files": [
                {"role": "raw_source", **_verify_file(ar2_path)},
                *ar2_outputs,
            ],
            "authorization": open_authorization,
            "research_role": "993-level/492149-transition Ar III fine-structure excitation candidate; mapping/review pending; local-only",
            "production_admission": False,
        }
    )

    # OPEN-ADAS ADF11 SCD and ACD
    for asset_id, filename, source_label, prefix in (
        ("open_adas_adf11_scd89", "scd89_ar.dat", "OPEN-ADAS ADF11 SCD scd89", "adf11_scd89"),
        ("open_adas_adf11_acd89", "acd89_ar.dat", "OPEN-ADAS ADF11 ACD acd89", "adf11_acd89"),
    ):
        path = _verify_file_path(
            ROOT / open_files[filename]["path"],
            open_files[filename]["sha256"],
        )
        parsed = parse_adf11_research(
            path.read_text(encoding="utf-8", errors="replace"),
            filename=path.name,
            source_sha256=sha256_file(path),
        )
        normalized = _export_adf11(
            parsed, output_dir, prefix, source_id=asset_id,
        )
        assets.append(
            {
                "asset_id": asset_id,
                "source": source_label,
                "data_class": "effective_charge_state_coefficient",
                "files": [
                    {"role": "raw_source", **_verify_file(path)},
                    *normalized,
                ],
                "authorization": open_authorization,
                "research_role": "Effective charge-state coefficient only; aggregate cross-check; no state-resolved decomposition",
                "production_admission": False,
                "effective_only": True,
                "state_resolved_decomposition_allowed": False,
            }
        )

    # NIFS argon photoabsorption table (Ar I ground photoabsorption/photoionization partial candidate)
    nifs_manifest = _load_yaml("nifs_photoabsorption_ar_20261224.yaml")
    nifs_raw = nifs_manifest["raw_artifact"]
    nifs_path = _verify_file_path(ROOT / nifs_raw["path"], nifs_raw["sha256"])
    nifs_files, nifs_meta = _export_nifs_photoabsorption(nifs_path, output_dir)
    assets.append(
        {
            "asset_id": "nifs_photoabsorption_ar",
            "source": "NIFS Photoabsorption Database Ar atom (NIFS-DATA-109)",
            "data_class": "photoabsorption_cross_section",
            "files": [
                {"role": "raw_source", **_verify_file(nifs_path)},
                *nifs_files,
            ],
            "authorization": _nifs_authorization(nifs_manifest),
            "research_role": "Ar I ground total photoabsorption cross-section candidate; partial/state-resolved photoionization branching not provided; local research use only",
            "production_admission": False,
            "nifs_meta": nifs_meta,
        }
    )

    # Existing local theoretical candidate and reference outputs
    fac_files = [
        _verify_file(
            ROOT / "outputs/akd01-akd07/fac/fac_validation_summary.json",
        ),
        _verify_file(
            ROOT / "outputs/akd01-akd07/fac/pfac/pfac_rate_validation.json",
        ),
    ]
    assets.append(
        {
            "asset_id": "fac_pfac_ar_ii",
            "source": "FAC 1.1.5 / pfac independent WSL calculations",
            "data_class": "theoretical_candidate_collision_rates",
            "files": [
                {"role": "reference_output", **item}
                for item in fac_files
            ],
            "authorization": _fac_authorization(),
            "research_role": "Unvalidated Ar II theoretical candidate; not merged into production model",
            "production_admission": False,
        }
    )
    ar_i_dataset_path = (
        ROOT
        / "outputs/akd01-akd07/runs/akd0407-b8c9d0e1f2a3/akd05_data_driven_ar_i_15state.json"
    )
    assets.append(
        {
            "asset_id": "derived_ar_i_15state_candidate",
            "source": "Derived research candidate (LXCat Puech + NGFSRDW + 4s-mixing + NIST/M2 lines)",
            "data_class": "research_cr_candidate_dataset",
            "files": [
                {
                    "role": "reference_output",
                    **_verify_file(ar_i_dataset_path),
                }
            ],
            "authorization": {
                **AUTHORIZATION_DEFAULTS,
                "authorization_class": "derived_local_research_only",
                "local_research_use_allowed": True,
                "redistribution_allowed": False,
                "commercial_use_allowed": False,
                "license_statement": "Derived from local restricted LXCat and NIST data; research only, local-only, no redistribution.",
            },
            "research_role": "Existing 15-state Ar I research candidate dataset; already validated numerically against M2 engine",
            "production_admission": False,
        }
    )

    gap_rows = _build_gap_rows()
    gap_csv = output_dir / "gap_closure_status.csv"
    write_csv(gap_csv, gap_rows)

    local_candidate_categories = [
        row["process_category"]
        for row in gap_rows
        if row["remaining_research_blocker"] == "none"
    ]
    source_insufficient_categories = [
        row["process_category"]
        for row in gap_rows
        if row["remaining_research_blocker"] == "source_insufficient"
    ]
    assets_with_local_data = [
        asset["asset_id"] for asset in assets
    ]
    summary = {
        "milestone": "AKD-12 local research-data intake and source-gap closure",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": "E1/E2 local data intake and gap classification; research only; no production admission and no E4-E6",
        "research_only": True,
        "production_admission": False,
        "frozen_contract_unchanged": "src/arspectwin/spectra/contract_v2.py",
        "open_adas_manifest_sha256": sha256_file(OPEN_ADAS_MANIFEST),
        "asset_count": len(assets),
        "assets_with_local_data": assets_with_local_data,
        "assets": assets,
        "normalized_candidate_exports": sorted(
            {
                file["path"]
                for asset in assets
                for file in asset["files"]
                if file["role"] == "normalized_candidate"
            }
        ),
        "gap_priority_count": len(gap_rows),
        "gap_closure_csv": gap_csv.relative_to(ROOT).as_posix(),
        "gap_closure_csv_sha256": sha256_file(gap_csv),
        "categories_with_no_research_source_blocker": local_candidate_categories,
        "categories_remaining_source_insufficient": source_insufficient_categories,
        "remaining_blocker_policy": (
            "All categories with local research data added have remaining_research_blocker='none'; "
            "remaining categories are source_insufficient only. Authorization statements and "
            "production_admission=False remain recorded separately for every asset."
        ),
        "authorization_summary": {
            "nist": "public scientific data; review required before redistribution/commercial use",
            "lxcat": "local research only; redistribution_allowed=False; commercial_use_allowed=False; NGFSRDW unreviewed",
            "open_adas": "owner-authorized personal research use 2026-12-24; no redistribution/commercial/written license; raw and derived values local-only",
            "fac_pfac": "independent GPL-3.0 theoretical candidates; local-only, unvalidated",
        },
        "limitations": [
            "Raw NIST/LXCat/OPEN-ADAS files and normalized restricted/OPEN-ADAS candidate numerical exports remain local under data/raw and outputs; not tracked or redistributed.",
            "Term-resolved ADF04 cllike cannot be split into J; ADF04 ssh42 mapping remains ambiguous and is a candidate only.",
            "ADF11 SCD/ACD are effective coefficients only; not decomposed into state-resolved or metastable rates.",
            "ADF07 reactions are Ar II->Ar III only, with unresolved final Ar III; endpoint mapping not performed.",
            "No production admission, no new physical formulas, no gate changes, and no E4-E6 experimental validation.",
        ],
    }
    write_json(output_dir / "summary.json", summary)

    tracked_index = {
        "schema_version": "akd-local-data-intake-index/1.0.0",
        "generated_date": "2026-12-24",
        "run_id": run_id,
        "run_root": output_dir.relative_to(ROOT).as_posix(),
        "summary_sha256": sha256_file(output_dir / "summary.json"),
        "gap_closure_csv_sha256": sha256_file(gap_csv),
        "asset_count": len(assets),
        "assets": [
            {
                "asset_id": asset["asset_id"],
                "source": asset["source"],
                "data_class": asset["data_class"],
                "research_role": asset["research_role"],
                "authorization_class": asset["authorization"]["authorization_class"],
                "local_research_use_allowed": asset["authorization"]["local_research_use_allowed"],
                "redistribution_allowed": asset["authorization"]["redistribution_allowed"],
                "commercial_use_allowed": asset["authorization"]["commercial_use_allowed"],
                "production_admission": asset["production_admission"],
                "files": asset["files"],
            }
            for asset in assets
        ],
        "gap_priority_count": len(gap_rows),
        "categories_with_no_research_source_blocker": local_candidate_categories,
        "categories_remaining_source_insufficient": source_insufficient_categories,
        "remaining_blocker_policy": summary["remaining_blocker_policy"],
        "production_admission": False,
        "authorization_summary": summary["authorization_summary"],
    }
    write_json(TRACKED_INDEX, tracked_index)
    return summary


def _verify_file_path(path: Path, expected_sha256: str | None = None) -> Path:
    _verify_file(path, expected_sha256)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(
        json.dumps(
            {
                "run_id": summary["run_id"],
                "output_root": summary["output_root"],
                "asset_count": summary["asset_count"],
                "normalized_candidate_exports": summary["normalized_candidate_exports"],
                "gap_priority_count": summary["gap_priority_count"],
                "categories_with_no_research_source_blocker": summary[
                    "categories_with_no_research_source_blocker"
                ],
                "categories_remaining_source_insufficient": summary[
                    "categories_remaining_source_insufficient"
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
