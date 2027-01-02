"""Top-level CLI commands (info and CR research model entries)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from arspectwin import __version__
from arspectwin.cli_commands.apps import app


@app.command()
def info() -> None:
    """Print software status without claiming a validated physical model."""

    typer.echo(f"ArSpecTwin {__version__}")
    typer.echo("research prototype; no bundled atomic database or diagnostic claim")


@app.command("dcms-global")
def dcms_global(
    request_json: Annotated[Path, typer.Argument(help="Versioned dcms-global/1 or /2 JSON.")],
    out: Annotated[Path, typer.Option(help="New JSON result file.")],
    asset_root: Path | None = None,
) -> None:
    """Evaluate DCMS particle/power balances or coupled (Te, ne) solutions."""
    from arspectwin.simulate.dcms_global import DCMSGlobalRequest, run_dcms_global

    try:
        if out.exists():
            raise FileExistsError(f"result file already exists: {out}")
        request = DCMSGlobalRequest.model_validate_json(request_json.read_bytes())
        result = run_dcms_global(request, asset_root=asset_root)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(result.model_dump_json(indent=2) + "\n")
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@app.command("pvd-bridge")
def pvd_bridge(
    source_json: Annotated[
        Path, typer.Argument(help="PVDPlasmaTwin PlasmaState or arspec_cr_request 0.1.0 JSON.")
    ],
    config_json: Annotated[Path, typer.Argument(help="pvd-arspec-bridge/1 config JSON.")],
    out: Annotated[Path, typer.Option(help="New JSON bridge result file.")],
    asset_root: Path | None = None,
) -> None:
    """Run ArSpecTwin CR forward or self-consistent solves for PVDPlasmaTwin state records."""
    from arspectwin.simulate.pvd_bridge import (
        PVDBridgeConfig,
        parse_pvd_source_file,
        run_pvd_bridge,
    )

    try:
        if out.exists():
            raise FileExistsError(f"result file already exists: {out}")
        source = parse_pvd_source_file(source_json)
        config = PVDBridgeConfig.model_validate_json(config_json.read_bytes())
        result = run_pvd_bridge(source, config, asset_root=asset_root)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(result.model_dump_json(indent=2) + "\n")
    except (OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@app.command("cr-research")
def cr_research(
    out: Annotated[Path, typer.Option(help="New JSON result file.")],
    model_id: str = "crv12_306state",
    asset_root: Path | None = None,
    mode: str = "fixed_ne",
    te: Annotated[float, typer.Option(help="Electron temperature in eV.")] = 2.0,
    ne: Annotated[float | None, typer.Option(help="Electron number density in m^-3.")] = None,
    total: Annotated[float, typer.Option(help="Total argon number density in m^-3.")] = 1e18,
    n_ar1: Annotated[
        float | None,
        typer.Option(help="Specified Ar I density in m^-3 (specified_state mode)."),
    ] = None,
    n_ar2: Annotated[
        float | None,
        typer.Option(help="Specified Ar II density in m^-3 (specified_state mode)."),
    ] = None,
    n_ar3: Annotated[
        float | None,
        typer.Option(help="Specified Ar III density in m^-3 (specified_state mode)."),
    ] = None,
    los_m: float = 0.05,
    min_nm: float = 300.0,
    max_nm: float = 900.0,
    gaussian_sigma_nm: float = 0.05,
    instrument_fwhm_nm: float = 0.2,
    pixel_count: int = 2048,
    exposure_s: float = 0.01,
    without_lines: bool = False,
    source_only: bool = False,
    observe: bool = False,
    temperature_policy: str | None = None,
    line_policy: str = "thin_gaussian_v1",
    gas_temp_k: float | None = None,
    pressure_pa: float | None = None,
    pressure_eos: str | None = None,
    include_stark: bool = False,
    no_vdw: bool = False,
    no_natural: bool = False,
    ion_loss_length_m: float | None = None,
    ion_wall_loss_s: float | None = None,
    sheath_edge_factor: float = 0.5,
    metastable_wall_loss_s: float = 0.0,
    escape_mode: str = "none",
    escape_length_m: float | None = None,
    hot_electron_fraction: float = 0.0,
    hot_electron_te: float | None = None,
    transfer: str | None = None,
    request_file: Annotated[
        Path | None, typer.Option(help="Use this complete JSON request instead of scalar options."),
    ] = None,
) -> None:
    """Export a registered CR theory spectrum and an uncalibrated virtual observation."""
    from arspectwin.simulate.cr_research import (
        CRForwardOptions,
        CRResearchRequest,
        run_cr_research_spectrum,
    )

    try:
        if out.exists():
            raise FileExistsError(f"refusing to overwrite: {out}")
        if source_only and observe:
            raise ValueError("--source-only and --observe are mutually exclusive")
        if request_file is not None:
            if source_only or observe:
                raise ValueError("set forward.observe in --request-file")
            request = CRResearchRequest.model_validate_json(request_file.read_bytes())
        else:
            forward_payload = None
            if source_only or observe or line_policy != "thin_gaussian_v1" or transfer is not None:
                is_voigt = line_policy == "physical_voigt_v1"
                forward_payload = CRForwardOptions.model_validate({
                    "policy": line_policy,
                    "observe": observe,
                    "include_natural": (not no_natural) if is_voigt else None,
                    "include_van_der_waals": (not no_vdw) if is_voigt else None,
                    "include_stark": include_stark if is_voigt else None,
                    "transfer": transfer,
                })
            boundary_payload = None
            if (
                ion_loss_length_m is not None
                or ion_wall_loss_s is not None
                or sheath_edge_factor != 0.5
                or metastable_wall_loss_s != 0.0
                or escape_mode != "none"
                or escape_length_m is not None
                or hot_electron_fraction != 0.0
                or hot_electron_te is not None
            ):
                if ion_loss_length_m is not None:
                    ion_loss_mode = "bohm_unmagnetized_ref_v1"
                elif ion_wall_loss_s is not None:
                    ion_loss_mode = "explicit_frequency"
                else:
                    ion_loss_mode = "none"
                boundary_payload = {
                    "ion_loss_mode": ion_loss_mode,
                    "effective_loss_length_m": ion_loss_length_m,
                    "ion_wall_loss_s": ion_wall_loss_s,
                    "sheath_edge_factor": sheath_edge_factor,
                    "metastable_wall_loss_s": metastable_wall_loss_s,
                    "escape_factor_mode": escape_mode,
                    "escape_length_m": escape_length_m,
                    "hot_electron_fraction": hot_electron_fraction,
                    "hot_electron_temperature_eV": hot_electron_te,
                }
            species_densities_payload: dict[str, float] | None = None
            if n_ar1 is not None or n_ar2 is not None or n_ar3 is not None:
                species_densities_payload = {}
                if n_ar1 is not None:
                    species_densities_payload["ArI"] = n_ar1
                if n_ar2 is not None:
                    species_densities_payload["ArII"] = n_ar2
                if n_ar3 is not None:
                    species_densities_payload["ArIII"] = n_ar3
            resolved_total_arg = (
                float(sum(species_densities_payload.values()))
                if mode == "specified_state"
                and species_densities_payload
                and sum(species_densities_payload.values()) > 0.0
                else total
            )
            request = CRResearchRequest.model_validate({
                "model_id": model_id, "mode": mode, "te_eV": te,
                "ne_m3": 1e17 if ne is None and mode == "fixed_ne" else ne,
                "total_ar_m3": resolved_total_arg,
                "species_densities_m3": species_densities_payload,
                "los_m": los_m, "min_nm": min_nm, "max_nm": max_nm,
                "gaussian_sigma_nm": gaussian_sigma_nm, "instrument_fwhm_nm": instrument_fwhm_nm,
                "exposure_s": exposure_s, "pixel_count": pixel_count,
                "include_lines": not without_lines,
                "forward": forward_payload,
                "temperature_policy": temperature_policy,
                "gas_temperature_K": gas_temp_k,
                "pressure_Pa": pressure_pa,
                "pressure_eos": pressure_eos,
                "boundary": boundary_payload,
            })
        result = run_cr_research_spectrum(request, asset_root=asset_root)
        payload = result.model_dump_json() + "\n"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(payload)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"{result.model_id} {result.applicability_status} "
               f"{result.line_count} lines -> {out}")


@app.command("cr-models")
def cr_models(
    asset_root: Path | None = None,
    registry: Path | None = None,
    skip_hash: bool = False,
) -> None:
    """List registry-bound CR research models, availability, license and evidence metadata."""
    from arspectwin.simulate.cr_research import list_cr_research_models

    try:
        catalog = list_cr_research_models(
            asset_root=asset_root, registry_path=registry, verify_hashes=not skip_hash,
        )
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(catalog.model_dump_json(indent=2))


@app.command("cr-restore")
def cr_restore(
    model_id: Annotated[str, typer.Option(help="Registered CR model id.")],
    asset_root: Annotated[Path, typer.Option(help="Explicit asset root destination.")],
    bundle_dir: Annotated[Path | None, typer.Option(help="Local hash-locked bundle root.")] = None,
) -> None:
    """Restore a registered model into an explicit asset root from local source or bundle."""
    from arspectwin.simulate.cr_model_registry import (
        restore_model_asset,
        restore_model_bundle,
        verify_restored_asset,
    )

    try:
        if bundle_dir is not None:
            restored = restore_model_bundle(bundle_dir, asset_root, model_id=model_id)
        else:
            restored = restore_model_asset(model_id, asset_root)
        verified = verify_restored_asset(model_id, asset_root)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(
        {"restored": restored, "verified": verified}, ensure_ascii=False, indent=2,
    ))


@app.command("cr-package")
def cr_package(
    model_id: Annotated[str, typer.Option(help="Registered CR model id.")],
    destination: Annotated[Path, typer.Option(help="Bundle destination root.")],
) -> None:
    """Create a local-only hash-locked model bundle with source and license metadata."""
    from arspectwin.simulate.cr_model_registry import package_model_bundle

    try:
        result = package_model_bundle(model_id, destination)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))

