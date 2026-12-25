"""Versioned CR dataset builder manifest and data validation for Atomic Data Hub."""
# ruff: noqa: E501

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticLevelMetadata,
    KineticProcess,
    KineticSpecies,
    LevelMapping,
)
from arspectwin.schemas import AtomicLevel, SourceRecord, Transition

from .dataset_assembly import assemble_atomic_dataset
from .models import AssetRecord, DatasetManifest, QualityReport
from .registry import default_root, write_text_atomic


class DatasetBuilder:
    """Freeze source versions, gate data classes and validate existing CR dataset contracts."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = default_root(root)

    def _asset_checksum(self, asset: AssetRecord) -> str:
        parts = [
            f"{file.path}:{file.sha256}:{file.exists}"
            for file in sorted(asset.files, key=lambda item: item.path)
        ]
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


    def assemble_atomic_dataset(
        self,
        *,
        snapshot_id: str,
        sources: tuple[SourceRecord, ...],
        species: tuple[KineticSpecies, ...],
        levels: tuple[AtomicLevel, ...],
        transitions: tuple[Transition, ...],
        kinetic_processes: tuple[KineticProcess, ...],
        mappings: tuple[LevelMapping, ...] = (),
        level_metadata: tuple[KineticLevelMetadata, ...] = (),
    ) -> tuple[AtomicKineticDataset, dict[str, Any]]:
        dataset = assemble_atomic_dataset(
            snapshot_id=snapshot_id,
            sources=sources,
            species=species,
            levels=levels,
            transitions=transitions,
            kinetic_processes=kinetic_processes,
            mappings=mappings,
            level_metadata=level_metadata,
        )
        return dataset, self.validate_atomic_dataset(dataset)

    def evaluate_selection(
        self,
        *,
        mode: str,
        assets: list[AssetRecord],
        quality_by_asset: dict[str, QualityReport],
        conflicts: list[dict[str, Any]],
    ) -> dict[str, Any]:
        reasons: list[str] = []
        if mode not in ("strict", "research_scenario"):
            raise ValueError(f"unsupported dataset mode: {mode}")
        for asset in assets:
            report = quality_by_asset.get(asset.asset_id)
            if report is None:
                reasons.append(f"missing quality report: {asset.asset_id}")
                continue
            if any(not file.exists for file in asset.files):
                reasons.append(f"missing file: {asset.asset_id}")
            if mode == "strict":
                if report.state not in ("research_usable", "formal_admission", "verified"):
                    reasons.append(f"strict rejects unqualified asset state={report.state}: {asset.asset_id}")
                if asset.layer in ("theory_raw", "normalized_candidate") and report.state not in (
                    "formal_admission",
                    "verified",
                ):
                    reasons.append(f"strict rejects unverified candidate layer={asset.layer}: {asset.asset_id}")
                if any("production_admission" in str(item) for item in asset.limitations):
                    pass
        if mode == "strict" and conflicts:
            reasons.append(f"strict rejects {len(conflicts)} unresolved missing/conflict item(s)")
        allowed = (mode == "research_scenario") or not reasons
        return {"mode": mode, "allowed": allowed, "reasons": reasons, "asset_count": len(assets)}

    def build_manifest(
        self,
        *,
        dataset_id: str,
        dataset_version: str,
        mode: str,
        assets: list[AssetRecord],
        quality_by_asset: dict[str, QualityReport],
        state_set: tuple[str, ...],
        process_groups: tuple[str, ...],
        missing_or_conflicts: list[dict[str, Any]],
        scenario_options: dict[str, Any],
        temperature_domain_eV: tuple[float, float],
        density_domain_m3: tuple[float, float],
        ar3_boundary_scheme: str,
        rationale: str,
    ) -> tuple[DatasetManifest, dict[str, Any]]:
        decision = self.evaluate_selection(
            mode=mode, assets=assets, quality_by_asset=quality_by_asset, conflicts=missing_or_conflicts
        )
        if not decision["allowed"]:
            raise ValueError("dataset selection rejected: " + "; ".join(decision["reasons"]))
        frozen_assets = {asset.asset_id: self._asset_checksum(asset) for asset in sorted(assets, key=lambda a: a.asset_id)}
        canonical_payload = {
            "dataset_id": dataset_id,
            "dataset_version": dataset_version,
            "mode": mode,
            "state_set": list(state_set),
            "process_groups": list(process_groups),
            "frozen_assets": frozen_assets,
            "missing_or_conflicts": missing_or_conflicts,
            "scenario_options": scenario_options,
            "temperature_domain_eV": list(temperature_domain_eV),
            "density_domain_m3": list(density_domain_m3),
            "ar3_boundary_scheme": ar3_boundary_scheme,
            "rationale": rationale,
        }
        checksum = hashlib.sha256(
            json.dumps(canonical_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        manifest = DatasetManifest(
            dataset_id=dataset_id,
            dataset_version=dataset_version,
            mode=mode,  # type: ignore[arg-type]
            state_set=state_set,
            process_groups=process_groups,
            source_assets=tuple(frozen_assets.keys()),
            frozen_assets=frozen_assets,
            missing_or_conflicts=tuple(missing_or_conflicts),
            rationale=rationale,
            scenario_options=scenario_options,
            temperature_domain_eV=temperature_domain_eV,
            density_domain_m3=density_domain_m3,
            ar3_boundary_scheme=ar3_boundary_scheme,
            checksum=checksum,
            production_admission=False,
        )
        return manifest, decision

    def write_manifest(self, manifest: DatasetManifest, path: Path) -> str:
        write_text_atomic(path, json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def validate_atomic_dataset(self, dataset: AtomicKineticDataset) -> dict[str, Any]:
        levels = dataset.snapshot.levels
        transitions = dataset.snapshot.transitions
        processes = dataset.processes
        level_ids = [level.level_id for level in levels]
        transition_ids = [transition.transition_id for transition in transitions]
        process_ids = [process.process_id for process in processes]
        effective_mixed = any(process.quantity == "effective_cr_rate" for process in processes)
        return {
            "schema_version": dataset.schema_version,
            "origin": dataset.origin,
            "snapshot_id": dataset.snapshot.snapshot_id,
            "level_count": len(levels),
            "transition_count": len(transitions),
            "kinetic_process_count": len(processes),
            "unique_level_ids": len(set(level_ids)) == len(level_ids),
            "unique_transition_ids": len(set(transition_ids)) == len(transition_ids),
            "unique_process_ids": len(set(process_ids)) == len(process_ids),
            "effective_coefficients_mixed_with_explicit": effective_mixed,
            "species": [species.species_id for species in dataset.species],
            "production_admission": False,
        }
