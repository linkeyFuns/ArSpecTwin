"""Archive recovery, deterministic cold replay, and instrument config persistence."""

from __future__ import annotations

import contextlib
import json
import uuid
from typing import Any, Literal

from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.instrument.virtual_twin import (
    VirtualInstrumentConfig,
)
from arspectwin.simulate.scientific_spec import (
    ScientificSynthesisRequest,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import display_path, sanitize_paths
from backend.virtual_lab_cache import _recover_archived_doppler_temperature
from backend.virtual_lab_schemas import (
    ArchivedWorkbenchConfiguration,
    SaveInstrumentConfigRequest,
    SaveInstrumentConfigResponse,
    ScientificObservationRequest,
    VirtualObserveRequest,
    VirtualPhysicsRequest,
    VirtualReplayVerificationResponse,
)


def archived_configuration(service: Any, run_id: str) -> ArchivedWorkbenchConfiguration:
    """Load the recorded configuration after verifying its run identity and digest."""
    request_path = service._artifacts.artifact(run_id, "request.json")
    try:
        submitted = json.loads(request_path.read_bytes())
        if not isinstance(submitted, dict):
            raise ValueError("archived request must be an object")
        schema = submitted.get("schema_version")
        if schema == "v091_scientific_synthesis_request":
            run_mode: Literal["pure_physical_source", "virtual_observation"] = (
                "pure_physical_source"
            )
        elif schema == "v091_scientific_observation_request":
            run_mode = "virtual_observation"
        else:
            raise ValueError("unsupported archived workbench run mode")
        synthesis = ScientificSynthesisRequest.model_validate(
            submitted["scientific_synthesis_request"]
        )
        if run_mode == "pure_physical_source":
            return ArchivedWorkbenchConfiguration(
                run_id=run_id,
                run_mode=run_mode,
                scientific_spec=synthesis.effective_spec(),
                numerical_options=synthesis.numerical_options,
            )
        observation = ScientificObservationRequest.model_validate({
            "scientific_spec": synthesis.effective_spec(),
            "numerical_options": synthesis.numerical_options,
            "instrument_enabled": submitted["instrument_enabled"],
            "instrument": submitted.get("instrument"),
            "random_seed": submitted.get("random_seed"),
        })
        return ArchivedWorkbenchConfiguration(
            run_id=run_id,
            run_mode=run_mode,
            scientific_spec=synthesis.effective_spec(),
            numerical_options=synthesis.numerical_options,
            instrument_enabled=observation.instrument_enabled,
            instrument=observation.instrument,
            random_seed=observation.random_seed,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SimulatorUnavailableError("归档缺少可恢复的完整科学配置") from error


def replay_run(service: Any, run_id: str) -> VirtualReplayVerificationResponse:
    """Cold-cache deterministic replay and integrity check for saved runs."""
    request_path = service._artifacts.artifact(run_id, "request.json")
    manifest_path = service._artifacts.artifact(run_id, "manifest.json")
    submitted = json.loads(request_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Verify every archived artifact registered in manifest (including result.json
    # and transient-spectra.npz when present) so any tampering fails closed with 409.
    verified_names = {"result.json"}
    for item in manifest.get("artifacts", []):
        if isinstance(item, dict) and isinstance(item.get("path"), str):
            verified_names.add(item["path"])
    for artifact_name in sorted(verified_names):
        if artifact_name in ("manifest.json", "receipt.json"):
            continue
        service._artifacts.artifact(run_id, artifact_name)
    recovered_temperature = _recover_archived_doppler_temperature(submitted)
    identities = manifest.get("identities", {})
    archived_spec_sha = str(identities.get("spectrum_sha256", ""))
    archived_five_part = identities.get("five_part_identity")
    if submitted.get("run_mode") == "pure_physical_source":
        if "scientific_synthesis_request" in submitted:
            try:
                raw_spec_req = submitted["scientific_synthesis_request"]
                if not isinstance(raw_spec_req, dict):
                    raise ValueError("archived scientific_synthesis_request must be an object")
                spec_req = ScientificSynthesisRequest.model_validate({
                    **raw_spec_req,
                    "persistence_options": {"save_artifacts": False},
                })
            except (ValueError, KeyError, TypeError) as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            replayed = service.synthesize_spec(spec_req)
        else:
            try:
                physics_obj = submitted["physics"]
                if not isinstance(physics_obj, dict):
                    raise ValueError("archived physics request must be a JSON object")
                req = VirtualPhysicsRequest.model_validate(
                    {**physics_obj, "save_artifacts": False}
                )
            except (ValueError, KeyError, TypeError) as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            replayed = service.synthesize(req)
        five_ok = not recovered_temperature and (
            archived_five_part is None
            or (
                replayed.five_part_identity is not None
                and replayed.five_part_identity.model_dump(mode="json") == archived_five_part
            )
        )
        matched = replayed.spectrum_sha256 == archived_spec_sha and five_ok
        return VirtualReplayVerificationResponse(
            run_id=run_id,
            run_mode="pure_physical_source",
            replay_matched=matched,
            archived_spectrum_sha256=archived_spec_sha,
            replayed_spectrum_sha256=replayed.spectrum_sha256,
            five_part_identity_matched=five_ok,
            legacy_doppler_temperature_recovered=recovered_temperature,
            replayed_physics_cache_id=replayed.physics_cache_id,
        )

    if "scientific_synthesis_request" in submitted:
        try:
            raw_synth = submitted["scientific_synthesis_request"]
            if not isinstance(raw_synth, dict):
                raise ValueError("archived scientific_synthesis_request must be an object")
            obs_spec_req = ScientificObservationRequest.model_validate({
                "scientific_spec": raw_synth.get("scientific_spec"),
                "numerical_options": raw_synth.get("numerical_options") or {},
                "instrument_enabled": submitted.get("instrument_enabled", True),
                "instrument": submitted.get("instrument"),
                "random_seed": submitted.get("random_seed"),
                "persistence_options": {"save_artifacts": False},
            })
        except (ValueError, KeyError, TypeError) as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        replayed_obs = service.observe_spec(obs_spec_req, replaying_archive=True)
    else:
        try:
            obs_req = VirtualObserveRequest.model_validate(
                {**submitted, "save_artifacts": False}
            )
        except (ValueError, TypeError) as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        replayed_obs = service.observe(obs_req, replaying_archive=True)
    archived_obs_sha = str(identities.get("observation_sha256", ""))
    five_ok = not recovered_temperature and (
        archived_five_part is None
        or (
            replayed_obs.five_part_identity is not None
            and replayed_obs.five_part_identity.model_dump(mode="json") == archived_five_part
        )
    )
    matched = (
        replayed_obs.spectrum_sha256 == archived_spec_sha
        and replayed_obs.observation_sha256 == archived_obs_sha
        and five_ok
    )
    return VirtualReplayVerificationResponse(
        run_id=run_id,
        run_mode="virtual_observation",
        replay_matched=matched,
        archived_spectrum_sha256=archived_spec_sha,
        replayed_spectrum_sha256=replayed_obs.spectrum_sha256,
        archived_observation_sha256=archived_obs_sha,
        replayed_observation_sha256=replayed_obs.observation_sha256,
        five_part_identity_matched=five_ok,
        legacy_doppler_temperature_recovered=recovered_temperature,
        replayed_physics_cache_id=replayed_obs.physics_cache_id,
    )


def save_config(service: Any, req: SaveInstrumentConfigRequest) -> SaveInstrumentConfigResponse:
    config = req.config.model_copy(update={"config_id": req.config_id})
    with service._lock:
        target = service._config_file(req.config_id, create_dir=True)
        tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            reject_linked_path(tmp)
            tmp.write_text(config.model_dump_json(indent=2), encoding="utf-8")
            replace_with_retry(tmp, target)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
        except OSError as err:
            raise SimulatorUnavailableError(
                f"保存仪器配置失败：{sanitize_paths(str(err))}"
            ) from err
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()
    return SaveInstrumentConfigResponse(
        config_id=req.config_id,
        config_sha256=config.config_sha256,
        relative_path=display_path(target),
        config=config,
    )


def load_config(service: Any, config_id: str) -> SaveInstrumentConfigResponse:
    target = service._config_file(config_id, create_dir=False)
    if not target.is_file():
        raise SimulatorNotFoundError(f"未找到仪器配置 {config_id}")
    try:
        cfg = VirtualInstrumentConfig.model_validate_json(target.read_text(encoding="utf-8"))
    except (ValueError, OSError) as err:
        raise SimulatorInvalidRequestError(
            f"仪器配置文件无效：{sanitize_paths(str(err))}"
        ) from err
    return SaveInstrumentConfigResponse(
        config_id=config_id,
        config_sha256=cfg.config_sha256,
        relative_path=display_path(target),
        config=cfg,
    )

