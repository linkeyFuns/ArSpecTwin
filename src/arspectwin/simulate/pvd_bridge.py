"""Pure file-contract bidirectional bridge between PVDPlasmaTwin 0.1.0 and ArSpecTwin.

Never imports ``pvdplasmatwin``. Preserves per-(time_s, zone_id) records without
silent averaging, refuses to map lumped ``Ar*`` pools to spectroscopic levels,
and carries ``Ar+++``/``Ar++`` (``ArIII``) losslessly alongside the v0.1.0
``PlasmaState`` species projection.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
from pydantic import Field, FiniteFloat

from arspectwin.kinetics.continuous_temperature import TemperatureEvaluationPolicy
from arspectwin.kinetics.dcms_boundary import DCMSBoundarySpec
from arspectwin.schemas import StrictModel
from arspectwin.simulate.cr_research import LoadedCRResearchModel, load_cr_research_model
from arspectwin.simulate.dcms_global import (
    MODEL_ID,
    SCHEMA_VERSION_V2,
    TEMPERATURE_DOMAIN_MAX_EV,
    TEMPERATURE_DOMAIN_MIN_EV,
    DCMSGlobalNode,
    DCMSGlobalRequest,
    DCMSJointSolveSpec,
    DCMSPhysicsPowerSpec,
    run_dcms_global,
)

BRIDGE_SCHEMA_VERSION: Final = "pvd-arspec-bridge/1"
GROUND_STATE_ID: Final = "ArI:T01"


class PVDBridgeRecordInput(StrictModel):
    time_s: FiniteFloat
    zone_id: str
    zone_volume_m3: FiniteFloat
    electron_temperature_eV: FiniteFloat
    electron_density_m3: FiniteFloat
    gas_pressure_Pa: FiniteFloat
    gas_temperature_K: FiniteFloat
    absorbed_power_W: FiniteFloat | None = None
    ar_ground_m3: FiniteFloat | None = None
    ar_ion_m3: FiniteFloat | None = None
    ar_star_effective_lumped_m3: FiniteFloat | None = None
    uncertainty_1sigma: dict[str, FiniteFloat | None] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class PVDBridgeSourcePayload(StrictModel):
    source_format: Literal["arspec_cr_request_0.1.0", "plasma_state_0.1.0"]
    source_state_id: str
    source_mode: str
    records: list[PVDBridgeRecordInput]
    warnings: list[str] = Field(default_factory=list)
    discharge_credibility: dict[str, Any] | None = None


class PVDBridgeConfig(StrictModel):
    schema_version: Literal["pvd-arspec-bridge/1"] = BRIDGE_SCHEMA_VERSION
    mode: Literal["diagnostic_forward", "discharge_self_consistent"] = "diagnostic_forward"
    model_id: str = MODEL_ID
    pressure_eos: Literal["heavy_ideal_gas", "two_temperature_ideal_gas"] = "heavy_ideal_gas"
    temperature_policy: TemperatureEvaluationPolicy = "continuous_upsilon_logte_v1"
    los_m: FiniteFloat = Field(default=0.05, gt=0)
    min_nm: FiniteFloat = Field(default=200.0, ge=200, le=1100)
    max_nm: FiniteFloat = Field(default=1100.0, ge=200, le=1100)
    spectrum: Literal["none", "optically_thin", "uniform_slab_isolated_v1"] = (
        "uniform_slab_isolated_v1"
    )
    boundary: DCMSBoundarySpec
    transport_reference: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    physics_power_template: DCMSPhysicsPowerSpec | None = None
    joint_solve: DCMSJointSolveSpec | None = None
    absorbed_power_override_W: FiniteFloat | None = Field(default=None, ge=0)
    propagate_uncertainty: bool = True
    record_indices: list[int] | None = None


class PVDV01Projection(StrictModel):
    species_densities_m3: dict[str, FiniteFloat]
    extra_charge_states_m3: dict[str, FiniteFloat]
    ar_iii_present: bool
    ar_iii_charge_fraction: FiniteFloat
    v01_species_registry_lossless: bool
    registry_note: str


class PVDBridgeRecordResult(StrictModel):
    record_index: int
    time_s: FiniteFloat
    zone_id: str
    status: Literal["ok", "multiple_solutions", "no_solution", "failed"]
    reason: str | None = None
    condition_identity: str | None = None
    dataset_sha256: str | None = None
    source_te_eV: FiniteFloat
    source_ne_m3: FiniteFloat
    solved_te_eV: FiniteFloat | None = None
    solved_ne_m3: FiniteFloat | None = None
    delta_te_eV: FiniteFloat | None = None
    delta_ne_rel: FiniteFloat | None = None
    charge_state_densities_m3: dict[str, FiniteFloat] | None = None
    nucleus_conservation_rel_err: FiniteFloat | None = None
    charge_conservation_rel_err: FiniteFloat | None = None
    power_residual_W: FiniteFloat | None = None
    key_line_radiances_W_m2_sr: dict[str, FiniteFloat] | None = None
    pvd_v01_projection: PVDV01Projection | None = None
    uncertainty_propagation: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)


class PVDBridgeResult(StrictModel):
    schema_version: Literal["pvd-arspec-bridge/1"] = BRIDGE_SCHEMA_VERSION
    mode: Literal["diagnostic_forward", "discharge_self_consistent"]
    source_format: str
    source_state_id: str
    model_id: str
    dataset_sha256: str
    simulation_assumption_only: Literal[True] = True
    discharge_credibility: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    records: list[PVDBridgeRecordResult]


def parse_pvd_source_file(path: Path) -> PVDBridgeSourcePayload:
    """Parse an arspec_cr_request v0.1.0 JSON or PlasmaState v0.1.0 manifest+NPZ."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("PVD source JSON root must be an object")
    if raw.get("schema") == "arspec_cr_request":
        if str(raw.get("schema_version")) != "0.1.0":
            raise ValueError(f"unsupported arspec_cr_request version: {raw.get('schema_version')}")
        if raw.get("mapping", {}).get("ar_star_is_spectroscopic_level") is not False:
            raise ValueError("Ar* must never be declared as a spectroscopic level")
        src_state = raw.get("source_state") or {}
        prov = raw.get("source_provenance") or {}
        records: list[PVDBridgeRecordInput] = []
        for rec in raw.get("records") or []:
            unc_raw = rec.get("uncertainty_1sigma") or {}
            unc: dict[str, float | None] = {
                str(k): float(v)
                for k, v in unc_raw.items()
                if k != "semantics" and v is not None
            }
            records.append(
                PVDBridgeRecordInput(
                    time_s=float(rec["time_s"]),
                    zone_id=str(rec["zone_id"]),
                    zone_volume_m3=float(rec["zone_volume_m3"]),
                    electron_temperature_eV=float(rec["electron_temperature_eV"]),
                    electron_density_m3=float(rec["electron_density_m3"]),
                    gas_pressure_Pa=float(rec["gas_pressure_Pa"]),
                    gas_temperature_K=float(rec["gas_temperature_K"]),
                    absorbed_power_W=(
                        None
                        if rec.get("absorbed_power_W") is None
                        else float(rec["absorbed_power_W"])
                    ),
                    ar_ground_m3=float(rec["ar_ground_m3"]),
                    ar_ion_m3=float(rec["ar_ion_m3"]),
                    ar_star_effective_lumped_m3=(
                        None
                        if rec.get("ar_star_effective_lumped_m3") is None
                        else float(rec["ar_star_effective_lumped_m3"])
                    ),
                    uncertainty_1sigma=unc,
                    warnings=[str(w) for w in rec.get("warnings") or []],
                )
            )
        if not records:
            raise ValueError("arspec_cr_request contains no records")
        return PVDBridgeSourcePayload(
            source_format="arspec_cr_request_0.1.0",
            source_state_id=str(src_state.get("state_id", "unknown")),
            source_mode=str(src_state.get("mode", "unspecified")),
            records=records,
            warnings=[str(w) for w in raw.get("warnings") or []],
            discharge_credibility=prov.get("discharge_credibility"),
        )
    if raw.get("kind") == "PlasmaState":
        if str(raw.get("schema_version")) != "0.1.0":
            raise ValueError(f"unsupported PlasmaState version: {raw.get('schema_version')}")
        parent_resolved = path.parent.resolve()
        arrays_file = (path.parent / str(raw["arrays_file"])).resolve()
        if not arrays_file.is_relative_to(parent_resolved):
            raise ValueError(
                f"PlasmaState arrays_file escapes manifest directory: {raw['arrays_file']}"
            )
        if not arrays_file.is_file():
            raise FileNotFoundError(f"PlasmaState arrays file missing: {arrays_file}")
        with np.load(arrays_file) as npz:
            time_arr = np.asarray(npz["time_s"], dtype=np.float64)
            te_arr = np.asarray(npz["electron_temperature_eV"], dtype=np.float64)
            ne_arr = np.asarray(npz["electron_density_m3"], dtype=np.float64)
            p_arr = np.asarray(npz["gas_pressure_Pa"], dtype=np.float64)
            tg_arr = np.asarray(npz["gas_temperature_K"], dtype=np.float64)
            pabs_arr = (
                np.asarray(npz["absorbed_power_W"], dtype=np.float64)
                if "absorbed_power_W" in npz
                else None
            )
            ar_g = (
                np.asarray(npz["species/Ar"], dtype=np.float64) if "species/Ar" in npz else None
            )
            ar_i = (
                np.asarray(npz["species/Ar+"], dtype=np.float64) if "species/Ar+" in npz else None
            )
            ar_s = (
                np.asarray(npz["species/Ar*"], dtype=np.float64) if "species/Ar*" in npz else None
            )
            unc_te = (
                np.asarray(npz["uncertainty/electron_temperature_eV"], dtype=np.float64)
                if "uncertainty/electron_temperature_eV" in npz
                else None
            )
            unc_ne = (
                np.asarray(npz["uncertainty/electron_density_m3"], dtype=np.float64)
                if "uncertainty/electron_density_m3" in npz
                else None
            )
        zones = raw.get("zones") or []
        records = []
        for t_idx in range(time_arr.size):
            for z_idx, zone in enumerate(zones):
                unc_map: dict[str, float | None] = {}
                if unc_te is not None and math.isfinite(float(unc_te[t_idx, z_idx])):
                    unc_map["electron_temperature_eV"] = float(unc_te[t_idx, z_idx])
                if unc_ne is not None and math.isfinite(float(unc_ne[t_idx, z_idx])):
                    unc_map["electron_density_m3"] = float(unc_ne[t_idx, z_idx])
                records.append(
                    PVDBridgeRecordInput(
                        time_s=float(time_arr[t_idx]),
                        zone_id=str(zone["id"]),
                        zone_volume_m3=float(zone["volume_m3"]),
                        electron_temperature_eV=float(te_arr[t_idx, z_idx]),
                        electron_density_m3=float(ne_arr[t_idx, z_idx]),
                        gas_pressure_Pa=float(p_arr[t_idx, z_idx]),
                        gas_temperature_K=float(tg_arr[t_idx, z_idx]),
                        absorbed_power_W=(
                            None if pabs_arr is None else float(pabs_arr[t_idx, z_idx])
                        ),
                        ar_ground_m3=None if ar_g is None else float(ar_g[t_idx, z_idx]),
                        ar_ion_m3=None if ar_i is None else float(ar_i[t_idx, z_idx]),
                        ar_star_effective_lumped_m3=(
                            None if ar_s is None else float(ar_s[t_idx, z_idx])
                        ),
                        uncertainty_1sigma=unc_map,
                    )
                )
        if not records:
            raise ValueError("PlasmaState manifest contains no (time, zone) records")
        warnings = []
        if ar_s is not None:
            warnings.append(
                "Ar* effective lumped pool preserved separately and never mapped "
                "to CR excited levels."
            )
        return PVDBridgeSourcePayload(
            source_format="plasma_state_0.1.0",
            source_state_id=str(raw.get("state_id", "unknown")),
            source_mode=str(raw.get("mode", "unspecified")),
            records=records,
            warnings=warnings,
            discharge_credibility=(raw.get("applicability") or {}).get("discharge_credibility"),
        )
    raise ValueError(
        "unsupported PVD source format; expected arspec_cr_request 0.1.0 or PlasmaState 0.1.0"
    )


