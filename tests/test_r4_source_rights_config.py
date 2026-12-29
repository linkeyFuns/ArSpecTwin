"""Unit checks for declarative R4 source-rights config and registry-driven model selection."""

from __future__ import annotations

from scripts.r4_audit_model_sources import (
    DEFAULT_SOURCE_RIGHTS_PATH,
    load_source_rights,
    resolve_model_ids,
)


def test_load_source_rights_contains_expected_sources() -> None:
    rights = load_source_rights(DEFAULT_SOURCE_RIGHTS_PATH)
    assert "openadas-adf04-ssh42" in rights
    assert "mcelroy-2024-ar2-adf04" in rights
    assert rights["mcelroy-2024-ar2-adf04"][3] == "author_authorization_with_citation_recorded"


def test_resolve_model_ids_reads_registry_and_allows_subset_override() -> None:
    registry = {
        "models": [
            {"model_id": "crv12_306state", "asset_id": "crv12_306state"},
            {"model_id": "crv13_m10_explicit_560", "asset_id": "crv13_m10_explicit_560"},
            {"model_id": "no_asset_model"},
        ]
    }
    assert resolve_model_ids(registry, requested=None) == (
        "crv12_306state",
        "crv13_m10_explicit_560",
    )
    assert resolve_model_ids(
        registry,
        requested=None,
        configured_defaults=["crv12_306state", "crv13_mcelroy45_explicit_560"],
    ) == ("crv12_306state", "crv13_mcelroy45_explicit_560")
    assert resolve_model_ids(registry, requested=["crv12_306state"]) == ("crv12_306state",)
