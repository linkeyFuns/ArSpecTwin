"""Minimal Python/CLI workbench for Atomic Data Hub v1.0."""
# ruff: noqa: E501

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .adapters import parse_asset
from .catalog import AtomicCatalog
from .dataset_builder import DatasetBuilder
from .fac_backend import FacBackend, validate_task
from .gaps import GapAnalyzer
from .literature import LiteratureRegistry
from .models import FacTaskConfig
from .quality import QualityGate, quality_summary
from .registry import SourceRegistry, default_root
from .resources import ResourceCatalog


class DataWorkbench:
    """Single lightweight entry point for inventory, catalog, quality, gaps, FAC and datasets."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = default_root(root)
        self.registry = SourceRegistry(self.root)
        self.resource_catalog = ResourceCatalog(self.root)
        self.literature_registry = LiteratureRegistry(self.root)
        self.gate = QualityGate()
        self.backend = FacBackend(self.root)
        self.gaps = GapAnalyzer(self.root)
        self.builder = DatasetBuilder(self.root)

    def inventory(self) -> dict[str, Any]:
        return {
            "schema_version": "atomic-data-hub-inventory/1.0.0",
            "scope": "Ar I / Ar II CR closed loop; Ar III only closed charge-exchange boundary; no high-charge/ML/inversion/instrument expansion",
            "research_only": True,
            "production_admission": False,
            "core_modules": {
                "SourceRegistry": "src/arspectwin/atomic/data_hub/registry.py",
                "DataAdapter_and_models": "src/arspectwin/atomic/data_hub/adapters.py + models.py",
                "AtomicCatalog": "src/arspectwin/atomic/data_hub/catalog.py",
                "QualityGate": "src/arspectwin/atomic/data_hub/quality.py",
                "ComputeBackend_FAC": "src/arspectwin/atomic/data_hub/fac_backend.py",
                "GapAnalyzer": "src/arspectwin/atomic/data_hub/gaps.py",
                "DatasetBuilder": "src/arspectwin/atomic/data_hub/dataset_builder.py",
                "DataWorkbench_CLI": "src/arspectwin/atomic/data_hub/workbench.py + __main__.py",
            },
            "reused_existing_assets_and_code": {
                "local_data_index": "docs/AKD_LOCAL_DATA_INTAKE_INDEX.json",
                "manifests": "data/manifests/*.yaml",
                "atomic_parsers": "src/arspectwin/atomic/{nist,lxcat,adf_parsers}.py + scripts/akd_open_adas_research.py",
                "kinetic_contracts": "src/arspectwin/atomic/kinetic_data.py + src/arspectwin/kinetics/system.py",
                "cr_research_baseline": "scripts/run_akd19_23_cr_full_research.py",
                "unified_research_model": "scripts/ar_i_ii_cr_model.py",
                "fac_external_env": "WSL2 $HOME/akd-fac (FAC 1.1.5 pfac), existing outputs under outputs/akd01-akd07/fac",
                "recomb_closure_scripts": "scripts/run_akd40_recombination_closure.py + run_akd41_rr_dr_decomposition.py",
                "book_resource_registry": "data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml + src/arspectwin/atomic/data_hub/resources.py",
                "literature_backfill_registry": "data/manifests/adh13_literature_resources_v1.0.0.yaml + src/arspectwin/atomic/data_hub/literature.py",
                "4d4f_fac_scripts": "scripts/run_akd42_ar1_ar2_crosschecks.py + run_akd43_ar2_4d4f_487p99.py",
            },
            "migration_map": [
                {"existing": "docs/AKD_LOCAL_DATA_INTAKE_INDEX.json + data/manifests", "hub": "SourceRegistry", "action": "register metadata/hashes; no moving raw files"},
                {"existing": "NIST/LXCat/ADF04/ADF07/ADF11/NIFS/FAC parsers", "hub": "adapters.NormalizedBundle", "action": "wrap and preserve source mapping/units; no parser rewrite of frozen contracts"},
                {"existing": "AKD-12 candidate CSV/JSON", "hub": "AtomicCatalog layer=normalized_candidate", "action": "register and query; raw/derived restricted data stay local"},
                {"existing": "outputs/akd01-akd07/fac + scripts/fac_inputs", "hub": "FacBackend", "action": "add controlled config/run/import/status/cancel wrapper"},
                {"existing": "AKD-23 53-state AtomicKineticDataset", "hub": "DatasetBuilder layer=frozen_cr_dataset", "action": "preserve, reproduce and freeze checksum in new manifest"},
                {"existing": "AKD-47..56 unified closure", "hub": "GapAnalyzer + DatasetBuilder research_scenario", "action": "promote fixed-priority gap matrix and explicit scenarios"},
            ],
            "principles": [
                "no parallel solver or parallel atomic-data system",
                "no moving/renaming frozen artifacts; no change to physical results",
                "effective ADF11 coefficients remain separate from state-resolved processes",
                "missing/conflicting data never silently zero-filled or fabricated",
                "raw/restricted/local data never tracked or uploaded",
                "independent review remains pending and is not auto-marked by scripts",
            ],
        }

    def build_catalog(self, catalog_path: Path | None = None) -> tuple[AtomicCatalog, dict[str, Any]]:
        path = catalog_path or (self.root / "data/catalog/atomic_data_hub_catalog.json")
        catalog = AtomicCatalog(path)
        summary = catalog.build(self.registry, self.gate)
        return catalog, summary

    def quality_report(self) -> dict[str, Any]:
        rows = []
        reports = {}
        for asset in self.registry.all_assets():
            bundle = parse_asset(self.root, asset)
            report = self.gate.evaluate(asset, bundle)
            reports[asset.asset_id] = report
            rows.append(quality_summary(report, bundle))
        return {
            "asset_count": len(rows),
            "summary": {
                state: sum(1 for row in rows if row["state"] == state)
                for state in sorted({str(row["state"]) for row in rows})
            },
            "rows": rows,
            "missing_files": self.registry.missing_files(),
        }

    def literature_sources(
        self,
        *,
        kind: str | None = None,
        access_status: str | None = None,
        integration_state: str | None = None,
    ) -> dict[str, Any]:
        rows = []
        for source in self.literature_registry.query(
            kind=kind,
            access_status=access_status,
            integration_state=integration_state,
        ):
            item = source.to_dict()
            if source.local_reference is not None:
                path = self.root / source.local_reference
                item["local_file_exists"] = path.is_file()
            rows.append(item)
        return {
            "summary": self.literature_registry.summary(),
            "query": {
                "kind": kind,
                "access_status": access_status,
                "integration_state": integration_state,
                "result_count": len(rows),
            },
            "rows": rows,
        }

    def status(self, catalog_path: Path | None = None) -> dict[str, Any]:
        path = catalog_path or (self.root / "data/catalog/atomic_data_hub_catalog.json")
        catalog = AtomicCatalog(path)
        catalog.load()
        catalog_summary = catalog.summary(self.registry)
        resources_summary = self.resource_catalog.summary()
        literature_summary = self.literature_registry.summary()
        gaps = self.gap_analysis()
        priority_counts: dict[str, int] = {}
        status_counts: dict[str, int] = {}
        for gap in gaps["gaps"]:
            priority_counts[gap["priority"]] = priority_counts.get(gap["priority"], 0) + 1
            status_counts[gap["current_status"]] = status_counts.get(gap["current_status"], 0) + 1
        return {
            "hub_version": "atomic-data-hub/1.0.0",
            "scope": "Ar I / Ar II research CR closed loop; Ar III closed boundary",
            "research_only": True,
            "production_admission": False,
            "catalog": {
                "path": str(path),
                "asset_count": catalog_summary["asset_count"],
                "states": catalog_summary["states"],
                "layers": catalog_summary["layers"],
                "adapters": catalog_summary["adapters"],
                "missing_files": catalog_summary["missing_files"],
            },
            "external_resources": {
                "manifest_path": resources_summary["manifest_path"],
                "checked_date": resources_summary["checked_date"],
                "resource_count": resources_summary["resource_count"],
                "access_status_counts": resources_summary["access_status_counts"],
                "integration_state_counts": resources_summary["integration_state_counts"],
            },
            "literature_sources": {
                "manifest_path": literature_summary["manifest_path"],
                "source_count": literature_summary["source_count"],
                "kind_counts": literature_summary["kind_counts"],
                "access_status_counts": literature_summary["access_status_counts"],
                "integration_state_counts": literature_summary["integration_state_counts"],
            },
            "gap_analysis": {
                "gap_count": gaps["gap_count"],
                "priority_counts": priority_counts,
                "status_counts": status_counts,
                "no_parameterized_rates_from_gaps": gaps["no_parameterized_rates_from_gaps"],
            },
            "data_closure": {
                "mathematical_numerical_closure": "CLOSED for tested research scope (AKD-47..56)",
                "data_closure": "NOT CLOSED: low-charge state-resolved Ar II->Ar I RR/DR/cascade; excited-state Ar II 4D/4F and Ar I 4s/4p absolute ionization; no-A/mapping conflicts",
                "physical_credibility": "CONDITIONAL: research scenarios only",
                "experimental_validation": "OPEN (no E4-E6 licensed data)",
                "independent_review": "OPEN_PENDING (not auto-marked; bind commit and run ID)",
            },
            "next_actions": [
                "manual browser check of NIFS new AMDIS REC/ION and IAEA AMDIS access/license",
                "search OPEN-ADAS state-resolved recombination availability without duplicate request",
                "human-review ADH-12 ALADDIN/IEEJ ground-ionization source scenarios before any baseline inclusion",
                "resolve Ar I 4p mapping and absolute FAC .cir unit approval",
                "run fresh read-only review on a fixed commit and run ID",
            ],
        }

    def external_resources(
        self,
        *,
        access_status: str | None = None,
        integration_state: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        rows = []
        existing_ids = {asset.asset_id for asset in self.registry.all_assets()}
        for resource in self.resource_catalog.query(
            access_status=access_status,
            integration_state=integration_state,
            category=category,
        ):
            item = resource.to_dict()
            item["linked_assets_present"] = [aid for aid in resource.linked_asset_ids if aid in existing_ids]
            item["linked_assets_missing"] = [aid for aid in resource.linked_asset_ids if aid not in existing_ids]
            rows.append(item)
        return {
            "summary": self.resource_catalog.summary(),
            "query": {
                "access_status": access_status,
                "integration_state": integration_state,
                "category": category,
                "result_count": len(rows),
            },
            "rows": rows,
        }

    def gap_analysis(self, impacts: dict[str, Any] | None = None) -> dict[str, Any]:
        analyzer = GapAnalyzer(self.root, impacts)
        matrix = analyzer.build_matrix()
        configs = analyzer.generate_fac_configs()
        gap_candidates = {
            item.gap_id: [
                {
                    "resource_id": resource.resource_id,
                    "book_name": resource.book_name,
                    "access_status": resource.access_status,
                    "integration_state": resource.integration_state,
                    "current_url": resource.current_url,
                    "recommended_action": resource.recommended_action,
                }
                for resource in self.resource_catalog.for_gap(item.gap_id)
            ]
            for item in matrix
        }
        return {
            "gap_count": len(matrix),
            "gaps": [item.to_dict() for item in matrix],
            "generated_fac_configs": {key: value.to_dict() for key, value in configs.items()},
            "unsupported_capabilities": analyzer.unsupported_capabilities(),
            "external_resource_candidates": gap_candidates,
            "no_parameterized_rates_from_gaps": True,
        }

    def run_fac(self, config: FacTaskConfig, *, force: bool = False, timeout_s: int = 600) -> dict[str, Any]:
        validate_task(config)
        result = self.backend.run(config, force=force, timeout_s=timeout_s)
        return result.to_dict()


def _parse_task_json(path: Path) -> FacTaskConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return FacTaskConfig(
        task_id=str(raw["task_id"]),
        calc_type=raw["calc_type"],
        species=raw["species"],
        configs={str(k): str(v) for k, v in raw["configs"].items()},
        lower_groups=tuple(str(v) for v in raw["lower_groups"]),
        upper_groups=tuple(str(v) for v in raw["upper_groups"]),
        temperatures_eV=tuple(float(v) for v in raw["temperatures_eV"]),
        output_prefix=str(raw["output_prefix"]),
        mode=raw.get("mode", "local_wsl"),
        existing_directory=raw.get("existing_directory"),
        notes=tuple(str(v) for v in raw.get("notes", [])),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Atomic Data Hub v1.0 lightweight workbench (research-only)")
    parser.add_argument("--root", default=None, help="repository root (defaults to cwd/package root)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inventory")
    catalog_parser = sub.add_parser("catalog")
    catalog_parser.add_argument("--action", choices=["build", "query"], default="build")
    catalog_parser.add_argument("--catalog-path", default=None)
    catalog_parser.add_argument("--species", default=None)
    catalog_parser.add_argument("--process", default=None)
    catalog_parser.add_argument("--source", default=None)
    catalog_parser.add_argument("--quality-state", default=None)
    catalog_parser.add_argument("--layer", default=None)
    catalog_parser.add_argument("--category", default=None)
    sub.add_parser("quality")
    sub.add_parser("status")
    sub.add_parser("gaps")
    res_parser = sub.add_parser("resources")
    res_parser.add_argument("--access-status", default=None)
    res_parser.add_argument("--integration-state", default=None)
    res_parser.add_argument("--category", default=None)
    env_parser = sub.add_parser("fac-env")
    env_parser.add_argument("--root", default=None)
    run_parser = sub.add_parser("fac-run")
    run_parser.add_argument("--task-json", required=True)
    run_parser.add_argument("--force", action="store_true")
    run_parser.add_argument("--timeout-s", type=int, default=600)
    status_parser = sub.add_parser("fac-status")
    status_parser.add_argument("--task-json", required=True)
    cancel_parser = sub.add_parser("fac-cancel")
    cancel_parser.add_argument("--task-json", required=True)
    args = parser.parse_args(argv)
    workbench = DataWorkbench(Path(args.root) if getattr(args, "root", None) else None)
    if args.command == "inventory":
        print(json.dumps(workbench.inventory(), ensure_ascii=False, indent=2))
    elif args.command == "catalog":
        path = Path(args.catalog_path) if args.catalog_path else None
        if args.action == "build":
            _, summary = workbench.build_catalog(path)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            catalog_path = path or (workbench.root / "data/catalog/atomic_data_hub_catalog.json")
            catalog = AtomicCatalog(catalog_path)
            catalog.load()
            rows = catalog.query(
                species=args.species,
                process=args.process,
                source=args.source,
                quality_state=args.quality_state,
                layer=args.layer,
                category=args.category,
            )
            print(json.dumps({"count": len(rows), "rows": rows}, ensure_ascii=False, indent=2))
    elif args.command == "quality":
        print(json.dumps(workbench.quality_report(), ensure_ascii=False, indent=2))
    elif args.command == "literature":
        print(
            json.dumps(
                workbench.literature_sources(
                    kind=args.kind,
                    access_status=args.access_status,
                    integration_state=args.integration_state,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    elif args.command == "status":
        print(json.dumps(workbench.status(), ensure_ascii=False, indent=2))
    elif args.command == "gaps":
        print(json.dumps(workbench.gap_analysis(), ensure_ascii=False, indent=2))
    elif args.command == "resources":
        print(
            json.dumps(
                workbench.external_resources(
                    access_status=args.access_status,
                    integration_state=args.integration_state,
                    category=args.category,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    elif args.command == "fac-env":
        print(json.dumps(workbench.backend.check_env(), ensure_ascii=False, indent=2))
    elif args.command == "fac-run":
        task = _parse_task_json(Path(args.task_json))
        print(json.dumps(workbench.run_fac(task, force=args.force, timeout_s=args.timeout_s), ensure_ascii=False, indent=2))
    elif args.command == "fac-status":
        task = _parse_task_json(Path(args.task_json))
        print(json.dumps(workbench.backend.task_status(task), ensure_ascii=False, indent=2))
    elif args.command == "fac-cancel":
        task = _parse_task_json(Path(args.task_json))
        print(json.dumps(workbench.backend.cancel(task), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
