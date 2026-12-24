# ruff: noqa: E501
"""Adapters for locally retrieved NIFS ALADDIN and IEEJ public Ar cross-section data."""

from __future__ import annotations

import math
import re
from pathlib import Path

from .adapters import CrossSectionData, NormalizedBundle, _asset_file_paths
from .models import AssetRecord, ParsedSummary


def parse_aladdin_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    cross_sections: list[CrossSectionData] = []
    notes: list[str] = []
    warnings = [
        "ground-state ionization only (Ar+00=ArI, Ar+01=ArII); no excited-state channels",
        "free public NIFS ALADDIN data with citation/acknowledgement; redistribution review required",
    ]
    for path in _asset_file_paths(root, asset):
        if "ground_ionization" not in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        meta_match = re.search(r"\$\s*ION\s+e\s+Ar\s*\[\+(\d+)\]\s*\(G\)", text)
        if meta_match is None:
            raise ValueError(f"ALADDIN file missing Ar charge-state header: {path.name}")
        charge_plus = int(meta_match.group(1))
        doc_match = re.search(r"DOC=([^\s<]+)", text)
        acc_match = re.search(r"ACC=([A-Z])", text)
        rows = re.findall(r"<TR ALIGN=CENTER><TD>([^<]+)</TD><TD>([^<]+)</TD></TR>", text)
        if not rows:
            raise ValueError(f"ALADDIN file has no numeric table: {path.name}")
        energies: list[float] = []
        sigmas_m2: list[float] = []
        for energy_text, sigma_text in rows:
            energy = float(energy_text)
            sigma_cm2 = float(sigma_text)
            if not math.isfinite(energy) or energy <= 0.0:
                raise ValueError(f"invalid ALADDIN energy in {path.name}: {energy_text}")
            if not math.isfinite(sigma_cm2) or sigma_cm2 < 0.0:
                raise ValueError(f"invalid ALADDIN cross section in {path.name}: {sigma_text}")
            energies.append(energy)
            sigmas_m2.append(sigma_cm2 * 1e-4)
        if any(b <= a for a, b in zip(energies, energies[1:], strict=False)):
            raise ValueError(f"ALADDIN energy grid not strictly increasing: {path.name}")
        species = "ArI" if charge_plus == 0 else "ArII"
        target_hint = "ArI:T01" if charge_plus == 0 else "ArII:T01"
        cross_sections.append(
            CrossSectionData(
                source_id=asset.asset_id,
                process_id=f"aladdin:Ar+{charge_plus:02d}:ground_ionization",
                species=species,
                charge=charge_plus,
                process="ionization",
                target=f"Ar ground state (+{charge_plus:02d}); {target_hint}",
                threshold_eV=energies[0],
                energy_grid_eV=tuple(energies),
                cross_section_m2=tuple(sigmas_m2),
                source_unit="eV; cm^2",
                canonical_unit="eV; m^2",
                conversion_factor_to_si=1e-4,
                mapping_status=f"ground-state explicit Ar+{charge_plus:02d} -> {target_hint}; no excited channel mapping",
            )
        )
        notes.append(
            f"{path.name}: Ar+{charge_plus:02d}, points={len(energies)}, E_range_eV={energies[0]:.4g}-{energies[-1]:.4g}, "
            f"ACC={acc_match.group(1) if acc_match else '?'}, DOC={doc_match.group(1) if doc_match else '?'}"
        )
    if not cross_sections:
        raise ValueError("ALADDIN asset contains no ground ionization files")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="nifs_aladdin_html",
        source_unit="eV; cm^2",
        canonical_unit="eV; m^2",
        conversion_factor_to_si=1e-4,
        records=len(cross_sections),
        levels=0,
        transitions=0,
        processes=len(cross_sections),
        grids={
            "energy_points": {item.process_id: len(item.energy_grid_eV) for item in cross_sections},
            "threshold_eV": {item.process_id: item.threshold_eV for item in cross_sections},
            "strictly_increasing": True,
        },
        mapping_status="explicit ground-state charge mapping only",
        notes=tuple(notes),
        warnings=tuple(warnings),
    )
    return NormalizedBundle(summary=summary, cross_sections=tuple(cross_sections))


