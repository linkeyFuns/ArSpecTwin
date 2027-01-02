# ruff: noqa: E501
"""Local-only archive for complete CR research results under the controlled runs directory.

Reuses the existing ``runs/`` root, 12-hex run ids, path guards and atomic replacement
helpers.  This is a minimal persistence adapter for ``CRResearchResult``; it is not a
second scientific solver or a parallel workflow platform.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from shutil import rmtree
from stat import S_ISREG
from threading import Lock
from typing import Any, Literal, cast

from pydantic import ConfigDict

from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.continuous_temperature import CONTINUOUS_TEMPERATURE_POLICIES
from arspectwin.kinetics.rate_evaluation import MCELROY_TEMPERATURE_POLICY
from arspectwin.schemas import StrictModel
from arspectwin.simulate.cr_model_registry import condition_identity, get_model_entry, load_registry
from arspectwin.simulate.cr_research import (
    MCELROY_MODEL_IDS,
    NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX,
    CRResearchKeyLine,
    CRResearchRequest,
    CRResearchResult,
    _cr_condition_identity,
    _license_for_entry,
    cr_spectrum_identities,
    legacy_cr_spectrum_identities,
    optical_diagnostic_identity,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path

ARCHIVE_SCHEMA_VERSION = "cr-research-archive/1.1.0"
_LEGACY_SCHEMA_VERSION = "cr-research-archive/1.0.0"
ARCHIVE_STATUS = "research_result_only"
ARCHIVE_FILES = ("manifest.json", "request.json", "result.json")
_ARCHIVE_FILE_PATTERN = re.compile(r"^(manifest|request|result)\.json$")

_IDENTITY_FIELDS = (
    "model_id", "model_version", "dataset_sha256", "dataset_schema_version",
    "snapshot_id", "condition_identity", "observation_identity", "input",
    "model_scope", "temperature_evaluation",
)
_PROVENANCE_FIELDS = ("asset_resolution_mode", "source_versions", "license_access")
_QUALITY_FIELDS = (
    "applicability_status", "applicability_basis", "truncation_passed",
    "adjacent_update_passed", "observed_truncation_differences",
    "observed_net_flux_abs_differences_m3_s", "failed_criteria", "warnings",
    "research_only", "production_admission", "experimental_validation",
    "wavelength_medium",
)
_EXCLUDED_FIELDS = {"timings_s"}
_R42_EMISSIVITY_FIELDS = {"emissivity_W_m3_sr_nm", "species_emissivity_W_m3_sr_nm"}
_R413_RESULT_FIELDS = frozenset({"charge_balance", "state_constraint"})
_R413_FORWARD_FIELDS = frozenset({
    "species_instrument_expected_counts", "species_summary", "quantity_semantics",
})
_MANIFEST_RESULT_FIELDS = (
    "model_id", "model_version", "dataset_sha256", "dataset_schema_version",
    "snapshot_id", "source_versions", "asset_resolution_mode", "condition_identity",
    "observation_identity", "input", "applicability_status", "applicability_basis",
    "temperature_evaluation", "truncation_passed", "adjacent_update_passed",
    "failed_criteria", "warnings", "ne_m3", "solver_acceptance", "fractions",
    "line_count", "key_lines",
)
_MANIFEST_METADATA = {
    "status": ARCHIVE_STATUS, "task_id": "CR_RESEARCH", "execution_status": "completed",
    "run_kind": "cr_research", "research_only": True, "production_admission": False,
    "experimental_validation": False,
}
_MANIFEST_BASE_FIELDS = frozenset(_MANIFEST_RESULT_FIELDS) | _MANIFEST_METADATA.keys() | {
    "schema_version", "run_id", "archived_at", "identities", "request_sha256",
    "result_content_sha256", "result_stored_sha256",
}


def _canonical_bytes(payload: object) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _digest(payload: object) -> str:
    return sha256(_canonical_bytes(payload)).hexdigest()


def _strict_json_loads(text: str) -> Any:
    def reject_constant(token: str) -> Any:
        raise ValueError(f"non-canonical JSON constant: {token}")

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, value in pairs:
            if key in values:
                raise ValueError(f"duplicate JSON key: {key}")
            values[key] = value
        return values

    return json.loads(text, parse_constant=reject_constant, object_pairs_hook=reject_duplicates)


def _result_without_timings(result: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(result)
    normalized.pop("timings_s", None)
    return normalized


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class CRResearchArchiveSaveRequest(StrictModel):
    result: CRResearchResult


class CRResearchArchiveSummary(StrictModel):
    model_config = ConfigDict(allow_inf_nan=False)

    schema_version: str = ARCHIVE_SCHEMA_VERSION
    run_id: str
    archived_at: str
    status: Literal["research_result_only"] = "research_result_only"
    research_only: Literal[True] = True
    production_admission: Literal[False] = False
    experimental_validation: Literal[False] = False
    model_id: str
    model_version: str
    dataset_sha256: str
    dataset_schema_version: str
    snapshot_id: str
    source_versions: dict[str, str]
    asset_resolution_mode: str
    condition_identity: str
    observation_identity: str
    input: CRResearchRequest
    applicability_status: str
    applicability_basis: str
    temperature_evaluation: str
    truncation_passed: bool | None
    adjacent_update_passed: bool | None
    failed_criteria: list[str]
    warnings: list[str]
    ne_m3: float
    solver_acceptance: dict[str, bool | None]
    fractions: dict[str, float]
    line_count: int
    key_lines: list[CRResearchKeyLine]
    request_sha256: str
    result_content_sha256: str
    result_stored_sha256: str
    run_relative_path: str


class CRResearchArchiveList(StrictModel):
    runs: list[CRResearchArchiveSummary]
    total_runs: int
    root_relative_path: str
    archive_available: bool


class CRResearchArchiveDetail(StrictModel):
    summary: CRResearchArchiveSummary
    manifest: dict[str, Any]
    result: CRResearchResult


class CRResearchArchiveDeleteResponse(StrictModel):
    run_id: str
    deleted: bool
    message: str


class CRResearchIdentitySnapshot(StrictModel):
    model_id: str
    model_version: str
    dataset_sha256: str
    dataset_schema_version: str
    snapshot_id: str
    condition_identity: str
    observation_identity: str
    input: CRResearchRequest
    model_scope: str
    temperature_evaluation: str
    asset_resolution_mode: str


class CRResearchVerifyResponse(StrictModel):
    run_id: str
    verified: bool
    identity_matched: bool
    numerical_matched: bool
    quality_matched: bool
    provenance_matched: bool
    identity_mismatches: list[str]
    numerical_mismatches: list[str]
    quality_mismatches: list[str]
    provenance_mismatches: list[str]
    archived_identity: CRResearchIdentitySnapshot
    recomputed_identity: CRResearchIdentitySnapshot
    archived_result_content_sha256: str
    recomputed_result_content_sha256: str
    archived_asset_resolution_mode: str
    recomputed_asset_resolution_mode: str


class _StoredArchive:
    def __init__(self, root: Path, run_id: str, manifest: dict[str, Any],
                 request: CRResearchRequest, result: CRResearchResult,
                 raw_files: dict[str, bytes]) -> None:
        self.root = root
        self.run_id = run_id
        self.manifest = manifest
        self.request = request
        self.result = result
        self.raw_files = raw_files

    @property
    def summary(self) -> CRResearchArchiveSummary:
        return _summary_from_manifest(self.manifest, self.root)


def _inside_root(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise SimulatorInvalidRequestError("CR research archive path escapes the runs root")
    return resolved


def _safe_run_dir(root: Path, run_id: str) -> Path:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise SimulatorInvalidRequestError("CR research run ID must be 12 lowercase hex")
    raw = root / run_id
    try:
        reject_linked_path(raw)
        reject_linked_path(root)
    except ValueError as error:
        raise SimulatorUnavailableError("linked CR research archive path is rejected") from error
    return _inside_root(raw, root)


def _archive_file(directory: Path, root: Path, name: str) -> Path:
    if not _ARCHIVE_FILE_PATTERN.fullmatch(name):
        raise SimulatorInvalidRequestError("unsupported CR research archive file")
    raw = directory / name
    try:
        reject_linked_path(directory)
        reject_linked_path(raw)
        reject_linked_path(root)
    except ValueError as error:
        raise SimulatorUnavailableError("linked CR research archive path is rejected") from error
    target = _inside_root(raw, root)
    try:
        info = target.lstat()
    except (FileNotFoundError, NotADirectoryError) as error:
        raise SimulatorNotFoundError(f"CR research archive file missing: {name}") from error
    except OSError as error:
        raise SimulatorUnavailableError(f"CR research archive file inaccessible: {name}") from error
    if not S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SimulatorUnavailableError(f"CR research archive member is not a private regular file: {name}")
    return target


def _validate_mcelroy_node(request: CRResearchRequest) -> None:
    if request.model_id not in MCELROY_MODEL_IDS:
        return
    if request.temperature_policy in CONTINUOUS_TEMPERATURE_POLICIES:
        return
    temps = [float(request.te_eV)]
    if request.boundary is not None and request.boundary.hot_electron_temperature_eV is not None:
        temps.append(float(request.boundary.hot_electron_temperature_eV))
    for te in temps:
        index = round((te - 1.0) / 0.25)
        node = 1.0 + 0.25 * index
        if not 0 <= index <= 14 or abs(te - node) > 1e-9:
            raise ValueError(
                f"electron temperature {te:g} eV is not a verified McElroy temperature node "
                f"({MCELROY_TEMPERATURE_POLICY})"
            )


def _validate_result_identity(result: CRResearchResult) -> None:
    try:
        entry = get_model_entry(load_registry(), result.model_id)
    except KeyError as error:
        raise ValueError(f"unknown CR research model id: {result.model_id}") from error
    expected_sha = str(entry.get("dataset_sha256", ""))
    if not expected_sha or expected_sha != result.dataset_sha256:
        raise ValueError("result dataset hash does not match the current model registry")
    if result.model_version != str(entry.get("version_label", "")):
        raise ValueError("result model version does not match the current model registry")
    expected_scope = str(entry.get("model_scope", "full_coupled_cr"))
    if result.model_scope != expected_scope:
        raise ValueError("result model scope does not match the current model registry")
    if result.input.temperature_policy in CONTINUOUS_TEMPERATURE_POLICIES:
        expected_evaluation = str(result.input.temperature_policy)
    else:
        expected_evaluation = MCELROY_TEMPERATURE_POLICY if result.model_id in MCELROY_MODEL_IDS else "legacy_rate_tables"
    if result.temperature_evaluation != expected_evaluation:
        raise ValueError("result temperature evaluation policy does not match the model")
    if result.license_access != _license_for_entry(entry):
        raise ValueError("result license access does not match the current model registry")
    if result.input.model_id != result.model_id:
        raise ValueError("result input model id does not match result model id")
    supported_modes = [str(value) for value in entry.get("supported_modes", ["fixed_ne", "quasineutral"])]
    if result.input.mode == "specified_state":
        if expected_scope != "full_coupled_cr" or "fixed_ne" not in supported_modes:
            raise ValueError(
                f"mode 'specified_state' is not supported for model {result.model_id}"
            )
    elif result.input.mode not in supported_modes:
        raise ValueError(f"mode {result.input.mode!r} is not supported for model {result.model_id}")
    hard_bounds = entry.get("temperature_bounds_eV")
    if isinstance(hard_bounds, (list, tuple)) and len(hard_bounds) == 2:
        lo, hi = float(hard_bounds[0]), float(hard_bounds[1])
        if not lo <= float(result.input.te_eV) <= hi:
            raise ValueError(
                f"electron temperature {float(result.input.te_eV):g} eV outside hard domain "
                f"[{lo:g}, {hi:g}] eV for model {result.model_id}"
            )
        if (
            result.input.boundary is not None
            and result.input.boundary.hot_electron_temperature_eV is not None
            and not lo <= float(result.input.boundary.hot_electron_temperature_eV) <= hi
        ):
            raise ValueError(
                f"hot electron temperature {float(result.input.boundary.hot_electron_temperature_eV):g} eV "
                f"outside hard domain [{lo:g}, {hi:g}] eV for model {result.model_id}"
            )
    _validate_mcelroy_node(result.input)
    _validate_bound_identity(result)


def _validate_bound_identity(result: CRResearchResult, *, allow_legacy_read: bool = False) -> None:
    """Verify identity using archived inputs so a newer registry cannot invalidate old runs."""
    if result.input.model_id != result.model_id:
        raise ValueError("result input model id does not match result model id")
    if result.input.mode in ("fixed_ne", "specified_state") and result.ne_m3 != result.input.ne_m3:
        raise ValueError("fixed electron density differs from the archived input")
    require_solution_acceptance(result.solver_acceptance, mode=result.input.mode)
    expected_observation, source_id, instrument_id = cr_spectrum_identities(result.input, result.dataset_sha256)
    if allow_legacy_read and result.observation_identity != expected_observation and result.forward is not None:
        legacy_observation, legacy_source, legacy_instrument = legacy_cr_spectrum_identities(result.input, result.dataset_sha256)
        if (
            result.observation_identity == legacy_observation
            and result.forward.source_identity == legacy_source
            and result.forward.instrument_identity == legacy_instrument
        ):
            expected_observation, source_id, instrument_id = legacy_observation, legacy_source, legacy_instrument
    if result.observation_identity != expected_observation:
        raise ValueError("result observation identity does not match its input and dataset hash")
    if source_id is None:
        if result.forward is not None:
            raise ValueError("legacy input cannot have an independent source identity")
    elif (
        result.forward is None
        or result.forward.source_identity != source_id
        or result.forward.instrument_identity != instrument_id
    ):
        raise ValueError("forward source or instrument identity does not match the input")
    options = result.input.optical_diagnostics
    diagnostics = result.optical_diagnostics
    if options is None:
        if diagnostics is not None:
            raise ValueError("unrequested optical diagnostics in research result")
    elif (
        source_id is None or diagnostics is None
        or diagnostics.diagnostic_identity != optical_diagnostic_identity(source_id, options)
        or (diagnostics.continuum is not None) != options.continuum
        or (diagnostics.line_depth is not None) != options.signed_line_depth
    ):
        raise ValueError("optical diagnostics do not match requested components or source identity")
    has_state_ext = (
        result.input.gas_temperature_K is not None
        or result.input.pressure_Pa is not None
        or result.input.pressure_eos is not None
        or result.input.boundary is not None
        or result.input.mode == "specified_state"
        or result.input.species_densities_m3 is not None
    )
    if result.input.temperature_policy in CONTINUOUS_TEMPERATURE_POLICIES or has_state_ext:
        expected_condition = _cr_condition_identity(
            result.input, result.dataset_sha256, legacy_rounded=True,
        )
    else:
        expected_condition = condition_identity(
            model_id=result.model_id,
            dataset_sha256=result.dataset_sha256,
            mode=result.input.mode,
            te_eV=result.input.te_eV,
            ne_m3=result.input.ne_m3,
            total_ar_m3=result.input.total_ar_m3,
        )
    if result.condition_identity != expected_condition:
        raise ValueError("result condition identity does not match its input and model registry")


def _relative_archive_path(runs_root: Path, run_id: str) -> str:
    target = (runs_root / run_id).resolve()
    try:
        return target.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return f"{runs_root.name}/{run_id}"


def _summary_from_manifest(manifest: dict[str, Any], runs_root: Path) -> CRResearchArchiveSummary:
    fields = CRResearchArchiveSummary.model_fields
    payload = {key: value for key, value in manifest.items() if key in fields}
    try:
        payload["run_relative_path"] = _relative_archive_path(runs_root, manifest["run_id"])
        return CRResearchArchiveSummary.model_validate(payload, strict=True)
    except (KeyError, OSError, TypeError, ValueError, OverflowError) as error:
        raise SimulatorUnavailableError("CR research archive summary is invalid") from error


def _identity_snapshot(result: CRResearchResult | dict[str, Any]) -> CRResearchIdentitySnapshot:
    payload = result.model_dump(mode="json") if isinstance(result, CRResearchResult) else result
    return CRResearchIdentitySnapshot(
        model_id=str(payload["model_id"]),
        model_version=str(payload["model_version"]),
        dataset_sha256=str(payload["dataset_sha256"]),
        dataset_schema_version=str(payload["dataset_schema_version"]),
        snapshot_id=str(payload["snapshot_id"]),
        condition_identity=str(payload["condition_identity"]),
        observation_identity=str(payload["observation_identity"]),
        input=CRResearchRequest.model_validate(payload["input"]),
        model_scope=str(payload.get("model_scope", "full_coupled_cr")),
        temperature_evaluation=str(payload.get("temperature_evaluation", "legacy_rate_tables")),
        asset_resolution_mode=str(payload.get("asset_resolution_mode", "unknown")),
    )


def _matches_browser_submission(submitted: Any, authoritative: Any) -> bool:
    """Accept integer JSON spelling of an authoritative float without rounding submitted integers."""
    if type(submitted) is int and type(authoritative) is float:
        # Browser JSON uses fixed-point spelling for integral numbers below 1e21.
        return abs(submitted) < 10**21 and Decimal(str(authoritative)) == submitted
    if type(submitted) is not type(authoritative):
        return False
    if isinstance(submitted, dict):
        return submitted.keys() == authoritative.keys() and all(
            _matches_browser_submission(value, authoritative[key]) for key, value in submitted.items()
        )
    if isinstance(submitted, list):
        return len(submitted) == len(authoritative) and all(
            _matches_browser_submission(a, b) for a, b in zip(submitted, authoritative, strict=True)
        )
    return bool(submitted == authoritative)


def compare_results(
    archived: CRResearchResult, recomputed: CRResearchResult, *,
    replay_archive: bool = False, browser_submission: bool = False,
) -> CRResearchVerifyResponse:
    """Compare archived and recomputed results by identity, numerical output, quality and provenance."""
    left = archived.model_dump(mode="json")
    right = recomputed.model_dump(mode="json")
    keys = sorted((set(left) | set(right)) - _EXCLUDED_FIELDS)
    mismatches: dict[str, list[str]] = {
        "identity": [], "numerical": [], "quality": [], "provenance": [],
    }
    is_pre_r413_result = (
        replay_archive
        and archived.input.mode != "specified_state"
        and _R413_RESULT_FIELDS.isdisjoint(archived.model_fields_set)
    )
    for key in keys:
        if is_pre_r413_result and key in _R413_RESULT_FIELDS:
            continue
        left_value = left.get(key)
        right_value = right.get(key)
        if (
            is_pre_r413_result
            and key == "warnings"
            and isinstance(right_value, list)
        ):
            right_value = [
                item for item in right_value
                if not (isinstance(item, str) and item.startswith(NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX))
            ]
        if (
            replay_archive and key == "forward"
            and archived.forward is not None
            and isinstance(left_value, dict) and isinstance(right_value, dict)
        ):
            drop_forward_fields: set[str] = set()
            if (
                archived.input.forward is not None
                and archived.input.forward.policy == "thin_gaussian_v1"
                and _R42_EMISSIVITY_FIELDS.isdisjoint(archived.forward.model_fields_set)
            ):
                # R4.1 stored neither derivative. An explicit null or a partially
                # written pair in a newer archive must still fail exact replication.
                drop_forward_fields.update(_R42_EMISSIVITY_FIELDS)
            if (
                is_pre_r413_result
                and _R413_FORWARD_FIELDS.isdisjoint(archived.forward.model_fields_set)
            ):
                drop_forward_fields.update(_R413_FORWARD_FIELDS)
            if drop_forward_fields:
                right_value = {name: value for name, value in right_value.items() if name not in drop_forward_fields}
        if _canonical_bytes(left_value) == _canonical_bytes(right_value) or (
            browser_submission and _matches_browser_submission(left_value, right_value)
        ):
            continue
        if key in _IDENTITY_FIELDS:
            mismatches["identity"].append(key)
        elif key in _QUALITY_FIELDS:
            mismatches["quality"].append(key)
        elif key in _PROVENANCE_FIELDS:
            mismatches["provenance"].append(key)
        else:
            mismatches["numerical"].append(key)
    identity_matched = not mismatches["identity"]
    numerical_matched = not mismatches["numerical"]
    quality_matched = not mismatches["quality"]
    provenance_matched = not mismatches["provenance"]
    return CRResearchVerifyResponse(
        run_id=str(left.get("run_id", "")) if "run_id" in left else "",
        verified=identity_matched and numerical_matched and quality_matched,
        identity_matched=identity_matched,
        numerical_matched=numerical_matched,
        quality_matched=quality_matched,
        provenance_matched=provenance_matched,
        identity_mismatches=mismatches["identity"],
        numerical_mismatches=mismatches["numerical"],
        quality_mismatches=mismatches["quality"],
        provenance_mismatches=mismatches["provenance"],
        archived_identity=_identity_snapshot(archived),
        recomputed_identity=_identity_snapshot(recomputed),
        archived_result_content_sha256=_digest(_result_without_timings(left)),
        recomputed_result_content_sha256=_digest(_result_without_timings(right)),
        archived_asset_resolution_mode=str(left.get("asset_resolution_mode", "unknown")),
        recomputed_asset_resolution_mode=str(right.get("asset_resolution_mode", "unknown")),
    )


class CrResearchArchiveService:
    def __init__(self, runs_root: Path | str | None = None) -> None:
        if runs_root is None:
            self._runs_root = RUNS_ROOT / "cr_research"
        else:
            candidate = Path(runs_root)
            self._runs_root = candidate if candidate.is_absolute() else candidate.absolute()
        self._lock = Lock()

    @property
    def runs_root(self) -> Path:
        """Raw (unresolved) root for link-safe validation and unified index listing."""
        return self._runs_root

    def _checked_root(self) -> Path:
        reject_linked_path(self._runs_root)
        resolved = self._runs_root.resolve()
        reject_linked_path(resolved)
        return resolved

    def _manifest_for(
        self,
        run_id: str,
        archived_at: str,
        result: CRResearchResult,
        result_payload: dict[str, Any],
        raw_data: dict[str, bytes],
    ) -> dict[str, Any]:
        input_payload = result.input.model_dump(mode="json")
        manifest = {
            "schema_version": ARCHIVE_SCHEMA_VERSION,
            "run_id": run_id,
            "archived_at": archived_at,
            **_MANIFEST_METADATA,
            "identities": {
                "observation_sha256": result.observation_identity,
                "condition_sha256": result.condition_identity,
            },
            "model_id": result.model_id,
            "model_version": result.model_version,
            "dataset_sha256": result.dataset_sha256,
            "dataset_schema_version": result.dataset_schema_version,
            "snapshot_id": result.snapshot_id,
            "source_versions": result.source_versions,
            "asset_resolution_mode": result.asset_resolution_mode,
            "condition_identity": result.condition_identity,
            "observation_identity": result.observation_identity,
            "input": input_payload,
            "applicability_status": result.applicability_status,
            "applicability_basis": result.applicability_basis,
            "temperature_evaluation": result.temperature_evaluation,
            "truncation_passed": result.truncation_passed,
            "adjacent_update_passed": result.adjacent_update_passed,
            "failed_criteria": result.failed_criteria,
            "warnings": result.warnings,
            "ne_m3": result.ne_m3,
            "solver_acceptance": result.solver_acceptance,
            "fractions": result.fractions,
            "line_count": result.line_count,
            "key_lines": [item.model_dump(mode="json") for item in result.key_lines],
            "request_sha256": _digest(input_payload),
            "result_content_sha256": _digest(_result_without_timings(result_payload)),
            "result_stored_sha256": _digest(result_payload),
            "file_sha256": {name: sha256(data).hexdigest() for name, data in raw_data.items()},
        }
        manifest["manifest_sha256"] = _digest(manifest)
        return manifest

    def _checked_files(self, run_id: str) -> tuple[Path, dict[str, Path]]:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError("CR research run ID must be 12 lowercase hex")
        try:
            root = self._checked_root()
            directory = _safe_run_dir(root, run_id)
            if not directory.exists():
                raise SimulatorNotFoundError(f"CR research archive not found: {run_id}")
            if not directory.is_dir() or set(child.name for child in directory.iterdir()) - set(ARCHIVE_FILES):
                raise SimulatorUnavailableError("CR research archive directory structure is invalid")
            return root, {name: _archive_file(directory, root, name) for name in ARCHIVE_FILES}
        except (OSError, ValueError) as error:
            raise SimulatorUnavailableError("CR research archive path could not be validated") from error

    @staticmethod
    def _decode_manifest(raw_manifest: bytes, run_id: str) -> dict[str, Any]:
        manifest = _strict_json_loads(raw_manifest.decode("utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest must be an object")
        version = manifest.get("schema_version")
        fields = _MANIFEST_BASE_FIELDS
        if version == ARCHIVE_SCHEMA_VERSION:
            fields = fields | {"manifest_sha256", "file_sha256"}
        elif version == _LEGACY_SCHEMA_VERSION:
            # Pre-self-hash development archives share the legacy version.
            fields = fields | ({"manifest_sha256"} if "manifest_sha256" in manifest else set())
        else:
            raise ValueError("unsupported archive schema")
        if manifest.keys() != fields:
            raise ValueError("manifest has unknown or missing fields")
        if "manifest_sha256" in manifest:
            unsigned = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
            if manifest["manifest_sha256"] != _digest(unsigned):
                raise ValueError("manifest self hash mismatch")
        if datetime.fromisoformat(manifest["archived_at"]).utcoffset() is None:
            raise ValueError("manifest timestamp must have a UTC offset")
        if manifest["run_id"] != run_id or any(
            _canonical_bytes(manifest[key]) != _canonical_bytes(value)
            for key, value in _MANIFEST_METADATA.items()
        ):
            raise ValueError("manifest tags do not match")
        return cast(dict[str, Any], manifest)

    def manifest_summary(self, run_id: str) -> tuple[dict[str, Any], CRResearchArchiveSummary]:
        """Read the self-checked listing metadata without loading scientific arrays."""
        root, files = self._checked_files(run_id)
        try:
            manifest = self._decode_manifest(files["manifest.json"].read_bytes(), run_id)
            if "manifest_sha256" not in manifest:
                # Old manifests need a full read before their summaries can be trusted.
                stored = self._read_run(run_id)
                return stored.manifest, stored.summary
            return manifest, _summary_from_manifest(manifest, root)
        except (KeyError, OSError, RecursionError, TypeError, ValueError) as error:
            raise SimulatorUnavailableError("CR research archive manifest is invalid") from error

    def _read_run(self, run_id: str) -> _StoredArchive:
        root, files = self._checked_files(run_id)
        try:
            raw_files = {name: path.read_bytes() for name, path in files.items()}
            manifest = self._decode_manifest(raw_files["manifest.json"], run_id)
            members = {name: raw_files[name] for name in ("request.json", "result.json")}
            request_payload = _strict_json_loads(members["request.json"].decode("utf-8"))
            result_payload = _strict_json_loads(members["result.json"].decode("utf-8"))
            if not isinstance(request_payload, dict) or not isinstance(result_payload, dict):
                raise ValueError("archive member must be an object")
            if manifest["schema_version"] == ARCHIVE_SCHEMA_VERSION and manifest["file_sha256"] != {
                name: sha256(data).hexdigest() for name, data in members.items()
            }:
                raise ValueError("archive file byte hash mismatch")
            if manifest.get("request_sha256") != _digest(request_payload):
                raise ValueError("request hash mismatch")
            if _canonical_bytes(manifest["input"]) != _canonical_bytes(request_payload):
                raise ValueError("manifest input does not match request.json")
            if manifest.get("result_stored_sha256") != _digest(result_payload):
                raise ValueError("stored result hash mismatch")
            if manifest.get("result_content_sha256") != _digest(_result_without_timings(result_payload)):
                raise ValueError("result content hash mismatch")
            request = CRResearchRequest.model_validate(request_payload)
            result = CRResearchResult.model_validate(result_payload)
            _validate_bound_identity(result, allow_legacy_read=True)
            if _canonical_bytes(result.input.model_dump(mode="json")) != _canonical_bytes(request_payload):
                raise ValueError("request/result mismatch")
            expected = self._manifest_for(run_id, manifest["archived_at"], result, result_payload, members)
            for field in (*_MANIFEST_RESULT_FIELDS, "identities"):
                if _canonical_bytes(manifest[field]) != _canonical_bytes(expected[field]):
                    raise ValueError(f"manifest field does not match result: {field}")
        except OSError as error:
            raise SimulatorUnavailableError("CR research archive files could not be read") from error
        except (KeyError, OverflowError, RecursionError, ValueError, TypeError) as error:
            raise SimulatorUnavailableError(f"CR research archive integrity failure: {error}") from error
        return _StoredArchive(root, run_id, manifest, request, result, raw_files)

    def save(self, result: CRResearchResult) -> CRResearchArchiveSummary:
        _validate_result_identity(result)
        result_payload = result.model_dump(mode="json")
        request_sha = _digest(result.input.model_dump(mode="json"))
        content_sha = _digest(_result_without_timings(result_payload))
        with self._lock:
            try:
                root = self._checked_root()
                root.mkdir(parents=True, exist_ok=True)
                directories = sorted(root.iterdir())
            except ValueError as error:
                raise SimulatorUnavailableError("CR research archive root is a linked path") from error
            except OSError as error:
                raise SimulatorUnavailableError("CR research archive root is unavailable") from error
            # Idempotent save: identical request content and numerical content returns the existing run.
            for directory in directories:
                if not RUN_ID_PATTERN.fullmatch(directory.name):
                    continue
                try:
                    _, paths = self._checked_files(directory.name)
                    manifest = self._decode_manifest(paths["manifest.json"].read_bytes(), directory.name)
                    if (
                        manifest["request_sha256"] != request_sha
                        or manifest["result_content_sha256"] != content_sha
                        or manifest["dataset_sha256"] != result.dataset_sha256
                    ):
                        continue
                    return self._read_run(directory.name).summary
                except (KeyError, RecursionError, TypeError, SimulatorNotFoundError,
                        SimulatorUnavailableError, OSError, ValueError):
                    continue
            run_id = uuid.uuid4().hex[:12]
            directory = _safe_run_dir(root, run_id)
            staging = root / f".staging-{uuid.uuid4().hex}"
            archived_at = _now_iso()
            members = {
                "request.json": _canonical_bytes(result.input.model_dump(mode="json")),
                "result.json": _canonical_bytes(result_payload),
            }
            manifest = self._manifest_for(run_id, archived_at, result, result_payload, members)
            try:
                staging.mkdir()
                for name, data in members.items():
                    (staging / name).write_bytes(data)
                (staging / "manifest.json").write_bytes(_canonical_bytes(manifest))
                replace_with_retry(staging, directory)
            except (OSError, ValueError) as error:
                rmtree(staging, ignore_errors=True)
                raise SimulatorUnavailableError("CR research result could not be archived") from error
            return _summary_from_manifest(manifest, root)

    def list_runs(self, *, offset: int = 0, limit: int | None = None) -> CRResearchArchiveList:
        runs: list[CRResearchArchiveSummary] = []
        try:
            root = self._checked_root()
            available = root.is_dir()
            directories = list(root.iterdir()) if available else []
        except (OSError, ValueError):
            root = self.runs_root
            available = False
            directories = []
        for directory in directories:
            if not RUN_ID_PATTERN.fullmatch(directory.name):
                continue
            try:
                _, summary = self.manifest_summary(directory.name)
                runs.append(summary)
            except (KeyError, TypeError, ValueError, SimulatorNotFoundError, SimulatorUnavailableError):
                continue
        runs.sort(key=lambda item: (item.archived_at, item.run_id), reverse=True)
        return CRResearchArchiveList(
            runs=runs[offset:] if limit is None else runs[offset : offset + limit],
            total_runs=len(runs),
            root_relative_path=display_path(root),
            archive_available=bool(available or not root.exists()),
        )

    def detail(self, run_id: str) -> CRResearchArchiveDetail:
        stored = self._read_run(run_id)
        return CRResearchArchiveDetail(summary=stored.summary, manifest=stored.manifest, result=stored.result)

    def read_for_verify(self, run_id: str) -> _StoredArchive:
        return self._read_run(run_id)

    def compare(self, run_id: str, archived: CRResearchResult, recomputed: CRResearchResult) -> CRResearchVerifyResponse:
        response = compare_results(archived, recomputed, replay_archive=True)
        return response.model_copy(update={"run_id": run_id})

    def delete(self, run_id: str) -> CRResearchArchiveDeleteResponse:
        with self._lock:
            root, _ = self._checked_files(run_id)
            directory = root / run_id
            removed = root / f".deleted-{run_id}-{uuid.uuid4().hex}"
            try:
                replace_with_retry(directory, removed)
            except OSError as error:
                raise SimulatorUnavailableError("CR research archive could not be moved for deletion") from error
            message = "CR research archive deleted from local runs directory"
            try:
                rmtree(removed)
            except OSError:
                message = f"CR research archive removed from the index; local cleanup pending for {removed.name}"
            return CRResearchArchiveDeleteResponse(run_id=run_id, deleted=True, message=message)

    def artifact(self, run_id: str, name: str) -> Path:
        if name not in ARCHIVE_FILES:
            raise SimulatorInvalidRequestError("unsupported CR research archive file")
        _, files = self._checked_files(run_id)
        return files[name]

    def download(self, run_id: str, name: str) -> bytes:
        if name not in ARCHIVE_FILES:
            raise SimulatorInvalidRequestError("unsupported CR research archive file")
        return self._read_run(run_id).raw_files[name]


cr_research_archive_service = CrResearchArchiveService()