def _extract_projection(
    pops: dict[str, float],
    species_density: dict[str, float],
    total_ar_m3: float,
    ne_m3: float,
) -> tuple[dict[str, float], float, float, PVDV01Projection]:
    ar1_total = float(species_density.get("ArI", 0.0))
    ar1_ground = float(pops.get(GROUND_STATE_ID, 0.0))
    ar1_excited_pool = max(0.0, ar1_total - ar1_ground)
    ar2 = float(species_density.get("ArII", 0.0))
    ar3 = float(species_density.get("ArIII", 0.0))
    charge_densities = {
        "ArI_ground_m3": ar1_ground,
        "ArI_excited_pool_m3": ar1_excited_pool,
        "ArI_total_m3": ar1_total,
        "ArII_m3": ar2,
        "ArIII_m3": ar3,
    }
    nuc_err = abs((ar1_total + ar2 + ar3) - total_ar_m3) / max(total_ar_m3, 1e-300)
    ion_charge = ar2 + 2.0 * ar3
    q_err = abs(ion_charge - ne_m3) / max(ne_m3, 1e-300)
    ar3_present = ar3 > 0.0
    ar3_q_frac = (2.0 * ar3) / max(ion_charge, 1e-300)
    note = (
        "Lossless within PlasmaState 0.1.0 canonical species registry (ArIII = 0)."
        if not ar3_present
        else (
            "PlasmaState 0.1.0 lacks canonical Ar++ species; ArIII density is preserved "
            "losslessly in extra_charge_states_m3['Ar++'] and "
            "charge_state_densities_m3['ArIII_m3']."
        )
    )
    proj = PVDV01Projection(
        species_densities_m3={
            "Ar": ar1_ground,
            "Ar*": ar1_excited_pool,
            "Ar+": ar2,
        },
        extra_charge_states_m3={"Ar++": ar3},
        ar_iii_present=ar3_present,
        ar_iii_charge_fraction=ar3_q_frac,
        v01_species_registry_lossless=not ar3_present,
        registry_note=note,
    )
    return charge_densities, nuc_err, q_err, proj


