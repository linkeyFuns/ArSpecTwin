# ruff: noqa: E501
"""Canonical Ar I 4s metastable/resonance classification shared by research scripts."""

from __future__ import annotations

from typing import Any

# NIST identity (DOI 10.1088/1361-6463/aa7d67):
# T02 = 2[3/2]* J=2 (1s5) metastable; T04 = 2[1/2]* J=0 (1s3) metastable.
# T03 = 2[3/2]* J=1 (1s4) resonance; T05 = 2[1/2]* J=1 (1s2) resonance.
AR1_4S_METASTABLE_IDS = ("ArI:T02", "ArI:T04")
AR1_4S_RESONANCE_IDS = ("ArI:T03", "ArI:T05")
AR1_4S_ALL_IDS = ("ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05")
AR1_4S_TERMS = {
    "ArI:T02": ("2[3/2]*", "2", "metastable"),
    "ArI:T03": ("2[3/2]*", "1", "resonance"),
    "ArI:T04": ("2[1/2]*", "0", "metastable"),
    "ArI:T05": ("2[1/2]*", "1", "resonance"),
}


def _field(level: Any, name: str, default: Any = None) -> Any:
    if isinstance(level, dict):
        return level.get(name, default)
    return getattr(level, name, default)


def ar1_4s_state_ids(levels: Any) -> list[str]:
    return sorted(
        str(_field(level, "level_id")) for level in levels
        if str(_field(level, "species")) == "ArI" and ".4s" in str(_field(level, "configuration", "") or "")
    )


def split_ar1_4s_ids(available_ids: Any) -> dict[str, list[str]]:
    available = {str(item) for item in available_ids}
    metastable = [sid for sid in AR1_4S_METASTABLE_IDS if sid in available]
    resonance = [sid for sid in AR1_4S_RESONANCE_IDS if sid in available]
    return {
        "all_4s": sorted(sid for sid in available if sid in AR1_4S_ALL_IDS),
        "metastable": metastable,
        "resonance": resonance,
    }


def classify_ar1_4s_levels(levels: Any) -> dict[str, list[str]]:
    return split_ar1_4s_ids(ar1_4s_state_ids(levels))
