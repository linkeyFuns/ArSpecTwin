# ruff: noqa: E501
"""Adapter for local print-table transcription (Ochkin Table 5.3 Ar I metastable transitions)."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from .models import AssetRecord, ParsedSummary
from .records import NormalizedBundle, RadiativeTransitionData, asset_file_paths


def parse_ochkin_table5p3_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    transitions: list[RadiativeTransitionData] = []
    warnings: list[str] = [
        "secondary rounded print compilation; cross-check against NIST ASD/primary references before use",
        "print transcription local-only; copyrighted book not redistributed",
    ]
    for path in asset_file_paths(root, asset):
        if path.suffix != ".csv":
            continue
        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for index, row in enumerate(rows, start=1):
            wavelength = float(row["wavelength_source_nm"])
            a_value = float(row["A_ul_s-1"])
            f_value = float(row["f_lu"])
            g_l = int(row["g_l"])
            g_u = int(row["g_u"])
            if not math.isfinite(wavelength) or wavelength <= 0.0:
                raise ValueError(f"invalid print wavelength row {index}")
            if not math.isfinite(a_value) or a_value <= 0.0:
                raise ValueError(f"invalid print A value row {index}")
            if not math.isfinite(f_value) or f_value < 0.0:
                raise ValueError(f"invalid print oscillator strength row {index}")
            if g_l <= 0 or g_u <= 0:
                raise ValueError(f"invalid print statistical weights row {index}")
            transitions.append(
                RadiativeTransitionData(
                    source_id=asset.asset_id,
                    transition_id=f"ochkin_t5p3_row{index:02d}",
                    upper_level_id=f"{row['excited_term']} on {row['metastable_term']}",
                    lower_level_id=str(row["metastable_term"]),
                    wavelength_nm=wavelength,
                    wavelength_medium="print_table_unspecified",
                    einstein_a_s=a_value,
                    mapping_status="print_table_terms_only; no CR state mapping inferred",
                )
            )
    if not transitions:
        raise ValueError("Ochkin print table asset has no CSV rows")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="ochkin_print_table_csv",
        source_unit="nm; s^-1; f_lu dimensionless",
        canonical_unit="nm; s^-1; f_lu dimensionless",
        conversion_factor_to_si=1.0,
        records=len(transitions),
        levels=0,
        transitions=len(transitions),
        processes=0,
        grids={"source_table": "Ochkin (2009) Table 5.3 continued, p.253", "medium": "print_unspecified"},
        mapping_status="print_table_term_labels_only; NIST cross-match performed separately",
        notes=(
            "local print transcription of Ar I 4s/4s' metastable transitions",
            "values are rounded secondary print data; not admitted to baseline",
        ),
        warnings=tuple(warnings),
    )
    return NormalizedBundle(summary=summary, transitions=tuple(transitions))
