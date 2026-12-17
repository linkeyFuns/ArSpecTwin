"""Deterministic V0.8-R0 architecture baseline audit and inventory generator/checker.

Read-only with respect to production code, raw/processed data, and frozen artifacts.
Generates or verifies compact machine-readable inventories under ``docs/v08_r0/`` and
optionally executes single-factor numerical verification of A03 and A04 when local
NIST ASD exports are available.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from importlib.util import resolve_name
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "docs" / "v08_r0"
FROZEN_CONTRACT_V2_REL = "src/arspectwin/spectra/contract_v2.py"
EXPECTED_CONTRACT_V2_BLOB = "7a450905fba892d1a7f920458a69256384c46160"
MAX_INVENTORY_TOTAL_BYTES = 1_000_000

REMOVED_V03_IMPORTS: set[tuple[str, str]] = {
    ("arspectwin.experiment", "arspectwin.instrument"),
    ("arspectwin.instrument", "arspectwin.experiment"),
    ("arspectwin.instrument", "arspectwin.infer"),
    ("arspectwin.kinetics", "arspectwin.learn"),
    ("arspectwin.kinetics", "arspectwin.platform"),
    ("arspectwin.spectra", "arspectwin.forward"),
    ("arspectwin.spectra", "arspectwin.instrument"),
}
V03_FORWARD_PACKAGES = ("atomic", "common", "instrument", "kinetics", "simulate", "spectra")
LEGACY_FORWARD_IMPORT = ("arspectwin.spectra.forward", "arspectwin.forward")

# Target L0-L6 layer assignment for top-level packages.
PACKAGE_TARGET_LAYER: dict[str, tuple[str, int]] = {
    "arspectwin": ("L0", 0),
    "arspectwin.schemas": ("L0", 0),
    "arspectwin.atomic": ("L0", 0),
    "arspectwin.common": ("L0", 0),
    "arspectwin.atomic_io": ("L0", 0),
    "arspectwin.kinetics": ("L1", 1),
    "arspectwin.spectra": ("L2/L3", 2),
    "arspectwin.instrument": ("L4", 4),
    "arspectwin.experiment": ("L4", 4),
    "arspectwin.infer": ("L5", 5),
    "arspectwin.identifiability": ("L5", 5),
    "arspectwin.learn": ("L5", 5),
    "arspectwin.datasets": ("L5", 5),
    "arspectwin.gates": ("L5", 5),
    "arspectwin.review": ("L5", 5),
    "arspectwin.forward": ("L6", 6),
    "arspectwin.sr430_forward": ("L6", 6),
    "arspectwin.simulate": ("L6", 6),
    "arspectwin.run": ("L6", 6),
    "arspectwin.portable": ("L6", 6),
    "arspectwin.platform": ("L6", 6),
    "arspectwin.desktop": ("L6", 6),
    "arspectwin.cli": ("L6", 6),
    "arspectwin.web": ("L6", 6),
    "arspectwin.verify": ("L6", 6),
    "backend": ("L6", 6),
}


def git_blob_sha1(path: Path) -> str:
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def _import_targets(node: ast.AST, package: str) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        base = "." * node.level + (node.module or "")
        base = resolve_name(base, package) if node.level else base
        return [base, *(f"{base}.{alias.name}" for alias in node.names)]
    return []


def _package_key(name: str) -> str:
    if name.startswith("arspectwin."):
        return ".".join(name.split(".")[:2])
    return name.partition(".")[0]


def _reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    seen: set[str] = set()
    pending = [start]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(graph[node] - seen)
    return seen


def _cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    remaining = set(graph)
    result: list[list[str]] = []
    while remaining:
        start = min(remaining)
        component = {node for node in _reachable(graph, start) if start in _reachable(graph, node)}
        remaining -= component
        if len(component) > 1:
            result.append(sorted(component))
    return result


def scan_dependencies() -> dict[str, Any]:
    modules: dict[str, Path] = {}
    for base in (ROOT / "src", ROOT):
        directory = base / ("arspectwin" if base.name == "src" else "backend")
        for path in sorted(directory.rglob("*.py")):
            parts = path.relative_to(base).with_suffix("").parts
            name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            modules[name] = path

    module_edges: dict[str, set[str]] = {name: set() for name in modules}
    package_edges: dict[str, set[str]] = {_package_key(name): set() for name in modules}
    locations: dict[tuple[str, str], set[str]] = defaultdict(set)
    legacy_forward_locations: set[str] = set()

    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(path.read_bytes())):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            targets = set(_import_targets(node, package)) & modules.keys()
            if isinstance(node, ast.ImportFrom):
                targets = {
                    target
                    for target in targets
                    if not any(other.startswith(target + ".") for other in targets)
                }
            for target in targets - {name}:
                location = f"{path.relative_to(ROOT).as_posix()}:{node.lineno}"
                if (name, target) == LEGACY_FORWARD_IMPORT:
                    legacy_forward_locations.add(location)
                    continue
                module_edges[name].add(target)
                edge = (_package_key(name), _package_key(target))
                if edge[0] != edge[1]:
                    package_edges[edge[0]].add(edge[1])
                    locations[edge].add(location)

    pkg_cycles = _cycles(package_edges)
    mod_cycles = _cycles(module_edges)
    scc_members = {pkg for comp in pkg_cycles for pkg in comp}

    v03_forbidden = (
        REMOVED_V03_IMPORTS
        | {(f"arspectwin.{name}", "backend") for name in V03_FORWARD_PACKAGES}
        | {("arspectwin.forward", "backend")}
    )

    classified_edges: list[dict[str, Any]] = []
    violation_edges: list[dict[str, Any]] = []
    for (src_pkg, dst_pkg), refs in sorted(locations.items()):
        src_layer, src_rank = PACKAGE_TARGET_LAYER.get(src_pkg, ("UNKNOWN", 99))
        dst_layer, dst_rank = PACKAGE_TARGET_LAYER.get(dst_pkg, ("UNKNOWN", 99))
        in_scc = src_pkg in scc_members and dst_pkg in scc_members
        if src_rank < dst_rank:
            status = "upward_layer_violation"
        elif in_scc:
            status = "legacy_package_scc_member"
        elif src_rank == dst_rank:
            status = "same_layer_peer"
        elif src_rank == 6:
            status = "l6_orchestration_downward"
        else:
            status = "allowed_downward"
        record = {
            "source": src_pkg,
            "target": dst_pkg,
            "source_target_layer": src_layer,
            "target_target_layer": dst_layer,
            "site_count": len(refs),
            "example_site": min(refs),
            "classification": status,
        }
        classified_edges.append(record)
        if status in ("upward_layer_violation", "legacy_package_scc_member"):
            violation_edges.append(record)

    return {
        "schema_version": "v08-r0-dependency-baseline/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "module_count": len(modules),
        "package_edge_count": len(locations),
        "v03_check_forbidden_count": len(v03_forbidden),
        "v03_check_violations": sorted(v03_forbidden & locations.keys()),
        "legacy_forward_exports": sorted(legacy_forward_locations),
        "package_cycles": pkg_cycles,
        "module_cycles": mod_cycles,
        "l0_l6_nonconforming_or_scc_edge_count": len(violation_edges),
        "l0_l6_nonconforming_or_scc_edges": violation_edges,
        "missing_automated_gates": [
            "L0 (schemas/atomic/common/atomic_io) -> L1..L6 prohibition",
            "L1 (kinetics) -> L2..L6 prohibition (currently only learn/platform blocked)",
            "L2/L3 (spectra) -> L4..L6 prohibition (currently only instrument/forward blocked)",
            (
                "L4 (instrument/experiment) -> L5..L6 prohibition (currently only "
                "instrument->infer blocked)"
            ),
            (
                "L5 (infer/identifiability/learn/datasets) -> L6 "
                "(simulate/platform/cli/backend) prohibition"
            ),
            (
                "6-package SCC debt ceiling & ratchet "
                "(datasets/identifiability/infer/learn/platform/simulate)"
            ),
            "backend -> non-L6 private helpers guard & zero new module cycles gate",
        ],
        "all_package_edges": classified_edges,
    }


def _count_files(path: Path, pattern: str = "*") -> int:
    if not path.exists():
        return 0
    return sum(1 for p in path.rglob(pattern) if p.is_file() and "__pycache__" not in p.parts)


def build_module_inventory() -> dict[str, Any]:
    src_root = ROOT / "src" / "arspectwin"
    subpackage_counts: dict[str, int] = {}
    for entry in sorted(src_root.iterdir()):
        if entry.is_dir() and entry.name != "__pycache__":
            subpackage_counts[f"arspectwin.{entry.name}"] = _count_files(entry, "*.py")
    root_py = sorted(p.name for p in src_root.glob("*.py"))

    core_modules: list[dict[str, Any]] = [
        # L0
        {
            "module": "arspectwin.schemas",
            "path": "src/arspectwin/schemas.py",
            "scientific_role": (
                "Base StrictModel, AtomicSnapshot, AtomicLevel, Transition, "
                "WavelengthMedium, SourceRecord, RateSystem, PopulationSolution."
            ),
            "actual_layer": "L0",
            "target_layer": "L0",
            "inputs_outputs": "YAML/JSON/dict -> frozen validated Pydantic contracts",
            "public_entries": ["StrictModel", "AtomicSnapshot", "Transition", "WavelengthMedium"],
            "direct_callers": ["all arspectwin subpackages", "backend"],
            "data_model_sources": ["NIST ASD", "LXCat", "versioned YAML manifests"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["A06: lacks unified molecular/transient state base semantics"],
        },
        {
            "module": "arspectwin.atomic",
            "path": "src/arspectwin/atomic/",
            "scientific_role": (
                "SHA-256 verified atomic/cross-section I/O, NIST ASD TSV parser (Ar I/Ar "
                "II), LXCat parser, line selection."
            ),
            "actual_layer": "L0",
            "target_layer": "L0",
            "inputs_outputs": (
                "manifest YAML + raw NIST/LXCat files -> LoadedAtomicSnapshot / Transition tuples"
            ),
            "public_entries": [
                "load_atomic_snapshot",
                "snapshot_from_nist_asd_tsv",
                "match_line_selection",
                "file_sha256",
            ],
            "direct_callers": [
                "kinetics",
                "instrument",
                "experiment",
                "simulate",
                "infer",
                "backend",
            ],
            "data_model_sources": ["data/manifests/*.yaml", "data/raw/* (local read-only)"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Clean L0 boundary; only depends on schemas"],
        },
        {
            "module": "arspectwin.common",
            "path": "src/arspectwin/common/",
            "scientific_role": "Shared filesystem symlink/path safety and serialization helpers.",
            "actual_layer": "L0",
            "target_layer": "L0",
            "inputs_outputs": "Path -> validated local path",
            "public_entries": ["reject_linked_path"],
            "direct_callers": ["kinetics", "datasets", "backend"],
            "data_model_sources": ["none"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["None"],
        },
        # L1
        {
            "module": "arspectwin.kinetics.reduced",
            "path": "src/arspectwin/kinetics/reduced.py",
            "scientific_role": (
                "15-state Ar I Maxwellian reduced CR rate matrix assembly and steady-state "
                "population solver."
            ),
            "actual_layer": "L1",
            "target_layer": "L1",
            "inputs_outputs": (
                'ReducedCRTopology + RateCoefficientSnapshot + (Te, ne, n_Ar) -> '
                'PopulationSolution'
            ),
            "public_entries": ["simulate_reduced_cr", "assemble_temperature_node"],
            "direct_callers": [
                "simulate.m2",
                "simulate.m2_forward",
                "kinetics.transient_cr",
                "backend.m2_simulator",
            ],
            "data_model_sources": ["NIST ASD", "LXCat Puech", "NGFSRDW v0.2.0"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Module-level cycle with kinetics.closure"],
        },
        {
            "module": "arspectwin.kinetics.eedf",
            "path": "src/arspectwin/kinetics/eedf.py",
            "scientific_role": (
                "External non-Maxwellian EEDF cross-section averaging, detailed-balance "
                "reverse rates, dual onset policy (unreviewed)."
            ),
            "actual_layer": "L1",
            "target_layer": "L1",
            "inputs_outputs": (
                    'EEDFDistribution + cross-sections -> '
                    'forward/reverse rate coefficients'
                ),
            "public_entries": ["EEDFDistribution", "average_cross_section"],
            "direct_callers": [
                "simulate.m2_forward",
                "backend.m2_eedf_rates",
                "backend.m2_simulator",
            ],
            "data_model_sources": ["LXCat Puech", "NGFSRDW v0.2.0"],
            "is_authoritative": True,
            "lifecycle_class": "research_candidate",
            "architecture_issues": [
                "A05: unreviewed reverse-rate & onset physics must remain gated"
            ],
        },
        {
            "module": "arspectwin.kinetics.transient_cr",
            "path": "src/arspectwin/kinetics/transient_cr.py",
            "scientific_role": (
                "HiPIMS stiff transient 15-state Ar I CR ODE solver (Radau/BDF + analytic "
                "Jacobian + convex Metzler interpolation)."
            ),
            "actual_layer": "L1",
            "target_layer": "L1",
            "inputs_outputs": (
                "TransientPlasmaDrive + TabulatedMaxwellianRateProvider -> TransientCRSolution"
            ),
            "public_entries": [
                "solve_transient_cr",
                "build_maxwellian_transient_provider",
                "compare_transient_against_qss",
            ],
            "direct_callers": [
                "simulate.transient_sr430",
                "simulate.virtual_observation",
                "backend.transient_molecular_workbench",
            ],
            "data_model_sources": ["M2 15-state tabulated rates (1-5 eV)"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "A06: TransientCRSolution not unified with steady PopulationState / SceneSpectrum"
            ],
        },
        # L2 / L3
        {
            "module": "arspectwin.spectra.contract_v2",
            "path": "src/arspectwin/spectra/contract_v2.py",
            "scientific_role": (
                "FROZEN immutable SpectrumV2 contract (wavelength grid, medium, photon "
                "energy convention, spectral density unit)."
            ),
            "actual_layer": "L2",
            "target_layer": "L0/L2",
            "inputs_outputs": (
                    'raw radiance arrays + SpectralGridDeclaration -> '
                    'immutable SpectrumV2'
                ),
            "public_entries": ["SpectrumV2", "SpectralGridDeclaration", "spectrum_v2"],
            "direct_callers": ["spectra.*", "simulate.*", "backend.*"],
            "data_model_sources": ["Frozen blob 7a450905fba892d1a7f920458a69256384c46160"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Frozen source identity; do not modify bytes"],
        },
        {
            "module": "arspectwin.spectra.atomic",
            "path": "src/arspectwin/spectra/atomic.py",
            "scientific_role": (
                "Optically thin M1 Boltzmann atomic emission spectrum synthesis (explicit "
                "wavelength_medium)."
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": (
                "AtomicSnapshot + transitions + Boltzmann upper column + grid -> AtomicM1Spectrum"
            ),
            "public_entries": ["atomic_m1_spectrum"],
            "direct_callers": [
                "simulate.broadband_forward",
                "simulate.preview",
                "infer.m1_native_forward",
            ],
            "data_model_sources": ["NIST ASD"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "Default photon_energy_convention is legacy hc/lambda for replay compat"
            ],
        },
        {
            "module": "arspectwin.spectra.cr",
            "path": "src/arspectwin/spectra/cr.py",
            "scientific_role": (
                "Optically thin CR atomic emission spectrum from level number densities * "
                "line-of-sight."
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": (
                "AtomicSnapshot + population_by_level_m3 + LOS + grid -> AtomicCRSpectrum"
            ),
            "public_entries": ["atomic_cr_spectrum"],
            "direct_callers": [
                "simulate.m2_forward",
                "simulate.multispecies_scene",
                "simulate.transient_sr430",
                "backend.virtual_lab",
            ],
            "data_model_sources": ["NIST ASD", "CR populations"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "Called directly from backend/virtual_lab.py bypassing L6 scene service"
            ],
        },
        {
            "module": "arspectwin.spectra.broadening",
            "path": "src/arspectwin/spectra/broadening.py",
            "scientific_role": (
                "Thermal Doppler, natural, Lindholm-Foley van der Waals, and semi-empirical "
                "Stark broadening."
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": (
                "transitions + plasma T_g/n_Ar/n_e/T_e -> per-line Gaussian sigma & Lorentz HWHM"
            ),
            "public_entries": ["compute_physical_broadening", "thermal_doppler_sigma_m"],
            "direct_callers": ["simulate.broadband_forward", "backend.broadband_ar_i"],
            "data_model_sources": ["Kunze 2009 / Konjevic 1999 / Griem 1974"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["None"],
        },
        {
            "module": "arspectwin.spectra.continuum",
            "path": "src/arspectwin/spectra/continuum.py",
            "scientific_role": (
                'Electron-ion free-free bremsstrahlung and Biberman free-bound '
                'continuum emission.'
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": "wavelength grid + T_e/n_e/n_i/LOS -> continuum spectral density",
            "public_entries": ["electron_ion_continuum_spectrum"],
            "direct_callers": ["simulate.broadband_forward"],
            "data_model_sources": ["Rybicki & Lightman / Kunze 2009"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["None"],
        },
        {
            "module": "arspectwin.spectra.molecular_n2_sps",
            "path": "src/arspectwin/spectra/molecular_n2_sps.py",
            "scientific_role": (
                "N2 Second Positive System (C3Pi_u -> B3Pi_g, v'=0) Hund case (b) "
                "spin-summed molecular emission."
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": (
                'N2 catalog YAML + T_rot + N_upper_v0 + grid -> '
                'MolecularBandSpectrum (SpectrumV2)'
            ),
            "public_entries": ["load_n2_sps_catalog", "synthesize_n2_sps_spectrum"],
            "direct_callers": [
                "simulate.multispecies_scene",
                "backend.transient_molecular_workbench",
                "backend.virtual_lab",
            ],
            "data_model_sources": [
                "configs/models/n2_sps_v0_minimal_v0.1.0.yaml (Huber-Herzberg / Gilmore 1992)"
            ],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "A06: not wrapped in SceneSpectrum; A05: valid for fixed Gaussian FWHM >= 0.25 nm"
            ],
        },
        {
            "module": "arspectwin.spectra.molecular_n2_reference",
            "path": "src/arspectwin/spectra/molecular_n2_reference.py",
            "scientific_role": (
                "Exact 3x3 intermediate-coupling 3Pi triplet reference spectrum with Wigner "
                "3-j line strengths."
            ),
            "actual_layer": "L2",
            "target_layer": "L2",
            "inputs_outputs": (
                "N2 catalog + T_rot + N_upper_v0 + grid -> TripletReferenceSpectrum (SpectrumV2)"
            ),
            "public_entries": ["synthesize_n2_sps_triplet_reference"],
            "direct_callers": [
                "simulate.multispecies_scene",
                "backend.transient_molecular_workbench",
                "backend.virtual_lab",
            ],
            "data_model_sources": ["configs/models/n2_sps_v0_minimal_v0.1.0.yaml"],
            "is_authoritative": True,
            "lifecycle_class": "independent_reference",
            "architecture_issues": [
                (
                    "A01: exposed as peer species_mode='n2_triplet' instead of molecular "
                    "fine-structure option"
                )
            ],
        },
        {
            "module": "arspectwin.spectra.transfer",
            "path": "src/arspectwin/spectra/transfer.py",
            "scientific_role": (
                "Uniform slab radiative transfer operator I_out = I_in exp(-tau) + I_thin * "
                "[-expm1(-tau)/tau]."
            ),
            "actual_layer": "L3",
            "target_layer": "L3",
            "inputs_outputs": (
                "thin spectral radiance + explicit optical_depth + grid/medium -> emergent "
                "spectral radiance"
            ),
            "public_entries": ["propagate_uniform_slab", "propagate_uniform_slab_on_grid"],
            "direct_callers": ["spectra.self_absorption", "forward"],
            "data_model_sources": ["Rybicki & Lightman Ch. 1"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Clean L3 primitive"],
        },
        {
            "module": "arspectwin.spectra.self_absorption",
            "path": "src/arspectwin/spectra/self_absorption.py",
            "scientific_role": (
                "Line-by-line optical depth tau(lambda) with stimulated emission and 4s "
                "metastable override."
            ),
            "actual_layer": "L3",
            "target_layer": "L3",
            "inputs_outputs": (
                "transitions + lower/upper densities + LOS + profiles -> tau(lambda) & "
                "emergent radiance"
            ),
            "public_entries": [
                "compute_uniform_slab_self_absorption",
                "apply_ar_i_4s_density_override",
            ],
            "direct_callers": ["simulate.broadband_forward"],
            "data_model_sources": ["Kunze 2009 / Thorne 1988"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["None"],
        },
        {
            "module": "arspectwin.spectra.forward",
            "path": "src/arspectwin/spectra/forward.py",
            "scientific_role": (
                    'Legacy compatibility re-export of '
                    'arspectwin.forward.forward_spectrum.'
                ),
            "actual_layer": "L2/L6-compat",
            "target_layer": "L6",
            "inputs_outputs": "re-exports forward_spectrum",
            "public_entries": ["forward_spectrum"],
            "direct_callers": ["legacy scripts/tests"],
            "data_model_sources": ["none"],
            "is_authoritative": False,
            "lifecycle_class": "compat_adapter",
            "architecture_issues": [
                "Reported separately as legacy_forward_exports in audit_package_imports.py"
            ],
        },
        # L4
        {
            "module": "arspectwin.instrument.general",
            "path": "src/arspectwin/instrument/general.py",
            "scientific_role": (
                "General array spectrometer twin (response, variable pseudo-Voigt ILSF, "
                "pixel integration, noise, ADC)."
            ),
            "actual_layer": "L4",
            "target_layer": "L4",
            "inputs_outputs": (
                "emergent spectrum + GeneralSpectrometerModel -> GeneralSpectrometerObservation"
            ),
            "public_entries": ["simulate_general_spectrometer"],
            "direct_callers": [
                "forward",
                "simulate.broadband_forward",
                "simulate.scene_observation",
                "simulate.preview",
            ],
            "data_model_sources": ["configs/instruments/*.yaml"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "4 non-equivalent array backends coexist "
                    "(full/uniform/analytic/affine); verified by tolerance audit"
                )
            ],
        },
        {
            "module": "arspectwin.instrument.sr430",
            "path": "src/arspectwin/instrument/sr430.py",
            "scientific_role": (
                "Synthetic SR430 scanning monochromator + PMT photon counting forward operator."
            ),
            "actual_layer": "L4",
            "target_layer": "L4",
            "inputs_outputs": (
                'emergent spectrum + ScanAxis + TimeBinSpec + SR430 config -> '
                'synthetic raw counts'
            ),
            "public_entries": ["predict_synthetic_sr430_counts", "SR430Configuration"],
            "direct_callers": [
                "sr430_forward",
                "simulate.scene_observation",
                "simulate.transient_sr430",
            ],
            "data_model_sources": ["SR430 manual / synthetic calibration"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Real E4 calibration remains PAUSED/BLOCKED"],
        },
        {
            "module": "arspectwin.instrument.virtual_twin",
            "path": "src/arspectwin/instrument/virtual_twin.py",
            "scientific_role": (
                "V0.8 parameterized virtual instrument config (ideal/parametric/calibrated, "
                "5 kinds, 19 TrackedParameter, Path B grating optics)."
            ),
            "actual_layer": "L4",
            "target_layer": "L4",
            "inputs_outputs": (
                "VirtualInstrumentConfig / GratingOpticsSpec -> capability assessment & "
                "derived optics"
            ),
            "public_entries": [
                "VirtualInstrumentConfig",
                "assess_instrument_capabilities",
                "derive_grating_optics",
                "builtin_virtual_instrument_presets",
            ],
            "direct_callers": [
                "simulate.virtual_observation",
                "backend.virtual_lab",
                "datasets.virtual_experiment_sweep",
            ],
            "data_model_sources": [
                "configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml (optional template)"
            ],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["Clean L4 contract; paired with L6 virtual_observation"],
        },
        {
            "module": "arspectwin.experiment",
            "path": "src/arspectwin/experiment/",
            "scientific_role": (
                "EXP-AR-v1.0.0 read-only experimental intake, calibration request, SR430 "
                "offline adapter & human approval contracts."
            ),
            "actual_layer": "L4",
            "target_layer": "L4",
            "inputs_outputs": (
                "read-only lab files + calibration manifests -> validated experimental "
                "observation/intake"
            ),
            "public_entries": ["HumanReviewRecord", "DatasetRole", "inspect_sr430_scan"],
            "direct_callers": [
                "gates",
                "infer.validation_gate",
                "sr430_forward",
                "backend.experiment_interface",
            ],
            "data_model_sources": [
                "EXP-AR-v1.0.0",
                "configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml",
            ],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "V07-A Stage 1-3 PAUSED/BLOCKED; clean isolation from instrument/"
            ],
        },
        # L5
        {
            "module": "arspectwin.infer.unified_problem",
            "path": "src/arspectwin/infer/unified_problem.py",
            "scientific_role": (
                "Unified inversion contract (ForwardModelIdentity, DiagnosticObservation, "
                "InferenceProblem, InferenceResult, Poisson/WLS/MAP)."
            ),
            "actual_layer": "L5",
            "target_layer": "L5",
            "inputs_outputs": "InferenceProblem + DiagnosticObservation -> InferenceResult",
            "public_entries": [
                "InferenceProblem",
                "DiagnosticObservation",
                "solve_inference_problem",
            ],
            "direct_callers": [
                "infer.scene_recovery",
                "backend.diagnostics_engine",
                "backend.transient_molecular_workbench",
            ],
            "data_model_sources": ["synthetic/experimental observations"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A11: infer package has 30 sites importing platform and 76 importing "
                    "simulate (6-package SCC)"
                )
            ],
        },
        {
            "module": "arspectwin.infer.validation_gate",
            "path": "src/arspectwin/infer/validation_gate.py",
            "scientific_role": (
                "Scientific evidence gate enforcing E4 calibration vs E5/E6 independent "
                "experimental validation separation."
            ),
            "actual_layer": "L5",
            "target_layer": "L5",
            "inputs_outputs": (
                    'ScientificValidationClaim + approval files -> '
                    'verified gate decision'
                ),
            "public_entries": ["validate_experimental_claim"],
            "direct_callers": ["infer.unified_problem"],
            "data_model_sources": ["EXP-AR HumanReviewRecord"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["None"],
        },
        {
            "module": "arspectwin.identifiability",
            "path": "src/arspectwin/identifiability/",
            "scientific_role": (
                "Local Fisher/SVD identifiability, virtual experiment design, and 6-axis "
                "virtual instrument sensitivity."
            ),
            "actual_layer": "L5",
            "target_layer": "L5",
            "inputs_outputs": (
                "forward model + nominal parameters -> Fisher matrix, effective rank, "
                "sensitivity diagnostics"
            ),
            "public_entries": [
                "analyze_scene_identifiability",
                "compare_virtual_experiments",
                "run_virtual_instrument_sensitivity_suite",
            ],
            "direct_callers": ["backend.diagnostics_engine", "datasets", "cli"],
            "data_model_sources": ["forward operators"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "A11: member of 6-package SCC (imports platform, simulate, learn)"
            ],
        },
        {
            "module": "arspectwin.datasets",
            "path": "src/arspectwin/datasets/",
            "scientific_role": (
                "Versioned synthetic sweeps, dual-axis virtual experiment datasets, leakage "
                "audit, ML diagnostic benchmarks, legacy archive views."
            ),
            "actual_layer": "L5/L6-mixed",
            "target_layer": "L5",
            "inputs_outputs": (
                "physical x instrument grids -> versioned dataset.npz + manifest + leakage report"
            ),
            "public_entries": [
                "run_synthetic_sweep",
                "run_virtual_experiment_sweep",
                "audit_dataset_leakage",
                "evaluate_v08_ml_benchmark",
            ],
            "direct_callers": ["learn", "cli", "scripts"],
            "data_model_sources": ["forward operators & saved runs"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A11: member of 6-package SCC; mixes L5 dataset contracts with L6 "
                    "browser/sweep orchestration"
                )
            ],
        },
        {
            "module": "arspectwin.learn",
            "path": "src/arspectwin/learn/",
            "scientific_role": (
                "Ridge/instrument-conditioned ML baselines, frozen predictors, evaluation "
                "protocol (bypass, never replaces physics)."
            ),
            "actual_layer": "L5",
            "target_layer": "L5",
            "inputs_outputs": "learning datasets -> Ridge models & evaluation reports",
            "public_entries": ["fit_ridge_baseline"],
            "direct_callers": ["datasets", "platform", "backend.m1_prediction"],
            "data_model_sources": ["synthetic recovery datasets"],
            "is_authoritative": True,
            "lifecycle_class": "research_candidate",
            "architecture_issues": [
                (
                    "A11: member of 6-package SCC; ML candidates have not passed "
                    "scientific admission gates"
                )
            ],
        },
        # L6 Core Orchestration
        {
            "module": "arspectwin.simulate.broadband_forward",
            "path": "src/arspectwin/simulate/broadband_forward.py",
            "scientific_role": (
                "Ar I / Ar II broadband forward calculation (Boltzmann neutral-gas or "
                "upper-column, A1 broadening, A2 self-absorption, A3 continuum)."
            ),
            "actual_layer": "L1/L2/L3/L6-mixed",
            "target_layer": "L6 (with L1/L2 helpers extracted)",
            "inputs_outputs": (
                "BroadbandForwardParameters + snapshots -> BroadbandSourceResult / "
                "BroadbandForwardResult"
            ),
            "public_entries": [
                "BroadbandForwardParameters",
                "calculate_vacuum_plasma_source",
                "calculate_native_vacuum_broadband_forward",
                "truncated_boltzmann_upper_column_density",
            ],
            "direct_callers": [
                "simulate.forward",
                "simulate.scene",
                "backend.broadband_ar_i",
                "backend.scene_lab",
                "backend.virtual_lab",
            ],
            "data_model_sources": ["NIST ASD Ar I / Ar II"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A03: default population_mode='boltzmann_neutral_gas' ignores "
                    "total_upper_column_density_m2"
                ),
                (
                    "A04: ar_ii_ion_fraction has dual physical meanings (density ratio vs "
                    "upper-col ratio) and gt=0.0 bound"
                ),
            ],
        },
        {
            "module": "arspectwin.simulate.scene",
            "path": "src/arspectwin/simulate/scene.py",
            "scientific_role": (
                "V0.5/V0.6 decoupled source synthesis (synthesize_scene), execution "
                "(execute_scene), and SceneCapabilities/SceneSpectrum."
            ),
            "actual_layer": "L6",
            "target_layer": "L3/L6",
            "inputs_outputs": "SceneSpec + DecoupledSourceInput -> SceneSpectrum / SceneResult",
            "public_entries": [
                "SceneSpec",
                "SceneCapabilities",
                "SceneSpectrum",
                "synthesize_scene",
                "execute_scene",
                "observe_scene",
            ],
            "direct_callers": [
                "backend.scene_lab",
                "backend.m2_simulator",
                "infer.scene_recovery",
                "datasets.synthetic_sweep",
            ],
            "data_model_sources": ["NIST ASD", "M2 CR/EEDF"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A02: SceneSpec requires observation literal even for pure instrument-free "
                    "synthesis"
                ),
                (
                    "A06: SceneCapabilities hardcodes supports_transient=False and omits "
                    "molecular/mixed/transient models"
                ),
            ],
        },
        {
            "module": "arspectwin.simulate.virtual_observation",
            "path": "src/arspectwin/simulate/virtual_observation.py",
            "scientific_role": (
                "V0.8 virtual instrument execution for steady SpectrumV2 and transient "
                "TransientCRSolution (5 instrument kinds)."
            ),
            "actual_layer": "L4/L6",
            "target_layer": "L4/L6",
            "inputs_outputs": (
                "SpectrumV2 or TransientCRSolution + VirtualInstrumentConfig -> "
                "VirtualObservationResult"
            ),
            "public_entries": [
                "observe_steady_spectrum_with_virtual_instrument",
                "observe_transient_solution_with_virtual_instrument",
                "VirtualObservationResult",
            ],
            "direct_callers": [
                "backend.virtual_lab",
                "datasets.virtual_experiment_sweep",
                "identifiability.virtual_instrument_sensitivity",
            ],
            "data_model_sources": ["Emergent spectra & virtual configs"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A09: transient PMT/ICCD rebuilds padded source grid internally; grid "
                    "provenance vs reference snapshot needs explicit coupling"
                ),
            ],
        },
        {
            "module": "arspectwin.simulate.multispecies_scene",
            "path": "src/arspectwin/simulate/multispecies_scene.py",
            "scientific_role": (
                "Optically thin prescribed-population Ar I + N2 SPS linear superposition "
                "with blend auditing."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "ArN2MixedSceneInput -> ArN2MixedSceneResult",
            "public_entries": ["synthesize_ar_n2_mixed_scene", "ArN2MixedSceneInput"],
            "direct_callers": ["backend.transient_molecular_workbench"],
            "data_model_sources": ["N2 SPS YAML + caller-supplied Ar snapshot"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["A06: separate result type outside SceneSpectrum"],
        },
        {
            "module": "arspectwin.simulate.forward",
            "path": "src/arspectwin/simulate/forward.py",
            "scientific_role": (
                'V0.3 typed dispatcher (execute_forward) across M1, M2, and '
                'BroadbandForwardInput.'
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "M1/M2/BroadbandForwardInput -> native forward result",
            "public_entries": ["execute_forward", "population_states"],
            "direct_callers": [
                "simulate.scene",
                "backend.m1_simulator",
                "backend.m2_simulator",
                "backend.broadband_ar_i",
            ],
            "data_model_sources": ["delegated"],
            "is_authoritative": True,
            "lifecycle_class": "compat_adapter",
            "architecture_issues": [
                (
                    "A07: parallel entry alongside forward_spectrum, execute_scene, "
                    "synthesize_scene, VirtualLabService"
                )
            ],
        },
        {
            "module": "arspectwin.forward",
            "path": "src/arspectwin/forward.py",
            "scientific_role": (
                "D6 RunSpec spectrum transfer + instrument forward helper (forward_spectrum)."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "spectrum + optical depth + spectrometer -> ForwardResult",
            "public_entries": ["forward_spectrum"],
            "direct_callers": [
                "run",
                "sr430_forward",
                "backend.routers.fit",
                "backend.routers.spectrum",
            ],
            "data_model_sources": ["RunSpec configs"],
            "is_authoritative": True,
            "lifecycle_class": "compat_adapter",
            "architecture_issues": [
                "A07: D6 legacy forward path parallel to scene/virtual_observation"
            ],
        },
        {
            "module": "arspectwin.run",
            "path": "src/arspectwin/run.py",
            "scientific_role": (
                "RunSpec schema, canonical JSON digest, artifact inventory, and run-once "
                "atomic persistence primitives."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "RunSpec + outputs -> manifest/receipt-bound run directory",
            "public_entries": ["RunSpec", "RunBlockedError"],
            "direct_callers": [
                "portable",
                "cli",
                "backend.runs",
                "backend.scene_lab",
                "backend.virtual_lab_runs",
            ],
            "data_model_sources": ["none"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A08: multiple custom manifest schemas across "
                    "broadband/scene_lab/virtual_lab/diagnostics"
                )
            ],
        },
        {
            "module": "arspectwin.platform",
            "path": "src/arspectwin/platform/",
            "scientific_role": (
                'Historical stdlib HTTP portals, M1/M2 archive readers, and local '
                'session runtime.'
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "saved M1/M2 reports -> HTML/JSON read-only portal views",
            "public_entries": ["m1_*", "m2_* archive readers"],
            "direct_callers": [
                "backend.m1_*",
                "backend.m2_*",
                "workflows/serve_*.py",
                "infer/simulate/identifiability (SCC debt)",
            ],
            "data_model_sources": ["local reports/"],
            "is_authoritative": False,
            "lifecycle_class": "legacy_archive",
            "architecture_issues": [
                "A11: imported back by L5 infer/identifiability and simulate (6-package SCC)"
            ],
        },
        {
            "module": "arspectwin.cli",
            "path": "src/arspectwin/cli.py",
            "scientific_role": "Typer CLI with 196 commands across 10 groups (4752 lines).",
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "CLI flags -> library/workflow execution",
            "public_entries": ["app (arspec)"],
            "direct_callers": ["user shell", "scripts"],
            "data_model_sources": ["delegated"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A07/A12: monolithic 4752-line CLI; ARCHITECTURE.md still cites 4550 "
                    "lines / 185 commands"
                )
            ],
        },
        # Backend Services (L6)
        {
            "module": "backend.virtual_lab",
            "path": "backend/virtual_lab.py",
            "scientific_role": (
                "V0.8-D/H unified virtual instrument lab service orchestrating 8 "
                "species_mode values, caching, and artifact export."
            ),
            "actual_layer": "L6 (contains L2/L6 glue)",
            "target_layer": "L6",
            "inputs_outputs": (
                "VirtualPhysicsRequest / VirtualObserveRequest -> cached SpectrumV2 & "
                "VirtualObserveResponse"
            ),
            "public_entries": [
                "VirtualLabService",
                "VirtualPhysicsRequest",
                "VirtualObserveRequest",
            ],
            "direct_callers": ["backend.routers.scene_lab"],
            "data_model_sources": [
                "NIST full vacuum Ar I/II",
                "N2 SPS YAML",
                "M2 CR/EEDF",
                "SR-500i profile",
            ],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                "A01: flat 8-value VirtualPhysicsMode mixes orthogonal scientific dimensions",
                (
                    "A03: total_upper_column_density_m2 ignored in default "
                    "boltzmann_neutral_gas branch yet hashed into physical_state_sha256"
                ),
                (
                    "A04: ar_ii_ion_fraction allows 0.0 in request but crashes "
                    "BroadbandForwardParameters (gt=0.0) outside try/except"
                ),
                "A06: wraps heterogeneous models in private _CachedPhysicsEntry",
                "A08: _PHYSICAL_FIELDS mixes output window bounds with physical state",
                (
                    "A13: implicit hardcoded neutral_argon_density_m3=1e20 & "
                    "ar_ii_excitation_temperature_eV=1.8"
                ),
                (
                    "A14: mixes level_energy_difference (Ar Boltzmann) with "
                    "LEGACY_PHOTON_ENERGY_CONVENTION (transient Ar I)"
                ),
            ],
        },
        {
            "module": "backend.scene_lab",
            "path": "backend/scene_lab.py",
            "scientific_role": "V0.5-B vacuum plasma scene + 7 array/SR430 preset service.",
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "SceneLabRequest -> SceneLabResult + run artifacts",
            "public_entries": ["SceneLabService"],
            "direct_callers": ["backend.routers.scene_lab"],
            "data_model_sources": ["NIST full vacuum Ar I/II"],
            "is_authoritative": False,
            "lifecycle_class": "compat_adapter",
            "architecture_issues": [
                (
                    "A07/A10: parallel Ar Boltzmann vacuum lab coexisting inside "
                    "SceneLab.tsx alongside VirtualLabService"
                )
            ],
        },
        {
            "module": "backend.broadband_ar_i",
            "path": "backend/broadband_ar_i.py",
            "scientific_role": (
                "Layer 1 & 2 broadband Ar I / Ar II (200-1100 nm AIR) discharge simulator "
                "(DCMS/HiPIMS presets, A1/A2/A3)."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": (
                    'BroadbandArIRunRequest -> pixel CSV, line ledger '
                    'CSV, NPZ, manifest'
                ),
            "public_entries": ["BroadbandArISimulatorService"],
            "direct_callers": ["backend.routers.broadband_ar_i", "scripts.check_forward_replay"],
            "data_model_sources": ["NIST ASD 200-1100 nm AIR Ar I (332) & Ar II (296)"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A07/A10: holds unique A1/A2/A3 (physical broadening, "
                    "self-absorption, continuum) not exposed in VirtualLabService"
                )
            ],
        },
        {
            "module": "backend.m1_simulator",
            "path": "backend/m1_simulator.py",
            "scientific_role": (
                'M1 12-line public-DB Boltzmann simulator & shared instrument '
                'preset/error helpers.'
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": "M1RunRequest -> M1SimulationResponse",
            "public_entries": ["M1SimulatorService"],
            "direct_callers": [
                "backend.routers.m1_simulator",
                "backend.broadband_ar_i",
                "backend.m2_simulator",
                "backend.virtual_lab",
            ],
            "data_model_sources": ["m1_reference_v0.1.0.yaml + 12-line selection"],
            "is_authoritative": True,
            "lifecycle_class": "compat_adapter",
            "architecture_issues": [
                "A07: shared error/preset helpers live inside M1 service module"
            ],
        },
        {
            "module": "backend.m2_simulator",
            "path": "backend/m2_simulator.py",
            "scientific_role": (
                "M2 15-state Maxwellian & EEDF CR public-DB simulator + "
                "synthesize_cr_source adapter for VirtualLabService."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": (
                    'M2RunRequest / M2EEDFCRRequest -> '
                    'M2SimulationResponse / SceneSpectrum'
                ),
            "public_entries": ["M2SimulatorService"],
            "direct_callers": [
                "backend.routers.m2_simulator",
                "backend.virtual_lab",
                "backend.transient_molecular_workbench",
            ],
            "data_model_sources": ["NIST + LXCat Puech + NGFSRDW v0.2.0"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A02: synthesize_cr_source hardcodes "
                    "observation='array_expected_counts' in SceneSpec"
                )
            ],
        },
        {
            "module": "backend.transient_molecular_workbench",
            "path": "backend/transient_molecular_workbench.py",
            "scientific_role": (
                "V07-D06 REST service for N2 SPS (with T_rot diagnostic), Ar/N2 blend (2 "
                "synthetic Ar lines), and HiPIMS transient CR."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": (
                "N2SPSRequest / ArN2Request / TransientHiPIMSRequest -> workbench JSON responses"
            ),
            "public_entries": ["TransientMolecularWorkbenchService"],
            "direct_callers": ["backend.routers.transient_molecular", "backend.virtual_lab"],
            "data_model_sources": [
                "configs/models/n2_sps_v0_minimal_v0.1.0.yaml",
                "2 synthetic UV Ar I lines",
                "M2 15-state rates",
            ],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": [
                (
                    "A05: hardcodes 2 synthetic UV Ar I lines (357.66/360.65 nm); A07: "
                    "directly invoked by VirtualLabService"
                )
            ],
        },
        {
            "module": "backend.diagnostics_engine",
            "path": "backend/diagnostics_engine.py",
            "scientific_role": (
                "V06-10 scientific diagnostics REST service (line ID, synthetic closure, "
                "Fisher/SVD, 6-class uncertainty, virtual design)."
            ),
            "actual_layer": "L6",
            "target_layer": "L6",
            "inputs_outputs": (
                "LineID / SyntheticStudy requests -> diagnostics JSON + receipt-bound artifacts"
            ),
            "public_entries": ["DiagnosticsEngineService"],
            "direct_callers": ["backend.routers.diagnostics"],
            "data_model_sources": ["NIST 3319/735 vacuum catalog", "M2 CR"],
            "is_authoritative": True,
            "lifecycle_class": "authoritative",
            "architecture_issues": ["A10: parallel to legacy M1RecoverySim panel"],
        },
    ]

    return {
        "schema_version": "v08-r0-module-inventory/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "repo_file_counts": {
            "src_arspectwin_py": _count_files(src_root, "*.py"),
            "src_arspectwin_root_py": root_py,
            "src_arspectwin_by_subpackage": subpackage_counts,
            "backend_py": _count_files(ROOT / "backend", "*.py"),
            "frontend_src_files": _count_files(ROOT / "frontend" / "src"),
            "frontend_components": _count_files(ROOT / "frontend" / "src" / "components"),
            "scripts_py": _count_files(ROOT / "scripts", "*.py"),
            "configs_files": _count_files(ROOT / "configs"),
            "data_manifests_files": _count_files(ROOT / "data" / "manifests"),
            "tests_py": _count_files(ROOT / "tests", "*.py"),
            "workflows_files": _count_files(ROOT / "workflows"),
            "workflows_legacy_portals": len(list((ROOT / "workflows").glob("serve_*.py"))),
        },
        "core_modules": core_modules,
    }


def build_entry_point_map() -> dict[str, Any]:
    from backend.main import create_app

    app = create_app()
    schema = app.openapi()
    rest_paths: dict[str, list[str]] = {}
    for path, methods in sorted(schema.get("paths", {}).items()):
        rest_paths[path] = sorted(m.upper() for m in methods)

    prefix_counts: Counter[str] = Counter()
    for path in rest_paths:
        if path.startswith("/api/"):
            prefix_counts[path.split("/")[2]] += 1
        else:
            prefix_counts[path] += 1

    cli_text = (ROOT / "src" / "arspectwin" / "cli.py").read_text(encoding="utf-8")
    cli_tree = ast.parse(cli_text)
    cli_groups: Counter[str] = Counter()
    for node in ast.walk(cli_tree):
        if isinstance(node, ast.FunctionDef):
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "command"
                    and isinstance(dec.func.value, ast.Name)
                ):
                    cli_groups[dec.func.value.id] += 1

    key_entries = [
        {
            "entry": "arspectwin.forward.forward_spectrum",
            "layer": "L6",
            "surface": "Python / REST (spectrum, fit, run)",
            "call_chain": (
                "forward_spectrum -> propagate_uniform_slab_on_grid -> "
                "simulate_general_spectrometer"
            ),
            "medium_and_photon_energy": "caller-declared; defaults follow D6 RunSpec",
            "classification": "compat_adapter",
            "equivalence_notes": (
                "Legacy D6 RunSpec path; operates on pre-built spectral density rather than "
                "physical plasma state."
            ),
        },
        {
            "entry": "arspectwin.simulate.forward.execute_forward",
            "layer": "L6",
            "surface": "Python / backend (M1, M2, Broadband)",
            "call_chain": (
                "execute_forward -> build_m1_simulation_preview | calculate_m2_forward | "
                "calculate_broadband_forward"
            ),
            "medium_and_photon_energy": (
                    'M1/M2 AIR + hc/lambda; Broadband AIR default '
                    'hc/lambda (configurable)'
                ),
            "classification": "compat_adapter",
            "equivalence_notes": (
                "V0.3 typed dispatcher tightly coupling physics + GeneralSpectrometer; "
                "preserves 5 historical exact replays."
            ),
        },
        {
            "entry": "arspectwin.simulate.scene.execute_scene",
            "layer": "L6",
            "surface": "Python / backend.scene_lab",
            "call_chain": "execute_scene -> synthesize_scene -> observe_scene",
            "medium_and_photon_energy": (
                    'VACUUM + level_energy_difference (Broadband) or '
                    'M2 conventions'
                ),
            "classification": "authoritative_operator",
            "equivalence_notes": (
                "V0.5 combined source+observation helper; SceneSpec still forces "
                "observation literal (A02)."
            ),
        },
        {
            "entry": "arspectwin.simulate.scene.synthesize_scene",
            "layer": "L6",
            "surface": "Python / backend.m2_simulator / infer.scene_recovery",
            "call_chain": (
                "synthesize_scene -> calculate_vacuum_plasma_source | calculate_m2_source | "
                "calculate_m2_eedf_source -> SceneSpectrum"
            ),
            "medium_and_photon_energy": (
                "Broadband: VACUUM + level_energy_difference; M2: explicit medium + hc/lambda"
            ),
            "classification": "authoritative_operator",
            "equivalence_notes": (
                "Instrument-free core synthesis for Ar Boltzmann/M2/EEDF only; excludes N2, "
                "Ar/N2, and transient CR (A06)."
            ),
        },
        {
            "entry": "arspectwin.simulate.scene.observe_scene",
            "layer": "L6",
            "surface": "Python / backend.scene_lab / infer.scene_recovery",
            "call_chain": (
                "observe_scene -> observe_exit_spectrum -> simulate_general_spectrometer | "
                "predict_synthetic_sr430_counts"
            ),
            "medium_and_photon_energy": "inherits SceneSpectrum medium",
            "classification": "authoritative_operator",
            "equivalence_notes": "V0.5-B/V0.6 native array & SR430 observation operator.",
        },
        {
            "entry": "arspectwin.simulate.virtual_observation",
            "layer": "L4/L6",
            "surface": "Python / backend.virtual_lab / datasets.virtual_experiment_sweep",
            "call_chain": (
                "observe_steady_spectrum_with_virtual_instrument | "
                "observe_transient_solution_with_virtual_instrument"
            ),
            "medium_and_photon_energy": (
                    'inherits SpectrumV2 (steady) or rebuilds padded '
                    'grid (transient, A09)'
                ),
            "classification": "authoritative_operator",
            "equivalence_notes": (
                'V0.8 parameterized 5-kind virtual instrument operator with '
                'capability degradation.'
            ),
        },
        {
            "entry": "backend.m1_simulator.M1SimulatorService",
            "layer": "L6-REST",
            "surface": "REST /api/m1-sim/*",
            "call_chain": "M1SimulatorService -> execute_forward(M1ForwardInput)",
            "medium_and_photon_energy": "AIR + hc/lambda (12 lines)",
            "classification": "independent_reference",
            "equivalence_notes": (
                "Scientifically distinct from Broadband Ar I (12-line M1 upper-column "
                "reference, AIR)."
            ),
        },
        {
            "entry": "backend.m2_simulator.M2SimulatorService",
            "layer": "L6-REST",
            "surface": "REST /api/m2-sim/* + delegate for VirtualLabService",
            "call_chain": (
                "run -> execute_forward(M2ForwardInput); synthesize_cr_source -> "
                "synthesize_scene(M2SourceInput|M2EEDFSourceInput)"
            ),
            "medium_and_photon_energy": (
                    'run: AIR + hc/lambda; synthesize_cr_source: '
                    'VACUUM + hc/lambda'
                ),
            "classification": "authoritative_service",
            "equivalence_notes": (
                "Same 15-state CR solver, different wavelength medium between legacy "
                "/api/m2-sim (AIR) and VirtualLab (VACUUM)."
            ),
        },
        {
            "entry": "backend.broadband_ar_i.BroadbandArISimulatorService",
            "layer": "L6-REST",
            "surface": "REST /api/broadband-ar-i/*",
            "call_chain": (
                    'BroadbandArISimulatorService -> '
                    'execute_forward(BroadbandForwardInput)'
                ),
            "medium_and_photon_energy": (
                "AIR 200-1100 nm (332 Ar I + 296 Ar II), default hc/lambda, supports A1/A2/A3"
            ),
            "classification": "scientifically_inequivalent_parallel",
            "equivalence_notes": (
                "Scientifically richer than VirtualLabService Ar mode (supports physical "
                "broadening, self-absorption, continuum, explicit population_mode & neutral "
                "density), uses AIR catalog."
            ),
        },
        {
            "entry": "backend.scene_lab.SceneLabService",
            "layer": "L6-REST",
            "surface": "REST /api/scene-lab/{status,run,runs/*}",
            "call_chain": "SceneLabService -> execute_scene(VacuumPlasmaSourceInput)",
            "medium_and_photon_energy": (
                "VACUUM 190-1150 nm + level_energy_difference; exposes full LabPlasma "
                "(BroadbandForwardParameters)"
            ),
            "classification": "scientifically_inequivalent_parallel",
            "equivalence_notes": (
                "Exposes population_mode, neutral_argon_density_m3, broadening, "
                "self-absorption, continuum; unlike VirtualLabService, DOES NOT have A03 "
                "silent-drop bug because LabPlasma inherits all BroadbandForwardParameters."
            ),
        },
        {
            "entry": "backend.virtual_lab.VirtualLabService",
            "layer": "L6-REST",
            "surface": "REST /api/scene-lab/virtual/*",
            "call_chain": (
                "VirtualLabService -> BroadbandSource / M2SimulatorService / "
                "TransientMolecularWorkbenchService -> virtual_observation"
            ),
            "medium_and_photon_energy": (
                "VACUUM; level_energy_difference for Ar Boltzmann, LEGACY hc/lambda for "
                "M2/transient (A14)"
            ),
            "classification": "authoritative_service",
            "equivalence_notes": (
                "Intended unified workbench entry, currently affected by A01, A03, A04, "
                "A06, A08, A09, A13, A14."
            ),
        },
        {
            "entry": "backend.transient_molecular_workbench.TransientMolecularWorkbenchService",
            "layer": "L6-REST",
            "surface": "REST /api/workbench-v07/* + delegate for VirtualLabService",
            "call_chain": (
                'N2 SPS + T_rot fit / Ar+N2 2-line blend / HiPIMS transient CR + QSS '
                'lag + 2D SR430'
            ),
            "medium_and_photon_energy": (
                "N2: AIR or VACUUM; Ar/N2: AIR (workbench) or VACUUM (virtual_lab); "
                "Transient: VACUUM + hc/lambda"
            ),
            "classification": "authoritative_service",
            "equivalence_notes": (
                "Holds unique T_rot cross-model bias diagnostic & QSS lag comparison not "
                "yet in VirtualLabService."
            ),
        },
        {
            "entry": "backend.diagnostics_engine.DiagnosticsEngineService",
            "layer": "L6-REST",
            "surface": "REST /api/diagnostics/*",
            "call_chain": (
                "DiagnosticsEngineService -> line_identification / scene_recovery / "
                "scene_identifiability / uncertainty / experiment_design"
            ),
            "medium_and_photon_energy": "VACUUM 3319/735 catalog + unified_problem",
            "classification": "authoritative_service",
            "equivalence_notes": (
                "Authoritative L5 diagnostics REST entry; coexists with legacy M1RecoverySim."
            ),
        },
    ]

    return {
        "schema_version": "v08-r0-entry-point-map/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "cli_summary": {
            "file": "src/arspectwin/cli.py",
            "line_count": len(cli_text.splitlines()),
            "group_count": len(cli_groups),
            "total_commands": sum(cli_groups.values()),
            "commands_by_group": dict(sorted(cli_groups.items())),
        },
        "rest_summary": {
            "total_paths": len(rest_paths),
            "paths_by_api_prefix": dict(sorted(prefix_counts.items())),
            "all_paths": rest_paths,
        },
        "key_computation_entries": key_entries,
    }


def build_capability_matrix() -> dict[str, Any]:
    return {
        "schema_version": "v08-r0-capability-matrix/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "models": [
            {
                "id": "nist_full_vacuum_catalog",
                "label": "NIST ASD 5.12 Full-Vacuum Ar I / Ar II Catalog",
                "database_coverage": "3319 total rows (Ar I + Ar II) across 45-7000 nm vacuum",
                "computable_transitions": (
                    "735 complete transitions with Einstein A (107 outside 200-1100 nm); "
                    "45-7000 nm synthetic batch validated"
                ),
                "kinetics_state_space": "Tabulated NIST levels only (no CR kinetics in catalog)",
                "physics_valid_domain": (
                        'Optically thin / prescribed population; '
                        'vacuum wavelengths'
                    ),
                "numerical_integration_domain": (
                        '45-7000 nm (vacuum line forward / batch); '
                        '1500-line guard'
                    ),
                "instrument_valid_domain": (
                        'Independent of instrument; synthetic 4096-px '
                        'batch example tested'
                    ),
                "diagnostic_valid_domain": (
                    'Line identification (3319 rows / 735 computable, missing-A '
                    'candidates flagged)'
                ),
                "evidence_level": "E2",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "virtual_lab_ar_i",
                "label": "VirtualLab species_mode='ar_i' (Boltzmann Ar I)",
                "database_coverage": "Full-vacuum NIST ASD 5.12 Ar I manifest",
                "computable_transitions": (
                    "Subset inside [source_min_nm, source_max_nm] subset of [190, 1150] nm"
                ),
                "kinetics_state_space": (
                    "Truncated Boltzmann (ground 3p6 1S0 + selected upper levels); steady-state"
                ),
                "physics_valid_domain": (
                    "T_exc in [0.1, 10.0] eV, T_g in [250, 5000] K, LOS in (0, 5] m; A03 "
                    "defect: neutral_argon_density_m3 hardcoded 1e20, "
                    "total_upper_column_density_m2 unused"
                ),
                "numerical_integration_domain": (
                    "Adaptive non-uniform vacuum grid, source_sampling_fwhm_nm in [0.005, 2.0] nm"
                ),
                "instrument_valid_domain": (
                    "Optional: ideal_spectrum, array_spectrometer, scanning_monochromator"
                ),
                "diagnostic_valid_domain": (
                        'Scene recovery / Fisher identifiability via '
                        'core synthesize_scene'
                    ),
                "evidence_level": "E2",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "virtual_lab_ar_i_ar_ii",
                "label": "VirtualLab species_mode='ar_i_ar_ii' (Boltzmann Ar I + Ar II)",
                "database_coverage": "Full-vacuum NIST ASD 5.12 Ar I + Ar II manifests",
                "computable_transitions": (
                        'Selected vacuum Ar I + Ar II lines inside '
                        '[190, 1150] nm'
                    ),
                "kinetics_state_space": (
                    "Independent truncated Boltzmann for Ar I and Ar II (no Saha / no "
                    "charge neutrality); A13: T_exc,II hardcoded 1.8 eV"
                ),
                "physics_valid_domain": (
                    "A03 & A04 defects: ar_ii_ion_fraction used as density ratio "
                    "n_Ar+/n_Ar, 0.0 crashes"
                ),
                "numerical_integration_domain": "Adaptive non-uniform vacuum grid",
                "instrument_valid_domain": (
                    "Optional: ideal_spectrum, array_spectrometer, scanning_monochromator"
                ),
                "diagnostic_valid_domain": (
                        'Not coupled to unified inversion for ion '
                        'fraction yet'
                    ),
                "evidence_level": "E2",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "broadband_ar_i_ii_layer2",
                "label": "Broadband Ar I / Ar II Discharge Model (Layer 1 & 2, AIR)",
                "database_coverage": (
                        'NIST ASD v5.12 AIR 200-1100 nm (332 Ar I + '
                        '296 Ar II = 628 lines)'
                    ),
                "computable_transitions": "628 complete transitions",
                "kinetics_state_space": (
                    "boltzmann_neutral_gas or boltzmann_upper_column + optional "
                    "explicit_4s_metastable_override"
                ),
                "physics_valid_domain": (
                    "A1 Doppler/natural/vdW/semi-empirical Stark; A2 uniform slab "
                    "self-absorption; A3 ff+fb continuum (no self-consistent charge "
                    "neutrality)"
                ),
                "numerical_integration_domain": (
                        'Adaptive AIR grid 190-1150 nm (Peck-Reeder '
                        '185-1700 nm bound)'
                    ),
                "instrument_valid_domain": (
                        'GeneralSpectrometerModel (AIR); SceneLab '
                        'exposes vacuum equivalent'
                    ),
                "diagnostic_valid_domain": "Forward simulation & optical-depth diagnostics",
                "evidence_level": "E2",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "m2_cr_maxwellian",
                "label": "M2 15-State Ar I Maxwellian Reduced CR",
                "database_coverage": (
                        'NIST + LXCat Puech + NGFSRDW v0.2.0 (15 '
                        'states, 139 processes)'
                    ),
                "computable_transitions": "29 Ar I 4p->4s model transitions",
                "kinetics_state_space": (
                    "Closed 15-state neutral Ar I (ground + four 4s + ten 4p); steady-state"
                ),
                "physics_valid_domain": (
                    "Discrete/tabulated T_e in [1, 5] eV, optically thin with resonance "
                    "escape factors beta_1s4, beta_1s2"
                ),
                "numerical_integration_domain": (
                        'Adaptive vacuum/air grid; 650-950 nm native '
                        'band'
                    ),
                "instrument_valid_domain": (
                        'General array, SR430 scan, VirtualInstrument '
                        '(ideal/array/scan)'
                    ),
                "diagnostic_valid_domain": (
                    "Unified inversion (E3), Fisher identifiability, ML diagnostic benchmark"
                ),
                "evidence_level": "E3",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "m2_cr_eedf",
                "label": "M2 15-State Ar I Non-Maxwellian EEDF CR",
                "database_coverage": "NIST + LXCat Puech + NGFSRDW v0.2.0 cross sections",
                "computable_transitions": "29 Ar I 4p->4s model transitions",
                "kinetics_state_space": (
                        'Closed 15-state neutral Ar I; steady-state '
                        'with external EEDF'
                    ),
                "physics_valid_domain": (
                    "UNREVIEWED: dual onset_policy (clipped_table / zero_below_onset), "
                    "reverse-rate/threshold physics not scientifically approved"
                ),
                "numerical_integration_domain": "Adaptive vacuum/air grid",
                "instrument_valid_domain": (
                        'General array, SR430 scan, VirtualInstrument '
                        '(ideal/array/scan)'
                    ),
                "diagnostic_valid_domain": (
                    "Forward & rate diagnostics only; scientific approval BLOCKED (EEDF-PHYS)"
                ),
                "evidence_level": "E2",
                "review_status": "unreviewed",
            },
            {
                "id": "n2_sps_hund_b",
                "label": "N2 Second Positive System (C3Pi_u -> B3Pi_g, v'=0) Hund case (b)",
                "database_coverage": (
                    "Huber-Herzberg / NIST WebBook + Gilmore (1992) v'=0 three bands: "
                    "(0,0), (0,1), (0,2)"
                ),
                "computable_transitions": (
                        'Spin-summed P/Q/R rotational branches (N_max '
                        'scaled up to 130)'
                    ),
                "kinetics_state_space": (
                    "Prescribed rotational Boltzmann (T_rot) & N_upper(v'=0); does NOT "
                    "constrain T_vib"
                ),
                "physics_valid_domain": (
                    "T_rot in [150, 3000] K, optically thin; verified Hund (b) accuracy "
                    "domain: fixed Gaussian FWHM >= 0.25 nm (650 K (0,0) check)"
                ),
                "numerical_integration_domain": (
                        'Uniform grid <= 80,000 points (330-410 nm '
                        'typical)'
                    ),
                "instrument_valid_domain": (
                    "Ideal, array, scanning (note: rectangular passband not covered by 0.25 "
                    "nm Gaussian verification)"
                ),
                "diagnostic_valid_domain": (
                    "Synthetic T_rot inversion & cross-model bias check vs triplet reference (E3)"
                ),
                "evidence_level": "E3",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "n2_sps_triplet_reference",
                "label": "N2 SPS v'=0 Exact 3x3 3Pi Intermediate-Coupling Triplet Reference",
                "database_coverage": (
                        "Same v'=0 catalog + Budo/Kovacs 3x3 3Pi "
                        'Hamiltonian constants'
                    ),
                "computable_transitions": (
                        'Fine-structure F1/F2/F3 branches with Wigner '
                        '3-j line strengths'
                    ),
                "kinetics_state_space": "Prescribed rotational Boltzmann (T_rot) & N_upper(v'=0)",
                "physics_valid_domain": (
                    'Resolves triplet splitting down to high resolution (FWHM < 0.25 '
                    "nm); v'=0 only"
                ),
                "numerical_integration_domain": (
                        'Uniform grid <= 80,000 points, sigma-aware '
                        'spacing'
                    ),
                "instrument_valid_domain": "Ideal, array, scanning",
                "diagnostic_valid_domain": (
                        'Reference truth for Hund (b) model-mismatch '
                        'T_rot bias audit'
                    ),
                "evidence_level": "E2",
                "review_status": "simulation_assumption_only",
            },
            {
                "id": "ar_n2_independent_superposition",
                "label": "Ar I + N2 SPS Multi-Species Superposition",
                "database_coverage": (
                    "N2 SPS v'=0 YAML + TWO SYNTHETIC ILLUSTRATION Ar I UV LINES (357.66 "
                    "nm, 360.65 nm; LicenseStatus.UNKNOWN)"
                ),
                "computable_transitions": (
                    "2 synthetic Ar I example lines + N2 SPS v'=0 bands (NOT full NIST Ar I "
                    "catalog)"
                ),
                "kinetics_state_space": (
                    "independent_prescribed_populations_superposition (NO Ar-N2 collisional "
                    "transfer or Penning kinetics)"
                ),
                "physics_valid_domain": (
                    "Optically thin linear superposition only; self-absorption & coupled "
                    "kinetics explicitly rejected"
                ),
                "numerical_integration_domain": (
                        'Shared uniform grid <= 80,000 points (350-385 '
                        'nm typical)'
                    ),
                "instrument_valid_domain": "Ideal, array, scanning",
                "diagnostic_valid_domain": "357.66 nm blend & additivity audit only",
                "evidence_level": "E3",
                "review_status": "simulation_assumption_only",
                "special_warnings": [
                    (
                        "Ar I component uses 2 synthetic illustration lines (357.66 nm & 360.65 "
                        "nm), NOT NIST database lines."
                    ),
                    "No Ar*-N2 excitation transfer or self-consistent Ar-N2 electron kinetics.",
                ],
            },
            {
                "id": "transient_ar_i_hipims",
                "label": "Transient 15-State Ar I Maxwellian CR (HiPIMS)",
                "database_coverage": "M2 15-state tabulated Maxwellian rates (1-5 eV)",
                "computable_transitions": "29 Ar I 4p->4s transitions",
                "kinetics_state_space": (
                    "Closed 15-state stiff ODE (Radau/BDF + analytic Jacobian); omits "
                    "ionization/recombination, wall diffusion, metal cooling, gas "
                    "rarefaction"
                ),
                "physics_valid_domain": (
                    "T_e(t) in [1, 5] eV, n_e(t) <= 1e19 m^-3, duration <= 2 ms (workbench "
                    "budget), optically thin"
                ),
                "numerical_integration_domain": (
                    "Reference snapshot grid on [source_min_nm, source_max_nm]; PMT/ICCD "
                    "rebuilds padded grid internally (A09)"
                ),
                "instrument_valid_domain": (
                    "Transient-only: pmt_mcs_time_resolved, gated_intensified_array (plus "
                    "ideal preview snapshot)"
                ),
                "diagnostic_valid_domain": (
                        'QSS lag & gate-width information-loss '
                        'analysis (E2/E3)'
                    ),
                "evidence_level": "E3",
                "review_status": "simulation_assumption_only",
            },
        ],
        "not_implemented_do_not_claim": [
            "Ar II state-resolved collisional-radiative kinetics (V04-W2 / ARII-POP BLOCKED)",
            "Self-consistent ionization equilibrium (Saha) or quasi-neutrality enforcement",
            "Ar-N2 coupled collisional energy transfer / Penning kinetics",
            "N2 SPS v' >= 1 vibrational bands or T_vib diagnostic",
            "N2 First Positive / First Negative molecular systems",
            "Transient non-Maxwellian EEDF CR solver",
            "Real instrument calibration E4 (V07-A Stage 1-3 PAUSED/BLOCKED)",
            "Independent discharge experimental validation E5-E6 (EXP-AR BLOCKED)",
            (
                "Scientifically admitted ML inverse model (all 3 V08-H08 candidates failed "
                "admission gates)"
            ),
        ],
    }


def build_frontend_inventory() -> dict[str, Any]:
    app_path = ROOT / "frontend" / "src" / "app" / "App.tsx"
    if not app_path.exists():
        app_path = ROOT / "frontend" / "src" / "App.tsx"
    app_text = app_path.read_text(encoding="utf-8") if app_path.exists() else ""
    default_tab_match = re.search(r"useState<Tab>\('([^']+)'\)", app_text)
    default_tab = default_tab_match.group(1) if default_tab_match else "unknown"

    components = sorted(p.name for p in (ROOT / "frontend" / "src" / "components").glob("*.tsx"))
    portals: list[str] = []

    tabs: list[dict[str, Any]] = [
        {
            "tab": "sceneLab",
            "nav_group": "合成与分析",
            "label": "虚拟光谱实验室",
            "component": "SceneLab.tsx + VirtualInstrumentLab.tsx",
            "category": "authoritative_current",
            "tasks": ["计算物理光谱", "模拟仪器观测", "结果管理及重放"],
            "notes": (
                "Embeds BOTH V0.5-B SceneLab and V0.8 VirtualInstrumentLab (dual "
                "sub-modes); subject to A01/A03/A04."
            ),
        },
        {
            "tab": "diagnostics",
            "nav_group": "合成与分析",
            "label": "科学诊断引擎",
            "component": "DiagnosticsWorkbench.tsx",
            "category": "authoritative_current",
            "tasks": ["光谱识别与拟合", "参数反演", "结果管理及重放"],
            "notes": (
                "Authoritative V0.6 diagnostics UI (line ID, closure, Fisher, "
                "uncertainty, virtual design)."
            ),
        },
        {
            "tab": "transientMolecular",
            "nav_group": "合成与分析",
            "label": "瞬态与分子工作台",
            "component": "TransientMolecularWorkbench.tsx",
            "category": "unique_scientific_capability",
            "tasks": ["计算粒子布居", "计算物理光谱", "参数反演"],
            "notes": (
                "Partially overlaps VirtualInstrumentLab, but holds unique N2 T_rot "
                "cross-model bias diagnostic & HiPIMS 4p vs QSS lag analysis."
            ),
        },
        {
            "tab": "broadband",
            "nav_group": "合成与分析",
            "label": "Ar 放电光谱模拟",
            "component": "BroadbandArISimulator.tsx",
            "category": "unique_scientific_capability",
            "tasks": ["计算物理光谱", "模拟仪器观测"],
            "notes": (
                "Overlaps Ar Boltzmann synthesis, but holds unique Layer 2 A1/A2/A3 "
                "controls (physical broadening, self-absorption, 4s override, "
                "continuum, DCMS/HiPIMS presets)."
            ),
        },
        {
            "tab": "m1sim",
            "nav_group": "合成与分析",
            "label": "M1 公开库模拟",
            "component": "M1Simulator.tsx",
            "category": "compat_entry_keep",
            "tasks": ["计算物理光谱", "模拟仪器观测"],
            "notes": (
                "A14: still hardcoded as App.tsx initial default tab; 12-line M1 AIR reference."
            ),
        },
        {
            "tab": "m2sim",
            "nav_group": "合成与分析",
            "label": "M2 CR 公开库模拟",
            "component": "M2Simulator.tsx + M2EedfRates.tsx",
            "category": "unique_scientific_capability",
            "tasks": ["计算粒子布居", "计算物理光谱"],
            "notes": (
                "Overlaps VirtualLab m2_cr/m2_eedf, but provides unique 15-state "
                "rate/population ledger and EEDF forward-rate diagnostics."
            ),
        },
        {
            "tab": "m1recovsim",
            "nav_group": "合成与分析",
            "label": "模拟反演与可辨识性",
            "component": "M1RecoverySim.tsx",
            "category": "duplicate_entry",
            "tasks": ["参数反演"],
            "notes": (
                "Legacy M1-only synthetic inversion; largely superseded by DiagnosticsWorkbench."
            ),
        },
        {
            "tab": "preview",
            "nav_group": "合成与分析",
            "label": "光谱预览",
            "component": "SpectrumPreview.tsx",
            "category": "duplicate_entry",
            "tasks": ["计算物理光谱"],
            "notes": "Legacy D6 RunSpec preview.",
        },
        {
            "tab": "run",
            "nav_group": "合成与分析",
            "label": "合成运行",
            "component": "SyntheticRun.tsx",
            "category": "duplicate_entry",
            "tasks": ["批量虚拟实验", "结果管理及重放"],
            "notes": "Legacy D6 synthetic run & portable backup UI.",
        },
        {
            "tab": "fit",
            "nav_group": "合成与分析",
            "label": "谱线拟合",
            "component": "LineFit.tsx",
            "category": "duplicate_entry",
            "tasks": ["光谱识别与拟合"],
            "notes": "Legacy single/multi-line fit; overlaps DiagnosticsWorkbench.",
        },
        {
            "tab": "demo",
            "nav_group": "M1",
            "label": "Demo Hub",
            "component": "DemoHub.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M1 archive browser (409 when local reports missing).",
        },
        {
            "tab": "m1research",
            "nav_group": "M1",
            "label": "研究总览",
            "component": "M1Research.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M1 research archive.",
        },
        {
            "tab": "exposure",
            "nav_group": "M1",
            "label": "曝光",
            "component": "Exposure.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M1 exposure atlas.",
        },
        {
            "tab": "prediction",
            "nav_group": "M1",
            "label": "冻结预测",
            "component": "Prediction.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M1 frozen Ridge predictor browser.",
        },
        {
            "tab": "m1recovery",
            "nav_group": "M1",
            "label": "恢复结果",
            "component": "M1Recovery.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M1 recovery browser.",
        },
        {
            "tab": "retrieval",
            "nav_group": "M2",
            "label": "检索",
            "component": "M2Retrieval.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M2 retrieval browser.",
        },
        {
            "tab": "mechanism",
            "nav_group": "M2",
            "label": "机制",
            "component": "Mechanism.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M2 mechanism ledger.",
        },
        {
            "tab": "mixing",
            "nav_group": "M2",
            "label": "混合",
            "component": "Mixing.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M2 4s mixing archive.",
        },
        {
            "tab": "nodes",
            "nav_group": "M2",
            "label": "节点",
            "component": "Nodes.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M2 temperature node browser.",
        },
        {
            "tab": "m2reports",
            "nav_group": "M2",
            "label": "报告",
            "component": "M2Reports.tsx + M2Saved.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only historical M2 saved reports.",
        },
        {
            "tab": "experiment",
            "nav_group": "接入与运维",
            "label": "实验数据接口",
            "component": "ExperimentInterface.tsx",
            "category": "compat_entry_keep",
            "tasks": ["结果管理及重放"],
            "notes": (
                "EXP-AR-v1.0.0 read-only experimental intake & calibration status "
                "(awaiting_experimental_data)."
            ),
        },
        {
            "tab": "portals",
            "nav_group": "接入与运维",
            "label": "门户启动",
            "component": "Portals.tsx",
            "category": "compat_entry_keep",
            "tasks": ["结果管理及重放"],
            "notes": "Launcher for 31 legacy stdlib HTTP portals (required by AGENTS.md).",
        },
        {
            "tab": "m2matrix",
            "nav_group": "接入与运维",
            "label": "接入总览",
            "component": "M2Matrix.tsx",
            "category": "historical_readonly_browser",
            "tasks": ["结果管理及重放"],
            "notes": "Read-only M2 saved artifact status matrix.",
        },
    ]

    task_to_pages: dict[str, list[str]] = defaultdict(list)
    for item in tabs:
        for task in item["tasks"]:
            task_to_pages[task].append(item["tab"])

    return {
        "schema_version": "v08-r0-frontend-inventory/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "default_initial_tab": default_tab,
        "react_tab_count": len(tabs),
        "component_file_count": len(components),
        "component_files": components,
        "legacy_portal_count": len(portals),
        "legacy_portals": portals,
        "scientific_task_mapping": dict(sorted(task_to_pages.items())),
        "tabs": tabs,
    }


def build_tech_debt_register() -> dict[str, Any]:
    items = [
        {
            "id": "A01",
            "title": "科学模型分类混乱（species_mode 混杂多维科学概念）",
            "severity": "P0",
            "status": "architecture_nonconformance",
            "standards_basis": "ARCHITECTURE.md §1.1; standards/README.md 工程与架构 MUST",
            "source_locations": [
                "backend/virtual_lab.py:115-135",
                "backend/virtual_lab.py:200-239",
                "frontend/src/components/VirtualInstrumentLab.tsx",
            ],
            "reproduction": (
                "Inspect VirtualPhysicsMode "
                "Literal['ar_i','ar_i_ar_ii','n2_sps','n2_triplet','m2_cr','m2_eedf',"
                "'ar_n2','transient_ar_i'] "
                "mixing species, kinetics, EEDF, temporal regime, molecular fine structure, "
                "and species coupling."
            ),
            "impact": (
                "Combinatorial explosion of enum values, backend branches, UI form "
                "branches, and tests for every new scientific combination."
            ),
            "remediation_plan": (
                "Adopt ADR-0029 in R1: decompose into orthogonal layered scientific spec + "
                "capability constraints, demoting 8 current modes to Scientific Presets."
            ),
            "acceptance_criteria": (
                "G-R1: Orthogonal config schema & preset mapping pass unit/contract tests; "
                "legacy preset requests map losslessly."
            ),
            "target_phase": "R1",
        },
        {
            "id": "A02",
            "title": "仪器无关物理源谱契约仍强制包含仪器观测选择",
            "severity": "P0",
            "status": "architecture_nonconformance",
            "standards_basis": "standards/README.md L0-L6 分层 MUST; V0.8 理论与实验分离原则",
            "source_locations": [
                "src/arspectwin/simulate/scene.py:71-79",
                "backend/m2_simulator.py:803-811",
            ],
            "reproduction": (
                "Instantiate SceneSpec for instrument-free synthesize_scene; "
                "observation='array_expected_counts' is required and hardcoded in "
                "m2_simulator.py:805."
            ),
            "impact": (
                "Physical source synthesis remains contractually coupled to instrument "
                "acquisition mode."
            ),
            "remediation_plan": (
                "In R3, split SceneSpec into PhysicalStateSpec, SpectralRepresentationSpec, "
                "InstrumentObservationSpec, and DiagnosticRequestSpec."
            ),
            "acceptance_criteria": (
                "G-R3: Instrument-free synthesis executes and persists without any "
                "instrument/observation enum field."
            ),
            "target_phase": "R3",
        },
        {
            "id": "A03",
            "title": (
                '工作台输入参数 total_upper_column_density_m2 '
                '未参与实际布居计算却参与物理身份哈希'
            ),
            "severity": "P0",
            "status": "verified_by_single_factor_numerics",
            "standards_basis": (
                    'standards/README.md 科学与数据 '
                    'MUST（科学正确性第一，参数语义可追溯）'
                ),
            "source_locations": [
                "frontend/src/components/VirtualInstrumentLab.tsx:739-748",
                "backend/virtual_lab.py:118-121",
                "backend/virtual_lab.py:213",
                "backend/virtual_lab.py:715-726",
                "src/arspectwin/simulate/broadband_forward.py:52",
                "src/arspectwin/simulate/broadband_forward.py:510-555",
            ],
            "reproduction": (
                "Run VirtualLabService._synthesize_entry with species_mode='ar_i' and "
                "total_upper_column_density_m2 in (1e13, 1e15, 1e17): spectral integral "
                "remains identical (265.673577 W m^-2 sr^-1, max_abs_diff=0.0, "
                "spectrum_sha256 identical) while physical_state_sha256 changes on every "
                "call."
            ),
            "impact": (
                "Users believe they control upper-level column density while the backend "
                "silently computes truncated Boltzmann with hardcoded "
                "neutral_argon_density_m3=1e20 m^-3."
            ),
            "remediation_plan": (
                "Escalate to owner after R0 to decide default population mode "
                "(boltzmann_upper_column vs boltzmann_neutral_gas with explicit n_Ar vs "
                "explicit selector); implement & verify parameter sensitivity in R1."
            ),
            "acceptance_criteria": (
                "G-R1: Every exposed scientific input parameter either demonstrably affects "
                "physics computation or is forbidden/removed from that model's schema."
            ),
            "target_phase": "R1",
        },
        {
            "id": "A04",
            "title": "ar_ii_ion_fraction 物理语义混淆且 0 值触发未捕获校验异常",
            "severity": "P0",
            "status": "verified_by_single_factor_numerics",
            "standards_basis": (
                "standards/README.md 科学与数据 MUST（体密度、柱密度与无量纲比例严格区分）"
            ),
            "source_locations": [
                "backend/virtual_lab.py:214",
                "backend/virtual_lab.py:715-737",
                "src/arspectwin/simulate/broadband_forward.py:69",
                "src/arspectwin/simulate/broadband_forward.py:531",
                "src/arspectwin/simulate/broadband_forward.py:550-554",
            ],
            "reproduction": (
                "(1) Submit VirtualPhysicsRequest(species_mode='ar_i' or 'ar_i_ar_ii', "
                "ar_ii_ion_fraction=0.0) -> accepted by request, crashes "
                "BroadbandForwardParameters (gt=0.0) outside try/except with "
                "pydantic.ValidationError. (2) At r=0.5, neutral_gas uses n_Ar+=r*n_Ar "
                "(x=0.3333) while upper_column uses N_u,II=r*N_u,I."
            ),
            "impact": (
                "Systematic misinterpretation between ion-to-neutral ratio r and ionization "
                "fraction x=r/(1+r), overloaded semantics across modes, and runtime HTTP "
                "500 at 0.0."
            ),
            "remediation_plan": (
                "Define authoritative physical quantity dictionary in R1 with owner "
                "decision: separate ion_to_neutral_density_ratio vs "
                "single_ionization_fraction vs ion_to_neutral_upper_column_ratio and align "
                "zero/bounds across layers."
            ),
            "acceptance_criteria": (
                "G-R1: Unambiguous field names, units/definitions, consistent bounds across "
                "UI/REST/core, and unit tests for 0/boundary values."
            ),
            "target_phase": "R1",
        },
        {
            "id": "A05",
            "title": "各层科学覆盖范围与适用域缺少统一可计算约束",
            "severity": "P0",
            "status": "architecture_nonconformance",
            "standards_basis": "standards/README.md 科学与数据 MUST（显式记录适用域与边界）",
            "source_locations": [
                "backend/virtual_lab.py:477-495",
                "backend/transient_molecular_workbench.py:260-325",
                "src/arspectwin/simulate/scene.py:119-133",
            ],
            "reproduction": (
                "Compare wavelength/state/physics/data coverage across NIST 3319/735, "
                "Broadband 200-1100, M2 15-state, N2 v'=0, and Ar/N2 2-synthetic-line "
                "example."
            ),
            "impact": (
                "Unsupported combinations are discovered via ad-hoc runtime exceptions "
                "rather than pre-flight domain intersection."
            ),
            "remediation_plan": (
                "Build backend-owned authoritative Capability Registry & domain "
                "intersection gate in R2."
            ),
            "acceptance_criteria": (
                "G-R2: Invalid model/instrument/domain combinations are deterministically "
                "rejected pre-execution with machine-readable reasons."
            ),
            "target_phase": "R2",
        },
        {
            "id": "A06",
            "title": (
                "核心科学结果契约未统一（SceneSpectrum/SceneCapabilities 仅覆盖稳态原子子集）"
            ),
            "severity": "P0",
            "status": "architecture_nonconformance",
            "standards_basis": "ARCHITECTURE.md §1.1 & §5; AGENTS.md §4",
            "source_locations": [
                "src/arspectwin/simulate/scene.py:118-160",
                "backend/virtual_lab.py:155-173",
            ],
            "reproduction": (
                "Inspect SceneCapabilities.supports_transient: Literal[False] and "
                "VirtualLabService._CachedPhysicsEntry wrapping heterogeneous results."
            ),
            "impact": (
                "Application layer (backend/virtual_lab.py) acts as an ad-hoc union glue "
                "layer instead of consuming shared L1-L3 contracts."
            ),
            "remediation_plan": (
                "In R3, establish typed L1->L2->L3->L4 handoff contracts sharing species, "
                "state identity, units, coordinates, time regime, provenance, and validity "
                "domain."
            ),
            "acceptance_criteria": (
                "G-R3: Atomic, molecular, multi-species, and transient paths emit "
                "conforming L1-L4 contracts without private backend wrappers."
            ),
            "target_phase": "R3",
        },
        {
            "id": "A07",
            "title": "多代计算入口并存且默认值/介质/光子能量约定不一致",
            "severity": "P0",
            "status": "confirmed_defect",
            "standards_basis": "standards/README.md 工程与架构 MUST; AGENTS.md §4",
            "source_locations": [
                "src/arspectwin/forward.py",
                "src/arspectwin/simulate/forward.py",
                "src/arspectwin/simulate/scene.py",
                "backend/broadband_ar_i.py",
                "backend/scene_lab.py",
                "backend/virtual_lab.py",
            ],
            "reproduction": (
                "Compare defaults and media across BroadbandArISimulatorService (AIR, "
                "hc/lambda, A1/A2/A3), SceneLabService (VACUUM, level_energy_difference, "
                "full LabPlasma), and VirtualLabService (VACUUM, partial fields)."
            ),
            "impact": (
                "Users get silently different physical spectra across entry points for "
                "nominally similar Ar tasks."
            ),
            "remediation_plan": (
                "In R4, converge onto one authoritative orchestration chain per scientific "
                "task and add cross-entry equivalence tests, keeping registered historical "
                "reference paths."
            ),
            "acceptance_criteria": (
                "G-R4: Python, CLI, REST, and batch entries invoke the same authoritative "
                "chain and pass cross-entry equivalence tests."
            ),
            "target_phase": "R4",
        },
        {
            "id": "A08",
            "title": "物理状态身份与数值表示身份边界混合且纯物理产物落盘未统一",
            "severity": "P1",
            "status": "architecture_nonconformance",
            "standards_basis": "standards/README.md 科学与数据 MUST（可追溯与可重放）",
            "source_locations": [
                "backend/virtual_lab.py:118-135",
                "backend/virtual_lab.py:424-440",
                "backend/virtual_lab_runs.py",
            ],
            "reproduction": (
                "Inspect _BOLTZMANN_FIELDS containing source_min_nm/source_max_nm "
                "(duplicated in numerical_settings) and VirtualLabService.synthesize() "
                "lacking independent run persistence."
            ),
            "impact": (
                "Changing output window alters physical_state_sha256; pure instrument-free "
                "synthesize() calls cannot be independently archived/replayed without "
                "calling observe()."
            ),
            "remediation_plan": (
                "Refine 5-part identity (state-space, kinetics, radiation, numerical "
                "representation, observation) in R3 and unify pure-physics artifact "
                "persistence/replay in R5."
            ),
            "acceptance_criteria": (
                "G-R3 & G-R5: Distinct hashes reflect actual physical vs numerical changes; "
                "instrument-free runs persist and replay independently."
            ),
            "target_phase": "R3/R5",
        },
        {
            "id": "A09",
            "title": "瞬态参考物理源谱与仪器观测内部扩展积分域关系未显式绑定",
            "severity": "P1",
            "status": "architecture_nonconformance",
            "standards_basis": (
                "standards/README.md 科学与数据 MUST; PHYSICS_MODELS.md 线型与有限窗约定"
            ),
            "source_locations": [
                "backend/virtual_lab.py:788-826",
                "src/arspectwin/simulate/virtual_observation.py:646-660",
            ],
            "reproduction": (
                "Compare _synthesize_transient_entry grid [source_min_nm, source_max_nm] at "
                "peak n_e snapshot vs observe_transient_solution_with_virtual_instrument "
                "padded src_bounds_m (+/- max(12*fwhm, 1 nm))."
            ),
            "impact": (
                "Exported reference source spectrum and the source spectrum actually "
                "convolved inside PMT/ICCD observation differ in wavelength domain without "
                "explicit 5-domain ledger."
            ),
            "remediation_plan": (
                "In R3/R5, explicitly record all 5 wavelength domains (requested output, "
                "line selection, physical integration, instrument response, detector "
                "coverage) while preserving trajectory reuse."
            ),
            "acceptance_criteria": (
                "G-R3 & G-R5: Transient artifacts explicitly bind reference grid, padded "
                "observation integration domain, and reused trajectory digest."
            ),
            "target_phase": "R3/R5",
        },
        {
            "id": "A10",
            "title": "前端按开发历史堆叠 23 个页面，存在多入口重复且默认页滞后",
            "severity": "P1",
            "status": "architecture_nonconformance",
            "standards_basis": "AGENTS.md §4; 用户工作流架构原则",
            "source_locations": [
                "frontend/src/App.tsx:26-104",
                "frontend/src/components/SceneLab.tsx",
            ],
            "reproduction": (
                "Inspect App.tsx: 10 active simulation/analysis tabs in '合成与分析' plus 10 "
                "M1/M2 archive tabs and 3 ops tabs; default initial tab is still 'm1sim'."
            ),
            "impact": (
                "Users must know internal project history (M1/M2/V0.5/V0.7/V0.8) to locate "
                "unique features like self-absorption or QSS lag."
            ),
            "remediation_plan": (
                "Defer UI refactor until R6 (after R1-R5 backend contracts stabilize), then "
                "reorganize by scientific task while keeping historical browsers & legacy "
                "portals cleanly separated."
            ),
            "acceptance_criteria": (
                "G-R6: One clear primary workflow per scientific task; historical browsers "
                "clearly separated."
            ),
            "target_phase": "R6",
        },
        {
            "id": "A11",
            "title": "依赖守卫仅检查 V0.3 历史 7 条边，未覆盖完整 L0-L6 分层与 6 包强连通分量",
            "severity": "P1",
            "status": "architecture_nonconformance",
            "standards_basis": "ARCHITECTURE.md §1.2; standards/README.md 工程与架构 MUST",
            "source_locations": [
                "scripts/audit_package_imports.py:12-23",
                "scripts/audit_package_imports.py:115-125",
            ],
            "reproduction": (
                "Run python scripts/audit_package_imports.py --check: passes V0.3 check "
                "despite 127 package edges, 1 six-package SCC "
                "(datasets/identifiability/infer/learn/platform/simulate), and 6 module "
                "SCCs."
            ),
            "impact": (
                "New cross-layer violations outside the 7 historical edges are not blocked by CI."
            ),
            "remediation_plan": (
                "In R4, upgrade dependency guard to enforce full L0-L6 rules with an "
                "explicit shrinking allowlist for registered historical SCC debt."
            ),
            "acceptance_criteria": (
                "G-R4: CI fails automatically on any new upward L0-L6 edge or new "
                "package/module cycle."
            ),
            "target_phase": "R4",
        },
        {
            "id": "A12",
            "title": "权威文档与当前主线实现存在多处版本漂移",
            "severity": "P2",
            "status": "confirmed_defect",
            "standards_basis": "AGENTS.md §1 & §9; standards/README.md 协作与汇报 MUST",
            "source_locations": [
                "TASKS.md:3-24",
                "docs/PROJECT.md:3-55",
                "docs/ROADMAP.md:7-15",
                "docs/ARCHITECTURE.md:229,298",
            ],
            "reproduction": (
                "Compare TASKS.md (V08-H still VERIFYING, header references old branch), "
                "ARCHITECTURE.md (486 modules/123 edges, 4550 CLI lines/185 cmds) vs actual "
                "main@19a5d5b (499 modules/127 edges, 4752 CLI lines/196 cmds)."
            ),
            "impact": (
                'New contributors or agents receive outdated architecture metrics '
                'and stage status.'
            ),
            "remediation_plan": (
                "Establish R0 baseline report now, sync TASKS.md/plan.md/todo.md in R0, and "
                "complete full docs convergence in R7 while keeping historical archives "
                "intact."
            ),
            "acceptance_criteria": (
                "G-R0 & G-R7: Current architecture baseline matches measured repository "
                "facts; verify_textbook.py passes."
            ),
            "target_phase": "R0/R7",
        },
        {
            "id": "A13",
            "title": (
                "VirtualLabService 存在未暴露且未入哈希的隐式默认物理参数（n_Ar 与 T_exc,II）"
            ),
            "severity": "P0",
            "status": "confirmed_defect",
            "standards_basis": (
                "standards/README.md 科学与数据 MUST（隐含假设不得隐藏，输入必须可追溯）"
            ),
            "source_locations": [
                "backend/virtual_lab.py:118-135",
                "backend/virtual_lab.py:200-226",
                "backend/virtual_lab.py:715-726",
                "src/arspectwin/simulate/broadband_forward.py:54,70",
            ],
            "reproduction": (
                "Inspect VirtualLabService._synthesize_entry lines 715-726: "
                "BroadbandForwardParameters is constructed without neutral_argon_density_m3 "
                "(silently 1.0e20 m^-3) or ar_ii_excitation_temperature_eV (silently 1.8 "
                "eV), and neither is recorded in _PHYSICAL_FIELDS or VirtualPhysicsRequest."
            ),
            "impact": (
                "In ar_i_ar_ii mode, Ar I uses user-set T_exc (default 1.0 eV) while Ar II "
                "silently uses hidden T_exc,II=1.8 eV and hidden n_Ar=1e20 m^-3, making "
                "exported physical parameters incomplete for external reproduction."
            ),
            "remediation_plan": (
                "Resolve jointly with A03/A04 in R1: expose all active physical parameters "
                "explicitly in the layered physical state contract and include them in "
                "physical_state_sha256."
            ),
            "acceptance_criteria": (
                "G-R1: Zero hidden physical defaults in workbench request-to-physics mapping."
            ),
            "target_phase": "R1",
        },
        {
            "id": "A14",
            "title": "统一工作台内部不同模式混用两套光子能量约定且前端默认首屏滞后",
            "severity": "P1",
            "status": "confirmed_defect",
            "standards_basis": "PHYSICS_MODELS.md 光子能量约定; ARCHITECTURE.md §7.5",
            "source_locations": [
                "backend/virtual_lab.py:724",
                "backend/virtual_lab.py:814",
                "frontend/src/App.tsx:103",
            ],
            "reproduction": (
                "VirtualLabService uses photon_energy_convention='level_energy_difference' "
                "at line 724 (Ar Boltzmann) vs LEGACY_PHOTON_ENERGY_CONVENTION (hc/lambda) "
                "at line 814 (transient Ar I) without surfacing the convention in "
                "VirtualSynthesizeResponse; App.tsx:103 still opens on 'm1sim'."
            ),
            "impact": (
                "Cross-mode comparisons inside the same workbench use inconsistent "
                "photon-energy conventions (~2.7e-4 difference in air, small rounding "
                "difference in vacuum) without explicit user visibility."
            ),
            "remediation_plan": (
                "Surface photon_energy_convention explicitly in R3 spectrum/identity "
                "contracts (preserving legacy default only on registered replay paths) and "
                "align default landing tab in R6."
            ),
            "acceptance_criteria": (
                "G-R3 & G-R6: Photon energy convention is explicit in every SpectrumV2/API "
                "metadata response; landing view matches authoritative workflow."
            ),
            "target_phase": "R3/R6",
        },
    ]

    return {
        "schema_version": "v08-r0-tech-debt-register/1",
        "baseline_commit": "19a5d5ba75275e27a51eb91dd3d7b7e2b8081774",
        "counts_by_severity": dict(sorted(Counter(i["severity"] for i in items).items())),
        "counts_by_status": dict(sorted(Counter(i["status"] for i in items).items())),
        "items": items,
    }


def run_a03_a04_numerical_check() -> dict[str, Any]:
    """Run deterministic single-factor A03/A04 verification using local NIST raw data."""
    import tempfile

    import numpy as np

    from arspectwin.simulate.broadband_forward import (
        BroadbandForwardParameters,
        VacuumPlasmaSourceInput,
        calculate_vacuum_plasma_source,
    )
    from arspectwin.simulate.line_catalog import load_nist_line_source
    from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest, _entry_identity

    ar_i_manifest = ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"
    ar_ii_manifest = ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"
    try:
        neutral = load_nist_line_source(ar_i_manifest, ROOT, "Ar I")
        ion = load_nist_line_source(ar_ii_manifest, ROOT, "Ar II")
    except (FileNotFoundError, OSError, ValueError) as exc:
        return {"available": False, "reason": str(exc)}
    if neutral.snapshot is None or ion.snapshot is None:
        return {"available": False, "reason": "atomic snapshot missing computable transitions"}

    with tempfile.TemporaryDirectory(prefix="arspec-v08r0-") as tmp_dir:
        svc = VirtualLabService(source_root=ROOT, runs_root=Path(tmp_dir))
        base = {
            "species_mode": "ar_i",
            "source_min_nm": 740.0,
            "source_max_nm": 820.0,
            "source_sampling_fwhm_nm": 0.05,
            "excitation_temperature_eV": 1.0,
            "gas_temperature_K": 600.0,
            "line_of_sight_m": 0.10,
            "total_upper_column_density_m2": 1.0e15,
        }

        col_rows = []
        ref_sd = None
        for col in (1.0e13, 1.0e15, 1.0e17):
            req = VirtualPhysicsRequest(**{**base, "total_upper_column_density_m2": col})
            entry = svc._synthesize_entry(req)
            ident = _entry_identity(entry)
            sd = entry.emergent.spectral_density
            if ref_sd is None:
                ref_sd = sd.copy()
            col_rows.append(
                {
                    "total_upper_column_density_m2": col,
                    "integral_W_m2_sr": float(np.trapezoid(sd, entry.emergent.wavelength_m)),
                    "max_abs_diff_vs_first": float(np.max(np.abs(sd - ref_sd))),
                    "physical_state_sha256": ident.physical_state_sha256,
                    "spectrum_sha256": entry.spectrum_sha256,
                }
            )

        zero_errors = {}
        for mode in ("ar_i", "ar_i_ar_ii"):
            req = VirtualPhysicsRequest(**{**base, "species_mode": mode, "ar_ii_ion_fraction": 0.0})
            try:
                svc._synthesize_entry(req)
                zero_errors[mode] = None
            except Exception as exc:  # noqa: BLE001
                zero_errors[mode] = type(exc).__name__

        # Direct branch comparison for r=0.5
        p_ng = BroadbandForwardParameters(
            population_mode="boltzmann_neutral_gas",
            wavelength_min_nm=400.0,
            wavelength_max_nm=500.0,
            excitation_temperature_eV=1.0,
            ar_ii_excitation_temperature_eV=1.8,
            neutral_argon_density_m3=1.0e20,
            line_of_sight_m=0.10,
            include_ar_ii=True,
            ar_ii_ion_fraction=0.5,
            photon_energy_convention="level_energy_difference",
            include_detector_noise=False,
        )
        res_ng = calculate_vacuum_plasma_source(
            VacuumPlasmaSourceInput(
                parameters=p_ng,
                neutral_snapshot=neutral.snapshot,
                ion_snapshot=ion.snapshot,
                source_bounds_m=(400e-9, 500e-9),
                sampling_fwhm_m=0.05e-9,
            )
        )
        p_uc = BroadbandForwardParameters(
            population_mode="boltzmann_upper_column",
            wavelength_min_nm=400.0,
            wavelength_max_nm=500.0,
            excitation_temperature_eV=1.0,
            ar_ii_excitation_temperature_eV=1.8,
            total_upper_column_density_m2=1.0e15,
            line_of_sight_m=0.10,
            include_ar_ii=True,
            ar_ii_ion_fraction=0.5,
            photon_energy_convention="level_energy_difference",
            include_detector_noise=False,
        )
        res_uc = calculate_vacuum_plasma_source(
            VacuumPlasmaSourceInput(
                parameters=p_uc,
                neutral_snapshot=neutral.snapshot,
                ion_snapshot=ion.snapshot,
                source_bounds_m=(400e-9, 500e-9),
                sampling_fwhm_m=0.05e-9,
            )
        )

    return {
        "available": True,
        "a03_virtual_lab_column_sweep": col_rows,
        "a04_zero_boundary_exception_types": zero_errors,
        "a04_r05_neutral_gas_ion_density_m3": res_ng.assumptions.line_ion_density_m3,
        "a04_r05_upper_column_ion_density_m3": res_uc.assumptions.line_ion_density_m3,
        "a04_r05_neutral_gas_ar_ii_radiance_W_m2_sr": res_ng.radiance.ion_line_total_W_m2_sr,
        "a04_r05_upper_column_ar_ii_radiance_W_m2_sr": res_uc.radiance.ion_line_total_W_m2_sr,
    }


def collect_all_inventories() -> dict[str, dict[str, Any]]:
    return {
        "module_inventory.json": build_module_inventory(),
        "dependency_baseline.json": scan_dependencies(),
        "entry_point_map.json": build_entry_point_map(),
        "capability_matrix.json": build_capability_matrix(),
        "frontend_inventory.json": build_frontend_inventory(),
        "tech_debt_register.json": build_tech_debt_register(),
    }


def _serialize(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Write docs/v08_r0/*.json inventories."
    )
    parser.add_argument(
        "--check", action="store_true", help="Verify docs/v08_r0/*.json & frozen contract."
    )
    parser.add_argument(
        "--verify-params",
        action="store_true",
        help="Run single-factor A03/A04 numerical verification against local NIST exports.",
    )
    args = parser.parse_args()

    blob = git_blob_sha1(ROOT / FROZEN_CONTRACT_V2_REL)
    if blob != EXPECTED_CONTRACT_V2_BLOB:
        parser.exit(
            1,
            f"Frozen contract_v2.py blob mismatch: "
            f"got {blob}, expected {EXPECTED_CONTRACT_V2_BLOB}\n",
        )

    inventories = collect_all_inventories()
    if args.write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        total_bytes = 0
        for filename, payload in inventories.items():
            text = _serialize(payload)
            raw = text.encode("utf-8")
            total_bytes += len(raw)
            (OUT_DIR / filename).write_bytes(raw)
        print(f"Wrote {len(inventories)} R0 inventories to docs/v08_r0/ ({total_bytes} bytes).")
        if total_bytes >= MAX_INVENTORY_TOTAL_BYTES:
            parser.exit(1, f"R0 inventory size {total_bytes} exceeds 1 MB limit.\n")

    if args.check:
        total_bytes = 0
        mismatches: list[str] = []
        for filename, payload in inventories.items():
            target = OUT_DIR / filename
            if not target.is_file():
                mismatches.append(f"missing {target.relative_to(ROOT).as_posix()}")
                continue
            actual = target.read_text(encoding="utf-8")
            expected = _serialize(payload)
            total_bytes += len(actual.encode("utf-8"))
            if actual != expected:
                mismatches.append(f"out-of-sync {target.relative_to(ROOT).as_posix()}")
        if mismatches:
            parser.exit(1, "V0.8-R0 inventory check failed: " + ", ".join(mismatches) + "\n")
        if total_bytes >= MAX_INVENTORY_TOTAL_BYTES:
            parser.exit(1, f"R0 inventory size {total_bytes} exceeds 1 MB limit.\n")
        dep = inventories["dependency_baseline.json"]
        print(
            f"V0.8-R0 baseline check passed: frozen contract_v2.py={blob[:12]}, "
            f"modules={dep['module_count']}, package_edges={dep['package_edge_count']}, "
            f"inventories={len(inventories)} files ({total_bytes} bytes < 1 MB)."
        )

    if args.verify_params:
        print(json.dumps(run_a03_a04_numerical_check(), indent=2, ensure_ascii=False))

    if not (args.write or args.check or args.verify_params):
        dep = inventories["dependency_baseline.json"]
        print(
            f"contract_v2_blob={blob} modules={dep['module_count']} "
            f"package_edges={dep['package_edge_count']} "
            f"l0_l6_nonconforming_edges={dep['l0_l6_nonconforming_or_scc_edge_count']}"
        )


if __name__ == "__main__":
    main()
