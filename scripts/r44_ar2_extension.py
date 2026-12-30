"""Build and solve local Ar II excitation/radiation controls on the coupled Ar model.

The added levels have no new cross-charge rates. These products isolate the effect
of extending the Ar II internal network and must remain outside the model catalog
until cross-charge identities and missing channels have been reviewed.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

from arspectwin.atomic.data_hub.registry import sha256_file  # noqa: E402
from arspectwin.atomic.kinetic_data import AtomicKineticDataset  # noqa: E402
from arspectwin.atomic.mcelroy_product import (  # noqa: E402
    load_parsed_source,
    mapping_rows_from_audit,
    write_provenance,
)
from arspectwin.simulate.cr_research import (  # noqa: E402
    MCELROY45_MODEL_ID,
    MCELROY250_INTERNAL_MODEL_ID,
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)


def extend_internal(
    base: AtomicKineticDataset,
    internal: AtomicKineticDataset,
    old_ids: dict[str, str],
    new_ids: set[str],
    label: str,
) -> tuple[AtomicKineticDataset, int]:
    """Rekey ADF04 endpoints, preserve their state energies and copy positive rates."""
    if len(set(old_ids.values())) != len(old_ids) or old_ids.keys() & new_ids:
        raise ValueError("Ar II extension requires distinct, non-overlapping identities")
    base_levels = {level.level_id: level for level in base.snapshot.levels}
    source_levels = {level.level_id: level for level in internal.snapshot.levels}
    if new_ids & base_levels.keys() or not new_ids <= source_levels.keys():
        raise ValueError("new Ar II levels must exist only in the internal source model")
    for src, dest in old_ids.items():
        source = source_levels[src]
        target = base_levels[dest]
        if (
            source.species != target.species
            or source.degeneracy != target.degeneracy
            or abs(source.energy_eV - target.energy_eV) > 1e-4
        ):
            raise ValueError(f"rekeyed internal Ar II state differs from frozen endpoint: {dest}")
    endpoints = {**old_ids, **{state: state for state in new_ids}}

    def includes_added(left: str, right: str) -> bool:
        return left in endpoints and right in endpoints and (left in new_ids or right in new_ids)

    processes = tuple(
        p.model_copy(
            update={
                "from_level_id": endpoints[p.from_level_id],
                "to_level_id": endpoints[p.to_level_id],
            }
        )
        for p in internal.processes
        if includes_added(p.from_level_id, p.to_level_id)
        and p.kind in ("excitation", "deexcitation")
        and all(v > 0 for v in p.values)
    )
    candidate_transitions = [
        t
        for t in internal.snapshot.transitions
        if includes_added(t.upper_level_id, t.lower_level_id)
    ]
    transitions = tuple(
        t.model_copy(
            update={
                "upper_level_id": endpoints[t.upper_level_id],
                "lower_level_id": endpoints[t.lower_level_id],
            }
        )
        for t in candidate_transitions
        if "tiny_A_placeholder" not in (t.transition_probability_reference or "")
    )
    if not new_ids <= {p.from_level_id for p in processes} & {p.to_level_id for p in processes}:
        raise ValueError("added Ar II level lacks positive internal kinetic links")
    snapshot = base.snapshot.model_copy(
        update={
            "snapshot_id": label,
            "levels": base.snapshot.levels + tuple(source_levels[lid] for lid in sorted(new_ids)),
            "transitions": base.snapshot.transitions + transitions,
        }
    )
    dataset = AtomicKineticDataset.model_validate(
        {**dict(base), "snapshot": dict(snapshot), "processes": base.processes + processes},
    )
    return dataset, len(candidate_transitions) - len(transitions)


def excluded_collision_rates(
    internal: AtomicKineticDataset, old_ids: dict[str, str], new_ids: set[str],
) -> list[dict[str, object]]:
    """List omitted directed rates without assigning a physical meaning to source zeros."""
    endpoints = old_ids.keys() | new_ids
    rows = []
    for p in internal.processes:
        pair = {p.from_level_id, p.to_level_id}
        if not pair <= endpoints or not pair & new_ids:
            continue
        zeros = [te for te, rate in zip(p.grid_eV, p.values, strict=True) if rate == 0]
        if p.kind == "collisional_mixing":
            reason = "mixing_outside_extension_policy"
        elif zeros:
            reason = "all_zero" if len(zeros) == len(p.values) else "partial_zero"
        else:
            continue
        rows.append({
            "process_id": p.process_id, "reason": reason, "zero_nodes_eV": zeros,
            "source_id": p.source_id, "from": p.from_level_id, "to": p.to_level_id,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--adf04", type=Path, required=True)
    parser.add_argument("--ranking", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-states", type=int, choices=(5, 10, 25), default=5)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    internal = load_cr_research_model(MCELROY250_INTERNAL_MODEL_ID, asset_root=args.asset_root)
    parsed, raw_sha = load_parsed_source(args.adf04)
    ranking = json.loads(args.ranking.read_bytes())
    if raw_sha != ranking["raw_adf04_sha256"]:
        raise ValueError("the priority ranking is bound to a different ADF04")
    ordered = [row["level_id"] for row in ranking["top_25"]]
    if len(set(ordered)) != 25:
        raise ValueError("exactly 25 distinct priority levels required")
    old_ids = {
        f"ArII:MC2024:L{row['mcelroy_index']:03d}": row["state_id"]
        for row in mapping_rows_from_audit(base.dataset, parsed)
    }
    raw_energies = {level.index: level.excitation_energy_eV for level in parsed.levels}
    for count in (0, *(n for n in (5, 10, 25) if n <= args.max_states)):
        if count:
            label = f"crv13_mcelroy45_r44_top{count}_internal_extension_control"
            added = set(ordered[:count])
            ds, excluded = extend_internal(base.dataset, internal.dataset, old_ids, added, label)
            folder = args.out / label
            folder.mkdir()
            product = folder / "dataset.json"
            product.write_text(ds.model_dump_json() + "\n", encoding="utf-8", newline="\n")
            prov = folder / "provenance.csv"
            write_provenance(ds, prov)
            endpoints = old_ids.keys() | added
            raw_exclusions = []
            for tr in parsed.transitions:
                pair = {f"ArII:MC2024:L{i:03d}" for i in (tr.lower_index, tr.upper_index)}
                gap = raw_energies[tr.upper_index] - raw_energies[tr.lower_index]
                if pair <= endpoints and pair & added and gap <= 0:
                    raw_exclusions.append({
                        "lower_index": tr.lower_index, "upper_index": tr.upper_index,
                        "reason": "equal_or_reversed_gap_excluded_by_frozen_internal_source",
                        "gap_eV": gap,
                        "positive_upsilon_nodes": sum(
                            v > 0 for v in tr.effective_collision_strengths
                        ),
                    })
            manifest = {
                "model_id": label,
                "dataset_sha256": sha256_file(product),
                "provenance_sha256": sha256_file(prov),
                "base_sha256": base.entry["dataset_sha256"],
                "internal_sha256": internal.entry["dataset_sha256"],
                "adf04_sha256": raw_sha,
                "ranking_sha256": sha256_file(args.ranking),
                "levels": len(ds.snapshot.levels),
                "processes": len(ds.processes),
                "added_processes": Counter(
                    p.kind for p in ds.processes[len(base.dataset.processes) :]
                ),
                "added_radiative_transitions": len(ds.snapshot.transitions)
                - len(base.dataset.snapshot.transitions),
                "excluded_tiny_A_placeholders": excluded,
                "excluded_internal_collision_rates": excluded_collision_rates(
                    internal.dataset, old_ids, added,
                ),
                "excluded_source_equal_or_reversed_pairs": raw_exclusions,
                "added_state_ids": sorted(added),
                "coverage": "internal_ArII_excitation_deexcitation_and_radiation_only",
                "unresolved_for_added_states": [
                    "ionization",
                    "three_body",
                    "radiative_recombination",
                    "dielectronic_recombination",
                    "cross_charge_cascade",
                ],
                "research_only": True,
                "production_admission": False,
            }
            (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            entry = {
                **base.entry,
                "model_id": label,
                "dataset_sha256": manifest["dataset_sha256"],
                "version_label": label,
                "evidence_summary": None,
                "production_admission": False,
                "scientific_warnings": [
                    "Ar II internal-network extension control. "
                    "Added states lack independently resolved cross-charge rates."
                ],
            }
            model = LoadedCRResearchModel(entry, ds, "local_research_control", 0)
        else:
            model = base
            folder = args.out
        for name, te, ne, total, policy in (
            ("low-ne", 1.0, 1e16, 1e18, "frozen_default"),
            ("strict-fixed", 1.0, 1e18, 1e18, "frozen_default"),
            ("restricted-fixed", 1.5, 1e17, 1e18, "frozen_default"),
            ("quasineutral", 1.0, None, 1e18, "frozen_default"),
            ("offgrid", 1.125, 1e16, 1e18, "continuous_upsilon_logte_v1"),
            ("density", 1.0, 1e18, 1e19, "frozen_default"),
        ):
            request = CRResearchRequest.model_validate(
                {
                    "model_id": model.entry["model_id"],
                    "mode": "fixed_ne" if ne is not None else "quasineutral",
                    "te_eV": te,
                    "ne_m3": ne,
                    "total_ar_m3": total,
                    "temperature_policy": policy,
                    "min_nm": 200,
                    "max_nm": 1100,
                    "forward": CRForwardOptions(),
                }
            )
            result = run_cr_research_spectrum(request, loaded=model)
            (folder / f"{name}.json").write_text(result.model_dump_json() + "\n", encoding="utf-8")
            print(count, name, result.applicability_status, flush=True)


if __name__ == "__main__":
    main()
