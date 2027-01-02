"""Run one-factor DCMS source-spectra diagnostics and a read-only FAC82/NIST audit."""

import csv
import json
from math import fsum
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from scipy.constants import c as speed_of_light
from scipy.constants import h as planck_h

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_research import (
    _group_transitions_with_vacuum_centers,
    load_cr_research_model,
)
from arspectwin.simulate.dcms_global import (
    MODEL_ID,
    DCMSGlobalRequest,
    DCMSGlobalResult,
    run_dcms_global,
)

ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
OUT_ROOT = Path("outputs/r4-11")
FAC_AUDIT = Path("outputs/r4-9-4/integrated-r494a/radiative-audit.json")
NIST_AUDIT = Path("outputs/r4-9-3/nist-and-coronal-recheck.json")
FAC_SHA = "145773124c4de7bd2de9b7eca310b718bb00ec07525558b6513d9b71861cdcc1"
NIST_SHA = "ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272"


def atomic_audit() -> dict[str, Any]:
    """Rank supplied source-linked candidates without modifying atomic data."""
    fac = json.loads(read_verified_bytes(FAC_AUDIT, FAC_SHA)[0])
    nist = json.loads(read_verified_bytes(NIST_AUDIT, NIST_SHA)[0])["anomalies"]
    gaps = sorted(fac, key=lambda row: abs(row["gap_delta_eV"]), reverse=True)
    return {
        "fac_audit_sha256": FAC_SHA,
        "nist_audit_sha256": NIST_SHA,
        "radiative_transition_count": len(fac),
        "counts_above_eV": {
            str(cut): sum(abs(row["gap_delta_eV"]) > cut for row in gaps)
            for cut in (0.01, 0.1, 1.0)
        },
        "top_vuv_energy_gaps": [row for row in gaps if row["candidate_wavelength_nm"] < 200][:20],
        "nist_branch_comparisons": nist,
        "numerical_replacements": 0,
    }


