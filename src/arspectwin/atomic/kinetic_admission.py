"""Local data admission and sanitized status for the deferred Ar I/Ar II model."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Annotated, Literal

from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256, normalize_sha256, read_verified_bytes
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    Identifier,
    KineticApplicability,
    KineticUncertainty,
    Nonnegative,
)
from arspectwin.schemas import LicenseStatus, StrictModel

Digest = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]


class KineticArtifact(StrictModel):
    path: Identifier
    sha256: Digest


class KineticConversionAssumptions(StrictModel):
    """Structured source assumptions recorded alongside a local conversion receipt."""

    energy_zero_reference: Identifier | None = None
    binding_energy_eV: Nonnegative | None = None
    applicability: KineticApplicability | None = None
    uncertainty: KineticUncertainty | None = None

    @model_validator(mode="after")
    def require_assumption(self) -> KineticConversionAssumptions:
        if (
            self.energy_zero_reference is None
            and self.binding_energy_eV is None
            and self.applicability is None
            and self.uncertainty is None
        ):
            raise ValueError("conversion assumptions require at least one structured field")
        return self


class KineticSourceAdmission(StrictModel):
    """The review references point to actual decisions retained locally by the owner."""

    source_id: Identifier
    version: Identifier
    citation: Identifier
    raw: KineticArtifact
    authorization: Literal["awaiting", "approved_local_research", "denied"]
    permission_reference: Identifier | None = None
    scientific_review_reference: Identifier | None = None

    @model_validator(mode="after")
    def check_authorization_record(self) -> KineticSourceAdmission:
        if (self.authorization == "approved_local_research") != bool(self.permission_reference):
            raise ValueError("local authorization requires an explicit permission reference")
        return self


class KineticAdmissionManifest(StrictModel):
    schema_version: Literal["kinetic-admission/1"]
    sources: Annotated[tuple[KineticSourceAdmission, ...], Field(min_length=1)]
    normalized: KineticArtifact
    conversion_reference: Identifier
    required_process_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    required_radiative_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    conversion_assumptions: KineticConversionAssumptions | None = None


_ADMISSION_TOKEN = object()


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


@dataclass(frozen=True)
class AdmittedKinetics:
    dataset: AtomicKineticDataset
    manifest_sha256: str
    process_ids: frozenset[str]
    radiative_ids: frozenset[str]
    applicability: KineticApplicability | None = None
    _issued_by: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._issued_by is not _ADMISSION_TOKEN:
            raise ValueError("AdmittedKinetics must come from load_admitted_kinetics")


def _issue_admitted(
    dataset: AtomicKineticDataset,
    manifest_sha256: str,
    process_ids: frozenset[str],
    radiative_ids: frozenset[str],
    applicability: KineticApplicability | None,
) -> AdmittedKinetics:
    instance = object.__new__(AdmittedKinetics)
    object.__setattr__(instance, "dataset", dataset)
    object.__setattr__(instance, "manifest_sha256", manifest_sha256)
    object.__setattr__(instance, "process_ids", process_ids)
    object.__setattr__(instance, "radiative_ids", radiative_ids)
    object.__setattr__(instance, "applicability", applicability)
    object.__setattr__(instance, "_issued_by", _ADMISSION_TOKEN)
    instance.__post_init__()
    return instance


def require_channels(
    dataset: AtomicKineticDataset, *, process_ids: tuple[str, ...], radiative_ids: tuple[str, ...],
) -> None:
    """Reject uncovered channels; omission never means a zero rate."""
    missing_processes = set(process_ids) - {p.process_id for p in dataset.processes}
    missing_radiative = set(radiative_ids) - {t.transition_id for t in dataset.snapshot.transitions}
    if missing_processes or missing_radiative:
        raise ValueError(
            f"missing required kinetic processes: {sorted(missing_processes)}; "
            f"missing radiative transitions: {sorted(missing_radiative)}"
        )


def _local_path(root: Path, artifact: KineticArtifact, *, folder: str) -> Path:
    rel = PurePosixPath(artifact.path)
    if (
        not artifact.path
        or "\x00" in artifact.path
        or "\\" in artifact.path
        or ":" in artifact.path
        or PureWindowsPath(artifact.path).drive
        or rel.as_posix() != artifact.path
        or rel.parts[:1] != (folder,)
        or len(rel.parts) < 2
        or ".." in rel.parts
    ):
        raise ValueError(f"artifact requires a relative {folder}/ path")
    current = root
    for part in rel.parts:
        current = current / part
        if _is_link(current):
            raise ValueError(
                f"artifact path must not contain symbolic links or junctions: {artifact.path}"
            )
    resolved = (root / rel).resolve()
    directory = root / folder
    if _is_link(directory) or not resolved.is_relative_to(directory.resolve()):
        raise ValueError(f"artifact escapes approved local {folder}/ storage")
    return resolved


def load_admitted_kinetics(
    manifest_path: Path, *, data_root: Path, expected_manifest_sha256: str,
) -> AdmittedKinetics:
    """Verify a pinned review receipt, original bytes, normalized bytes and channels.

    This is a local library entry point. It does not enable a workbench solver or
    grant permission to copy any artifact into source, public builds or CI.
    """
    manifest_bytes, digest = read_verified_bytes(
        manifest_path, normalize_sha256(expected_manifest_sha256),
    )
    manifest = KineticAdmissionManifest.model_validate_json(manifest_bytes)
    process_ids = frozenset(manifest.required_process_ids)
    radiative_ids = frozenset(manifest.required_radiative_ids)
    if len(process_ids) != len(manifest.required_process_ids) or len(radiative_ids) != len(
        manifest.required_radiative_ids
    ):
        raise ValueError("duplicate required kinetic or radiative channel")
    sources = {entry.source_id: entry for entry in manifest.sources}
    if len(sources) != len(manifest.sources):
        raise ValueError("duplicate source admission records")
    for entry in manifest.sources:
        if (
            entry.authorization != "approved_local_research"
            or not entry.scientific_review_reference
        ):
            raise ValueError(
                f"source not authorized and scientifically reviewed: {entry.source_id}"
            )
    root = data_root.resolve(strict=True)
    for entry in manifest.sources:
        raw = _local_path(root, entry.raw, folder="raw")
        if file_sha256(raw) != normalize_sha256(entry.raw.sha256):
            raise ValueError(f"raw data hash mismatch: {entry.source_id}")
    converted = _local_path(root, manifest.normalized, folder="processed")
    content, _ = read_verified_bytes(converted, manifest.normalized.sha256)
    dataset = AtomicKineticDataset.model_validate_json(content)
    declared_sources = {s.source_id for s in dataset.snapshot.sources}
    if dataset.origin != "external" or set(sources) != declared_sources:
        raise ValueError("external dataset and source admission records do not match")
    for source in dataset.snapshot.sources:
        entry = sources[source.source_id]
        if (
            source.source_version != entry.version or source.source_hash != entry.raw.sha256
            or source.license_status == LicenseStatus.UNKNOWN
        ):
            raise ValueError(f"unbound normalized source: {source.source_id}")
    # An unresolved candidate is evidence, never a mapping for a consumed endpoint.
    mapped = {(m.source_id, m.candidates[0]) for m in dataset.mappings if m.status == "unique"}
    for process in dataset.processes:
        if not {
            (process.source_id, process.from_level_id), (process.source_id, process.to_level_id),
        } <= mapped:
            raise ValueError(f"process lacks approved level mappings: {process.process_id}")
    require_channels(
        dataset, process_ids=manifest.required_process_ids,
        radiative_ids=manifest.required_radiative_ids,
    )
    for line in dataset.snapshot.transitions:
        if line.transition_id in radiative_ids and not {
            (line.source_id, line.upper_level_id), (line.source_id, line.lower_level_id),
        } <= mapped:
            raise ValueError(f"transition lacks approved level mappings: {line.transition_id}")
    assumptions = manifest.conversion_assumptions
    applicability = assumptions.applicability if assumptions else None
    return _issue_admitted(dataset, digest, process_ids, radiative_ids, applicability)


class KineticDataRequirement(StrictModel):
    channel: str
    data_status: Literal["reference_available", "awaiting_data", "missing"]
    authorization_status: Literal["existing_scope", "awaiting_authorization", "undetermined"]
    evidence: str


class CoupledCRReadiness(StrictModel):
    """Public status only. It contains no file paths, rates or permission receipt details."""

    model_id: Literal["ar_ii_state_resolved_cr_kinetics"] = "ar_ii_state_resolved_cr_kinetics"
    status: Literal["blocked"] = "blocked"
    requirements: tuple[KineticDataRequirement, ...]


AR_COUPLED_CR_READINESS = CoupledCRReadiness(requirements=(
    KineticDataRequirement(
        channel="Ar I / Ar II 能级与辐射跃迁", data_status="reference_available",
        authorization_status="existing_scope", evidence="NIST ASD 本地光谱参考，跨源态映射待审查。",
    ),
    KineticDataRequirement(
        channel="Ar I 激发与退激发", data_status="reference_available",
        authorization_status="existing_scope",
        evidence="Puech、NGFSRDW 与现有反向构造需核对覆盖和适用域。",
    ),
    KineticDataRequirement(
        channel="Ar II 激发与退激发", data_status="awaiting_data",
        authorization_status="awaiting_authorization", evidence="等待 ADF04 授权和论文作者回复。",
    ),
    KineticDataRequirement(
        channel="Ar I → Ar II 电离", data_status="awaiting_data",
        authorization_status="awaiting_authorization",
        evidence="ADF07 有公开目录，末态分配和原表待核对。",
    ),
    KineticDataRequirement(
        channel="Ar II → Ar I 复合", data_status="missing",
        authorization_status="undetermined",
        evidence="低电荷逐态复合资料、边界和速率核验尚待闭合。",
    ),
    KineticDataRequirement(
        channel="有效电荷态对照", data_status="awaiting_data",
        authorization_status="awaiting_authorization",
        evidence="ADF11 SCD/ACD 独立对照，PRB 用于辐射功率。",
    ),
))
