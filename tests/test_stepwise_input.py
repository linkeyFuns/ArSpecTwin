"""CSV bytes, atomic identity, Maxwellian axis and review scope are all explicit."""

import csv
from importlib import import_module

import pytest
import yaml
from test_reduced_cr import _atomic_snapshot

from arspectwin.atomic import write_atomic_snapshot_yaml
from arspectwin.atomic.io import file_sha256


def module():
    return import_module("arspectwin.kinetics.stepwise_input")


def files(tmp_path, *, review="reviewed", kind="source_supported", changes=None, rows=None):
    atomic = tmp_path / "atomic.yaml"
    write_atomic_snapshot_yaml(_atomic_snapshot(), atomic)
    rates = tmp_path / "rates.csv"
    with rates.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "process_id",
                "lower_level_id",
                "upper_level_id",
                "electron_temperature_eV",
                "atomic_gap_eV",
                "rate_coefficient_m3_s",
            ]
        )
        writer.writerows(
            rows or [("s-p", "4s", "4p", 2.0, 1.0, 2e-16), ("s-p", "4s", "4p", 3.0, 1.0, 3e-16)]
        )
    meta = dict(
        schema_version="1.0.0",
        atomic_sha256=file_sha256(atomic),
        coefficient_sha256=file_sha256(rates),
        distribution_model="Maxwellian",
        temperature_axis="electron_temperature_eV",
        rate_unit="m3/s",
        coverage_mode="complete_4s4p",
        provenance=dict(
            source_reference="Synthetic loader fixture, not physical data",
            data_kind=kind,
            review_status=review,
            derivation="Explicit test coefficients; no measured claim",
            redistribution_allowed=False,
        ),
    )
    meta.update(changes or {})
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump(meta), encoding="utf-8")
    return rates, manifest, atomic


def load(paths, temperature=2.0, **kwargs):
    return module().load_stepwise_rate_selection(
        *paths, electron_temperature_eV=temperature, **kwargs
    )


def test_selects_exact_saved_temperature_and_retains_provenance(tmp_path):
    result = load(files(tmp_path))
    assert result.coefficients[0].rate_coefficient_m3_s == 2e-16
    assert result.temperature_eV == 2.0
    assert result.manifest.coverage_mode == "complete_4s4p"
    assert result.manifest.provenance.redistribution_allowed is False
    assert len(result.source_bindings) == 3


def test_attached_selection_uses_bound_temperature_without_a_second_temperature_argument(tmp_path):
    from test_maxwellian_network import network

    result = load(files(tmp_path))
    attached = module().attach_stepwise_selection(
        network(),
        result,
        electron_density_m3=1e16,
        include_excitation=True,
        include_deexcitation=True,
    )
    assert attached.network.active_processes[-2].rate_s == 2.0
    assert attached.network.active_processes[-1].rate_s == pytest.approx(
        1.9784655248401538, rel=1e-13
    )


@pytest.mark.parametrize("temperature", [2.5, 0.0, float("nan"), True])
def test_no_temperature_interpolation_or_invalid_axis(tmp_path, temperature):
    with pytest.raises(ValueError):
        load(files(tmp_path), temperature)


@pytest.mark.parametrize("which", [0, 2])
def test_changed_rate_or_atomic_bytes_rejected(tmp_path, which):
    paths = files(tmp_path)
    paths[which].write_bytes(paths[which].read_bytes() + b"\n")
    with pytest.raises(ValueError, match="identity"):
        load(paths)


@pytest.mark.parametrize(
    "change",
    [
        {"distribution_model": "BOLSIG"},
        {"temperature_axis": "mean_electron_energy_eV"},
        {"rate_unit": "cm3/s"},
        {"coverage_mode": "fill_missing_with_zero"},
    ],
)
def test_eedf_axis_units_and_missing_data_policy_not_silently_relabelled(tmp_path, change):
    with pytest.raises(ValueError):
        load(files(tmp_path, changes=change))


@pytest.mark.parametrize(
    "review,kind", [("unreviewed", "source_supported"), ("test_only", "synthetic_only")]
)
def test_unreviewed_or_synthetic_input_requires_explicit_nonphysical_override(
    tmp_path, review, kind
):
    paths = files(tmp_path, review=review, kind=kind)
    with pytest.raises(ValueError, match="review"):
        load(paths)
    result = load(paths, require_source_review=False)
    assert result.source_review_satisfied is False


@pytest.mark.parametrize(
    "rows",
    [
        [("s-p", "4s", "4p", 2, 1, 2e-16), ("s-p", "4s", "4p", 2, 1, 3e-16)],
        [("s-p", "4s", "4p", 2, 1, 2e-16), ("s-p", "4s", "4p", 3, 2, 3e-16)],
        [("s-p", "4s", "4p", 2, 1, 2e-16), ("s-p", "4s", "4p", -3, 1, 3e-16)],
    ],
)
def test_invalid_unselected_rows_also_rejected(tmp_path, rows):
    with pytest.raises(ValueError):
        load(files(tmp_path, rows=rows))