def atomic_weighted_priorities(
    data: AtomicKineticDataset,
    reference: DCMSGlobalResult,
    audit: dict[str, Any],
) -> dict[str, Any]:
    """Rank audited line candidates by thin photon power on the reference populations."""
    point = reference.points[0]
    if point.spectrum is None:
        raise ValueError("the weighted atomic audit needs a successful reference spectrum")
    pops = point.spectrum.populations_m3
    powers = {
        line.transition_id: (
            float(center) * 1e9,
            pops[line.upper_level_id]
            * line.einstein_a_s
            * planck_h
            * speed_of_light
            / float(center),
        )
        for lines, centers in _group_transitions_with_vacuum_centers(data)
        for line, center in zip(lines, centers, strict=True)
    }

    def rank(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scope = sorted(
            (row for row in rows if row["transition_id"] in powers),
            key=lambda row: powers[row["transition_id"]][1],
            reverse=True,
        )[:15]
        return [
            {
                "transition_id": row["transition_id"],
                "vacuum_nm": powers[row["transition_id"]][0],
                "optically_thin_power_W_m3": powers[row["transition_id"]][1],
                **{
                    key: row[key]
                    for key in ("gap_delta_eV", "status", "upper_e1_fingerprint_cosine")
                    if key in row
                },
            }
            for row in scope
        ]

    fac = json.loads(read_verified_bytes(FAC_AUDIT, FAC_SHA)[0])
    vuv_discrepancies = [
        row
        for row in fac
        if abs(row["gap_delta_eV"]) > 0.01 and powers[row["transition_id"]][0] < 200
    ]
    return {
        "condition_identity": reference.condition_identity,
        "dataset_sha256": reference.dataset_sha256,
        "scope": "prioritization using optically thin line power for the R4.11 "
        "reference population; no numerical replacements",
        "all_bound_bound_thin_W_m3": fsum(rate for _, rate in powers.values()),
        "escaping_bound_bound_W_m3": point.escaping_bound_bound_photon_power_W_m3,
        "vuv_gap_outliers_ranked_by_power": rank(vuv_discrepancies),
        "nist_comparisons_ranked_by_power": rank(audit["nist_branch_comparisons"]),
    }


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="study-", dir=OUT_ROOT))
    print(output, flush=True)
    audit = atomic_audit()
    (output / "atomic-audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    model = load_cr_research_model(MODEL_ID, asset_root=ASSET_ROOT)
    # Vary a single input around the R4.10 Bohm reference; all powers are unassigned.
    cases = (
        ("reference", 0.55, 2.0, 5e16, 0.0, 0.05, 0.02),
        ("low_pressure", 0.2, 2.0, 5e16, 0.0, 0.05, 0.02),
        ("high_pressure", 1.0, 2.0, 5e16, 0.0, 0.05, 0.02),
        ("low_temperature", 0.55, 1.0, 5e16, 0.0, 0.05, 0.02),
        ("high_temperature", 0.55, 4.5, 5e16, 0.0, 0.05, 0.02),
        ("low_density", 0.55, 2.0, 1e16, 0.0, 0.05, 0.02),
        ("high_density", 0.55, 2.0, 1e18, 0.0, 0.05, 0.02),
        ("hot_fraction", 0.55, 2.0, 5e16, 0.1, 0.05, 0.02),
        ("short_path", 0.55, 2.0, 5e16, 0.0, 0.01, 0.02),
        ("long_path", 0.55, 2.0, 5e16, 0.0, 0.1, 0.02),
        ("longer_wall_path", 0.55, 2.0, 5e16, 0.0, 0.05, 0.05),
    )
    rows = []
    for name, p, te, ne, hot, los, loss_length in cases:
        request = DCMSGlobalRequest.model_validate(
            {
                "schema_version": "dcms-global/1",
                "pressure_Pa": p,
                "gas_temperature_K": 400,
                "pressure_eos": "heavy_ideal_gas",
                "transport_reference": "R4.10 Bohm sensitivity study",
                "nodes": [{"te_eV": te, "ne_m3": ne}],
                "los_m": los,
                "spectrum": "uniform_slab_isolated_v1",
                "boundary": {
                    "ion_loss_mode": "bohm_unmagnetized_ref_v1",
                    "effective_loss_length_m": loss_length,
                    "metastable_wall_loss_s": 1000,
                    "escape_factor_mode": "voigt_slab_self_consistent_v1",
                    "escape_length_m": 0.025,
                    "hot_electron_fraction": hot,
                    "hot_electron_temperature_eV": 4.5 if hot else None,
                },
            }
        )
        result = run_dcms_global(request, loaded=model)
        filename = f"{name}.json"
        (output / filename).write_text(result.model_dump_json(), encoding="utf-8")
        point = result.points[0]
        spec = point.spectrum
        if name == "reference" and spec is not None:
            priorities = atomic_weighted_priorities(model.dataset, result, audit)
            (output / "atomic-weighted-priorities.json").write_text(
                json.dumps(priorities, indent=2, allow_nan=False),
                encoding="utf-8",
            )
        lines = {line.name: line.radiance_W_m2_sr for line in spec.key_lines} if spec else {}
        transfer = spec.forward.transfer_summary if spec and spec.forward else None
        depths = transfer.get("key_line_transmission", {}) if transfer else {}
        numerator, denominator = lines.get("ArI_811p75"), lines.get("ArI_750p59")
        rows.append(
            {
                "case": name,
                "pressure_Pa": p,
                "Te_eV": te,
                "ne_m3": ne,
                "hot_fraction": hot,
                "los_m": los,
                "wall_length_m": loss_length,
                "status": point.status,
                "reason": point.reason,
                "ArII_fraction": spec.fractions.get("ArII") if spec else None,
                "ArI_4s_metastable_density_m3": sum(
                    spec.populations_m3[key] for key in ("ArI:T02", "ArI:T04")
                )
                if spec
                else None,
                "ArI_811p75_W_m2_sr": numerator,
                "ArI_750p59_W_m2_sr": denominator,
                "811p75_over_750p59": numerator / denominator
                if numerator is not None and denominator
                else None,
                "811p75_tau0": depths.get("ArI_811p75", {}).get("tau0"),
                "relative_charge_residual": point.charge_relative_residual,
                "atomic_energy_relative_residual": point.atomic_energy_relative_residual,
                "result_file": filename,
            }
        )
        print(f"{name}: {point.status}", flush=True)
    with (output / "scan.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