def _extract_key_lines(spec: Any) -> dict[str, float] | None:
    if spec is None:
        return None
    return {str(line.name): float(line.radiance_W_m2_sr) for line in spec.key_lines}


def run_pvd_bridge(
    source: PVDBridgeSourcePayload,
    config: PVDBridgeConfig,
    *,
    asset_root: Path | None = None,
    loaded: LoadedCRResearchModel | None = None,
) -> PVDBridgeResult:
    """Execute real ArSpecTwin forward or self-consistent solves for PVDPlasmaTwin records."""
    model = loaded or load_cr_research_model(config.model_id, asset_root=asset_root)
    dataset_sha = str(model.entry["dataset_sha256"])
    indices = (
        config.record_indices
        if config.record_indices is not None
        else list(range(len(source.records)))
    )
    outputs: list[PVDBridgeRecordResult] = []
    for idx in indices:
        rec = source.records[idx]
        rec_warnings = list(rec.warnings)
        try:
            if config.mode == "diagnostic_forward":
                power_spec = None
                if config.physics_power_template is not None:
                    p_abs = (
                        config.absorbed_power_override_W
                        if config.absorbed_power_override_W is not None
                        else (
                            rec.absorbed_power_W
                            if rec.absorbed_power_W is not None
                            else config.physics_power_template.absorbed_power_W
                        )
                    )
                    power_spec = config.physics_power_template.model_copy(
                        update={"volume_m3": rec.zone_volume_m3, "absorbed_power_W": p_abs}
                    )
                req = DCMSGlobalRequest(
                    schema_version=SCHEMA_VERSION_V2,
                    model_id=config.model_id,
                    pressure_Pa=rec.gas_pressure_Pa,
                    gas_temperature_K=rec.gas_temperature_K,
                    pressure_eos=config.pressure_eos,
                    boundary=config.boundary,
                    transport_reference=config.transport_reference,
                    physics_power=power_spec,
                    temperature_policy=config.temperature_policy,
                    nodes=(
                        DCMSGlobalNode(
                            te_eV=rec.electron_temperature_eV, ne_m3=rec.electron_density_m3
                        ),
                    ),
                    min_nm=config.min_nm,
                    max_nm=config.max_nm,
                    los_m=config.los_m,
                    spectrum=config.spectrum,
                )
                res = run_dcms_global(req, loaded=model)
                pt = res.points[0]
                if (
                    pt.status == "failed"
                    or pt.species_density_m3 is None
                    or pt.total_argon_m3 is None
                ):
                    raise ValueError(pt.reason or "diagnostic forward failed")
                pops = pt.spectrum.populations_m3 if pt.spectrum is not None else {}
                charge_d, nuc_err, q_err, proj = _extract_projection(
                    pops, pt.species_density_m3, pt.total_argon_m3, rec.electron_density_m3
                )
                if not pops:
                    rec_warnings.append(
                        "spectrum='none': ArI_ground_m3 is unavailable; "
                        "ArI_excited_pool_m3 set to ArI_total_m3."
                    )
                unc_out: dict[str, Any] | None = None
                if config.propagate_uncertainty:
                    unc_out = {}
                    base_lines = _extract_key_lines(pt.spectrum) or {}
                    for var, delta_raw in (
                        (
                            "electron_temperature_eV",
                            rec.uncertainty_1sigma.get("electron_temperature_eV"),
                        ),
                        ("electron_density_m3", rec.uncertainty_1sigma.get("electron_density_m3")),
                    ):
                        if delta_raw is None or delta_raw <= 0.0:
                            continue
                        te_p, te_m = rec.electron_temperature_eV, rec.electron_temperature_eV
                        ne_p, ne_m = rec.electron_density_m3, rec.electron_density_m3
                        if var == "electron_temperature_eV":
                            te_p = min(TEMPERATURE_DOMAIN_MAX_EV, te_p + delta_raw)
                            te_m = max(TEMPERATURE_DOMAIN_MIN_EV, te_m - delta_raw)
                        else:
                            ne_p = ne_p + delta_raw
                            ne_m = max(1e-6 * ne_m, ne_m - delta_raw)
                        pair_req = req.model_copy(
                            update={
                                "physics_power": None,
                                "nodes": (
                                    DCMSGlobalNode(te_eV=te_p, ne_m3=ne_p),
                                    DCMSGlobalNode(te_eV=te_m, ne_m3=ne_m),
                                ),
                            }
                        )
                        pair_res = run_dcms_global(pair_req, loaded=model)
                        obs_spread: dict[str, float] = {}
                        if all(p.species_density_m3 is not None for p in pair_res.points):
                            p_hi, p_lo = pair_res.points[0], pair_res.points[1]
                            assert (
                                p_hi.species_density_m3 is not None
                                and p_lo.species_density_m3 is not None
                            )
                            for sp in ("ArII", "ArIII"):
                                obs_spread[f"{sp}_half_span_m3"] = 0.5 * abs(
                                    p_hi.species_density_m3.get(sp, 0.0)
                                    - p_lo.species_density_m3.get(sp, 0.0)
                                )
                            l_hi = _extract_key_lines(p_hi.spectrum) or {}
                            l_lo = _extract_key_lines(p_lo.spectrum) or {}
                            for ln in ("ArI_811p75", "ArI_750p59"):
                                if ln in l_hi and ln in l_lo:
                                    obs_spread[f"{ln}_half_span_W_m2_sr"] = 0.5 * abs(
                                        l_hi[ln] - l_lo[ln]
                                    )
                        unc_out[var] = {
                            "input_1sigma": delta_raw,
                            "bounds_used": (
                                [te_m, te_p]
                                if var == "electron_temperature_eV"
                                else [ne_m, ne_p]
                            ),
                            "spread": obs_spread,
                        }
                    # Also quantify interpolation policy spread (logte vs te).
                    alt_policy: TemperatureEvaluationPolicy = (
                        "continuous_upsilon_te_v1"
                        if config.temperature_policy == "continuous_upsilon_logte_v1"
                        else "continuous_upsilon_logte_v1"
                    )
                    alt_res = run_dcms_global(
                        req.model_copy(
                            update={"temperature_policy": alt_policy, "physics_power": None}
                        ),
                        loaded=model,
                    ).points[0]
                    if alt_res.species_density_m3 is not None:
                        alt_lines = _extract_key_lines(alt_res.spectrum) or {}
                        unc_out["temperature_interpolation_spread"] = {
                            "compared_policy": alt_policy,
                            "ArII_abs_diff_m3": abs(
                                alt_res.species_density_m3.get("ArII", 0.0)
                                - pt.species_density_m3.get("ArII", 0.0)
                            ),
                            "ArI_811p75_abs_diff": abs(
                                alt_lines.get("ArI_811p75", 0.0) - base_lines.get("ArI_811p75", 0.0)
                            ),
                        }
                outputs.append(
                    PVDBridgeRecordResult(
                        record_index=idx,
                        time_s=rec.time_s,
                        zone_id=rec.zone_id,
                        status="ok",
                        condition_identity=res.condition_identity,
                        dataset_sha256=res.dataset_sha256,
                        source_te_eV=rec.electron_temperature_eV,
                        source_ne_m3=rec.electron_density_m3,
                        solved_te_eV=rec.electron_temperature_eV,
                        solved_ne_m3=rec.electron_density_m3,
                        delta_te_eV=0.0,
                        delta_ne_rel=0.0,
                        charge_state_densities_m3=charge_d,
                        nucleus_conservation_rel_err=nuc_err,
                        charge_conservation_rel_err=q_err,
                        power_residual_W=pt.power_residual_W,
                        key_line_radiances_W_m2_sr=_extract_key_lines(pt.spectrum),
                        pvd_v01_projection=proj,
                        uncertainty_propagation=unc_out,
                        warnings=rec_warnings,
                    )
                )
            else:
                if config.physics_power_template is None or config.joint_solve is None:
                    raise ValueError(
                        "discharge_self_consistent mode requires "
                        "physics_power_template and joint_solve"
                    )
                p_abs_sc: float | None = (
                    config.absorbed_power_override_W
                    if config.absorbed_power_override_W is not None
                    else rec.absorbed_power_W
                )
                if p_abs_sc is None:
                    raise ValueError(
                        f"record {idx} lacks absorbed_power_W; supply absorbed_power_override_W"
                    )
                power_spec = config.physics_power_template.model_copy(
                    update={"volume_m3": rec.zone_volume_m3, "absorbed_power_W": p_abs_sc}
                )
                req = DCMSGlobalRequest(
                    schema_version=SCHEMA_VERSION_V2,
                    model_id=config.model_id,
                    pressure_Pa=rec.gas_pressure_Pa,
                    gas_temperature_K=rec.gas_temperature_K,
                    pressure_eos=config.pressure_eos,
                    boundary=config.boundary,
                    transport_reference=config.transport_reference,
                    physics_power=power_spec,
                    temperature_policy=config.temperature_policy,
                    joint_solve=config.joint_solve,
                    nodes=(),
                    min_nm=config.min_nm,
                    max_nm=config.max_nm,
                    los_m=config.los_m,
                    spectrum=config.spectrum,
                )
                res = run_dcms_global(req, loaded=model)
                js = res.joint_solve
                assert js is not None
                if not js.solutions:
                    outputs.append(
                        PVDBridgeRecordResult(
                            record_index=idx,
                            time_s=rec.time_s,
                            zone_id=rec.zone_id,
                            status="no_solution",
                            reason=js.reason,
                            condition_identity=res.condition_identity,
                            dataset_sha256=res.dataset_sha256,
                            source_te_eV=rec.electron_temperature_eV,
                            source_ne_m3=rec.electron_density_m3,
                            warnings=rec_warnings,
                        )
                    )
                    continue
                sol = js.solutions[0]
                pops = sol.spectrum.populations_m3 if sol.spectrum is not None else {}
                charge_d, nuc_err, q_err, proj = _extract_projection(
                    pops, sol.species_density_m3, sol.total_argon_m3, sol.ne_m3
                )
                outputs.append(
                    PVDBridgeRecordResult(
                        record_index=idx,
                        time_s=rec.time_s,
                        zone_id=rec.zone_id,
                        status="multiple_solutions" if js.multiplicity_detected else "ok",
                        reason=js.reason,
                        condition_identity=res.condition_identity,
                        dataset_sha256=res.dataset_sha256,
                        source_te_eV=rec.electron_temperature_eV,
                        source_ne_m3=rec.electron_density_m3,
                        solved_te_eV=sol.te_eV,
                        solved_ne_m3=sol.ne_m3,
                        delta_te_eV=sol.te_eV - rec.electron_temperature_eV,
                        delta_ne_rel=(sol.ne_m3 - rec.electron_density_m3)
                        / max(rec.electron_density_m3, 1e-300),
                        charge_state_densities_m3=charge_d,
                        nucleus_conservation_rel_err=nuc_err,
                        charge_conservation_rel_err=q_err,
                        power_residual_W=sol.power_residual_W,
                        key_line_radiances_W_m2_sr=_extract_key_lines(sol.spectrum),
                        pvd_v01_projection=proj,
                        warnings=rec_warnings,
                    )
                )
        except (ValueError, RuntimeError, ArithmeticError, OSError) as exc:
            outputs.append(
                PVDBridgeRecordResult(
                    record_index=idx,
                    time_s=rec.time_s,
                    zone_id=rec.zone_id,
                    status="failed",
                    reason=str(exc),
                    source_te_eV=rec.electron_temperature_eV,
                    source_ne_m3=rec.electron_density_m3,
                    warnings=rec_warnings,
                )
            )
    return PVDBridgeResult(
        mode=config.mode,
        source_format=source.source_format,
        source_state_id=source.source_state_id,
        model_id=config.model_id,
        dataset_sha256=dataset_sha,
        discharge_credibility=source.discharge_credibility,
        warnings=list(source.warnings),
        records=outputs,
    )
