"""Thin contracts for the independent external verification layer (ADR-0031).

External reference codes (ColRadPy, FAC, OPEN-ADAS effective products, literature,
and calibrated experiments) exchange standardized summaries through this contract
without becoming mandatory runtime dependencies of the autonomous CR kernel.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from arspectwin.schemas import StrictModel

VerificationCategory = Literal[
    "solver_verification",
    "model_comparison",
    "experimental_validation",
]
ExternalSourceKind = Literal[
    "ColRadPy",
    "FAC",
    "ADF11",
    "ADF15",
    "literature",
    "experiment",
    "other",
]
ReferenceDigest = Annotated[str, Field(pattern=r"^(?:sha256:)?[0-9a-f]{64}$")]


class ExternalReferenceSpec(StrictModel):
    """Identity and provenance of an external reference program, product, or experiment."""

    name: str = Field(min_length=1)
    kind: ExternalSourceKind
    version: str = Field(min_length=1)
    reference_uri_or_doi: str | None = None
    same_atomic_dataset: bool
    dataset_sha256: ReferenceDigest | None = None
    asset_sha256_by_role: dict[str, ReferenceDigest] = Field(default_factory=dict)
    experiment_id: str | None = Field(default=None, min_length=1)


class ExternalVerificationDiscrepancy(StrictModel):
    """Standardized discrepancy metrics separating populations, PECs, ratios, and spectra."""

    max_population_relative_diff: float | None = Field(default=None, ge=0.0)
    max_charge_fraction_absolute_diff: float | None = Field(default=None, ge=0.0, le=1.0)
    max_emission_coeff_relative_diff: float | None = Field(default=None, ge=0.0)
    max_key_line_ratio_relative_diff: float | None = Field(default=None, ge=0.0)
    spectrum_overall_error: float | None = Field(default=None, ge=0.0)
    notes: str | None = None


class ExternalVerificationReport(StrictModel):
    """Structured comparison record enforcing separation of the three verification classes."""

    schema_version: Literal["external-verification-report/1"] = "external-verification-report/1"
    category: VerificationCategory
    run_condition_identity: str = Field(min_length=1)
    arspectwin_model_id: str = Field(min_length=1)
    arspectwin_dataset_sha256: str = Field(pattern=r"^(?:sha256:)?[0-9a-f]{64}$")
    reference: ExternalReferenceSpec
    discrepancy: ExternalVerificationDiscrepancy
    applicability_scope: str = Field(min_length=1)
    validates_physical_data_truth: bool = False

    @model_validator(mode="after")
    def _enforce_verification_semantics(self) -> ExternalVerificationReport:
        if self.validates_physical_data_truth and self.category != "experimental_validation":
            raise ValueError("validates_physical_data_truth requires experimental_validation")
        if self.reference.same_atomic_dataset:
            reference_hash = self.reference.dataset_sha256
            if reference_hash is not None and reference_hash.removeprefix(
                "sha256:"
            ) != self.arspectwin_dataset_sha256.removeprefix("sha256:"):
                raise ValueError("same_atomic_dataset=True requires matching dataset SHA-256")
        if self.category == "solver_verification":
            if not self.reference.same_atomic_dataset:
                raise ValueError(
                    "solver_verification requires same_atomic_dataset=True; "
                    "use model_comparison when atomic data differ"
                )
            if self.validates_physical_data_truth:
                raise ValueError(
                    "solver_verification with identical atomic data cannot claim "
                    "validates_physical_data_truth=True"
                )
        elif self.category == "experimental_validation" and (
            self.reference.kind != "experiment" or not self.reference.experiment_id
        ):
            raise ValueError(
                "experimental_validation requires reference.kind='experiment' "
                "and a non-empty experiment_id"
            )
        return self
