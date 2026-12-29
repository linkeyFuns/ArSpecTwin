"""Unit tests for ADR-0031 D0-D3 data-layer mapping and external verification contracts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from arspectwin.atomic.data_hub.models import (
    ASSET_LAYER_TO_DATA_LAYER,
    data_layer_for_asset_layer,
)
from arspectwin.simulate.external_verification import (
    ExternalReferenceSpec,
    ExternalVerificationDiscrepancy,
    ExternalVerificationReport,
)

SHA_A = "0" * 64


def test_asset_layer_to_data_layer_mapping_is_complete() -> None:
    assert ASSET_LAYER_TO_DATA_LAYER["raw_source"] == "D0"
    assert ASSET_LAYER_TO_DATA_LAYER["theory_raw"] == "D0"
    assert data_layer_for_asset_layer("normalized_candidate") == "D1"
    assert data_layer_for_asset_layer("verified") == "D1"
    assert data_layer_for_asset_layer("frozen_cr_dataset") == "D2"


def test_solver_verification_requires_same_dataset_and_forbids_truth_claim() -> None:
    report = ExternalVerificationReport(
        category="solver_verification",
        run_condition_identity="cond-te1.5-ne1e17",
        arspectwin_model_id="crv13_mcelroy250_internal_ar2",
        arspectwin_dataset_sha256=SHA_A,
        reference=ExternalReferenceSpec(
            name="ColRadPy",
            kind="ColRadPy",
            version="1.1",
            same_atomic_dataset=True,
            dataset_sha256=SHA_A,
        ),
        discrepancy=ExternalVerificationDiscrepancy(max_population_relative_diff=1.0e-12),
        applicability_scope="Fixed Ar II density single-condition matrix check",
    )
    assert report.validates_physical_data_truth is False

    with pytest.raises(ValidationError, match="same_atomic_dataset=True"):
        ExternalVerificationReport(
            category="solver_verification",
            run_condition_identity="cond-1",
            arspectwin_model_id="crv12_306state",
            arspectwin_dataset_sha256=SHA_A,
            reference=ExternalReferenceSpec(
                name="ColRadPy",
                kind="ColRadPy",
                version="1.1",
                same_atomic_dataset=False,
            ),
            discrepancy=ExternalVerificationDiscrepancy(),
            applicability_scope="invalid mismatch",
        )

    with pytest.raises(ValidationError, match="validates_physical_data_truth"):
        ExternalVerificationReport(
            category="solver_verification",
            run_condition_identity="cond-1",
            arspectwin_model_id="crv12_306state",
            arspectwin_dataset_sha256=SHA_A,
            reference=ExternalReferenceSpec(
                name="ColRadPy",
                kind="ColRadPy",
                version="1.1",
                same_atomic_dataset=True,
            ),
            discrepancy=ExternalVerificationDiscrepancy(),
            applicability_scope="invalid claim",
            validates_physical_data_truth=True,
        )


def test_model_comparison_and_experimental_validation_contracts() -> None:
    comp = ExternalVerificationReport(
        category="model_comparison",
        run_condition_identity="cond-te1.5-ne1e17",
        arspectwin_model_id="crv13_mcelroy45_explicit_560",
        arspectwin_dataset_sha256=SHA_A,
        reference=ExternalReferenceSpec(
            name="OPEN-ADAS ADF15",
            kind="ADF15",
            version="2024",
            same_atomic_dataset=False,
        ),
        discrepancy=ExternalVerificationDiscrepancy(max_emission_coeff_relative_diff=0.12),
        applicability_scope="PEC benchmark only; never ingested into explicit rate matrix",
    )
    assert comp.category == "model_comparison"

    with pytest.raises(ValidationError, match="reference.kind='experiment'"):
        ExternalVerificationReport(
            category="experimental_validation",
            run_condition_identity="cond-exp",
            arspectwin_model_id="crv12_306state",
            arspectwin_dataset_sha256=SHA_A,
            reference=ExternalReferenceSpec(
                name="ColRadPy",
                kind="ColRadPy",
                version="1.1",
                same_atomic_dataset=True,
            ),
            discrepancy=ExternalVerificationDiscrepancy(),
            applicability_scope="must fail",
        )