def parse_ieej_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    cross_sections: list[CrossSectionData] = []
    notes: list[str] = []
    for path in _asset_file_paths(root, asset):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not lines:
            continue
        header = lines[0].split()
        if len(header) < 3:
            raise ValueError(f"IEEJ header invalid: {path.name}")
        n_process = int(header[2])
        cursor = 1
        for _ in range(n_process):
            while cursor < len(lines) and not lines[cursor].strip():
                cursor += 1
            if cursor >= len(lines):
                raise ValueError(f"IEEJ truncated block title: {path.name}")
            title = lines[cursor].strip()
            cursor += 1
            block_header = lines[cursor].split()
            if len(block_header) < 2:
                raise ValueError(f"IEEJ invalid block header: {title}")
            n_points = int(block_header[0])
            threshold = float(block_header[1])
            cursor += 1
            energies: list[float] = []
            sigmas_m2: list[float] = []
            for _row in range(n_points):
                if cursor >= len(lines):
                    raise ValueError(f"IEEJ truncated rows in {title}")
                parts = lines[cursor].split()
                cursor += 1
                if len(parts) < 2:
                    raise ValueError(f"IEEJ invalid row in {title}")
                energy = float(parts[0])
                sigma_unit = float(parts[1])
                if not math.isfinite(energy) or energy < 0.0:
                    raise ValueError(f"invalid IEEJ energy in {title}: {parts[0]}")
                if not math.isfinite(sigma_unit) or sigma_unit < 0.0:
                    raise ValueError(f"invalid IEEJ cross section in {title}: {parts[1]}")
                energies.append(energy)
                sigmas_m2.append(sigma_unit * 1e-20)
            lowered = title.lower()
            if "ionization" in lowered:
                process = "ionization"
            elif "excitation" in lowered:
                process = "excitation"
            elif "elastic" in lowered:
                process = "elastic"
            else:
                process = "other"
            if any(b <= a for a, b in zip(energies, energies[1:], strict=False)):
                raise ValueError(f"IEEJ energy grid not strictly increasing in {title}")
            cross_sections.append(
                CrossSectionData(
                    source_id=asset.asset_id,
                    process_id=f"ieej:ar1:{process}:{len(cross_sections) + 1}",
                    species="ArI",
                    charge=0,
                    process=process,
                    target=title,
                    threshold_eV=max(threshold, 0.0),
                    energy_grid_eV=tuple(energies),
                    cross_section_m2=tuple(sigmas_m2),
                    source_unit="eV; 10^-16 cm^2",
                    canonical_unit="eV; m^2",
                    conversion_factor_to_si=1e-20,
                    mapping_status="IEEJ grouped channel label only; no state-resolved mapping",
                )
            )
            notes.append(f"{title}: points={n_points}, threshold_eV={threshold:.4g}, E_max_eV={energies[-1]:.4g}")
        if cursor < len(lines) and any(line.strip() for line in lines[cursor:]):
            raise ValueError(f"IEEJ parser left unparsed content in {path.name}")
    if not cross_sections:
        raise ValueError("IEEJ asset contains no processes")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="nifs_ieej_ascii",
        source_unit="eV; 10^-16 cm^2",
        canonical_unit="eV; m^2",
        conversion_factor_to_si=1e-20,
        records=len(cross_sections),
        levels=0,
        transitions=0,
        processes=len(cross_sections),
        grids={
            "process_count": len(cross_sections),
            "process_types": sorted({item.process for item in cross_sections}),
            "strictly_increasing": True,
        },
        mapping_status="grouped Ar I channels only; excitation groups not state-resolved",
        notes=tuple(notes),
        warnings=(
            "IEEJ excitation groups unresolved to CR state IDs",
            "free public NIFS/IEEJ data with citation; redistribution review required",
        ),
    )
    return NormalizedBundle(summary=summary, cross_sections=tuple(cross_sections))
