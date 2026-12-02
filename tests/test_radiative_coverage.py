"""Radiative-loss coverage contracts; miniature atoms are test fixtures only."""

import importlib
import importlib.util
import json
from datetime import date

import pytest
from test_nist_parser import SYNTHETIC_NIST_LIKE_TSV

from arspectwin.atomic import snapshot_from_nist_asd_tsv, write_atomic_snapshot_yaml
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition


def module():
    name = "arspectwin.kinetics.radiative_coverage"
    assert importlib.util.find_spec(name) is not None, "Radiative coverage audit not implemented"
    return importlib.import_module(name)


def atoms():
    source = SourceRecord(
        source_id="test",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status="unknown",
    )
    levels = tuple(
        AtomicLevel(
            level_id=f"lower{i}",
            species="test-only",
            display_name=f"lower{i}",
            energy_eV=0.1 * i,
            degeneracy=3,
            source_id="test",
            configuration="test.4s",
        )
        for i in range(1, 5)
    ) + (
        AtomicLevel(
            level_id="upper",
            species="test-only",
            display_name="upper",
            energy_eV=2,
            degeneracy=3,
            source_id="test",
            configuration="test.4p",
        ),
    )

    def line(identity, lower, wave, rate, **extra):
        return Transition(
            transition_id=identity,
            upper_level_id="upper",
            lower_level_id=lower,
            wavelength_nm=wave,
            wavelength_medium="air",
            einstein_a_s=rate,
            source_id="test",
            **extra,
        )

    lines = (line("visible1", "lower1", 750, 2), line("visible2", "lower2", 800, 3))
    narrow = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="narrow",
        sources=(source,),
        levels=levels,
        transitions=lines,
    )
    wide = narrow.model_copy(
        update={
            "snapshot_id": "candidate",
            "transitions": lines
            + (
                line("infrared", "lower3", 1100, 5),
                line("ritz", "lower4", 700, 2, wavelength_kind="ritz", ritz_wavelength_nm=700),
            ),
        }
    )
    return narrow, wide


def test_known_losses_separate_display_window_from_kinetic_branch_sum():
    narrow, wide = atoms()
    result = module().compare_radiative_coverage(narrow, wide, window_nm=(650, 950))
    row = result["upper_levels"][0]
    assert row["baseline_A_sum_s"] == 5
    assert row["candidate_in_window_A_sum_s"] == 7
    assert row["candidate_A_sum_s"] == 12
    assert row["baseline_over_candidate_A_sum"] == pytest.approx(5 / 12)
    assert {r["reason"] for r in result["added_branches"]} == {
        "outside_window",
        "ritz_only_in_window",
    }
    assert result["physical_lifetime_completeness_proven"] is False
    assert result["human_review_granted"] is False


def test_reordering_transitions_does_not_change_loss_or_branch_identity():
    narrow, wide = atoms()
    result = module().compare_radiative_coverage(narrow, wide, window_nm=(650, 950))
    changed = wide.model_copy(update={"transitions": tuple(reversed(wide.transitions))})
    assert module().compare_radiative_coverage(narrow, changed, window_nm=(650, 950)) == result


def test_changed_retained_A_is_rejected_not_labeled_a_new_branch():
    narrow, wide = atoms()
    lines = (wide.transitions[0].model_copy(update={"einstein_a_s": 9}), *wide.transitions[1:])
    with pytest.raises(ValueError, match="retained"):
        module().compare_radiative_coverage(
            narrow, wide.model_copy(update={"transitions": lines}), window_nm=(650, 950)
        )


def test_removed_retained_transition_is_not_silently_ignored():
    narrow, wide = atoms()
    with pytest.raises(ValueError, match="retained"):
        module().compare_radiative_coverage(
            narrow,
            wide.model_copy(update={"transitions": wide.transitions[1:]}),
            window_nm=(650, 950),
        )


def test_same_state_pair_cannot_be_counted_twice_under_different_ids():
    narrow, wide = atoms()
    duplicate = wide.transitions[-1].model_copy(
        update={"transition_id": "duplicate", "wavelength_nm": 701}
    )
    with pytest.raises(ValueError, match="duplicate.*pair"):
        module().compare_radiative_coverage(
            narrow,
            wide.model_copy(update={"transitions": (*wide.transitions, duplicate)}),
            window_nm=(650, 950),
        )


@pytest.mark.parametrize("change", ["source", "level"])
def test_changed_source_or_level_identity_cannot_be_compared_as_filter_only(change):
    narrow, wide = atoms()
    if change == "source":
        wide = wide.model_copy(
            update={
                "sources": (
                    wide.sources[0].model_copy(update={"source_hash": "sha256:" + "1" * 64}),
                )
            }
        )
    else:
        wide = wide.model_copy(
            update={
                "levels": (*wide.levels[:-1], wide.levels[-1].model_copy(update={"energy_eV": 2.1}))
            }
        )
    with pytest.raises(ValueError, match="identity"):
        module().compare_radiative_coverage(narrow, wide, window_nm=(650, 950))


@pytest.mark.parametrize("window", [(950, 650), (0, 950), (650, float("nan"))])
def test_invalid_window_is_rejected(window):
    narrow, wide = atoms()
    with pytest.raises(ValueError, match="window"):
        module().compare_radiative_coverage(narrow, wide, window_nm=window)


def test_nonfinite_A_never_produces_infinite_loss_summary():
    narrow, wide = atoms()
    lines = (
        *wide.transitions[:-1],
        wide.transitions[-1].model_copy(update={"einstein_a_s": float("inf")}),
    )
    with pytest.raises(ValueError, match="finite"):
        module().compare_radiative_coverage(
            narrow, wide.model_copy(update={"transitions": lines}), window_nm=(650, 950)
        )


def files(tmp_path):
    raw = tmp_path / "source.tsv"
    raw.write_text(SYNTHETIC_NIST_LIKE_TSV, encoding="utf-8")
    narrow = snapshot_from_nist_asd_tsv(
        raw,
        wavelength_min_nm=650,
        wavelength_max_nm=950,
        access_date=date(2026, 9, 11),
        only_4p_to_4s=True,
        require_observed_wavelength=True,
    )
    path = tmp_path / "narrow.yaml"
    write_atomic_snapshot_yaml(narrow, path)
    return raw, path


def workflow():
    module()
    return importlib.import_module("workflows.audit_m2_radiative_coverage")


def test_artifact_creation_preserves_inputs_and_handles_no_added_branches(tmp_path):
    raw, narrow = files(tmp_path)
    before = (raw.read_bytes(), narrow.read_bytes())
    out = tmp_path / "new-result"
    result = workflow().build(raw, narrow, out)
    assert result["status"] == "completed"
    assert (raw.read_bytes(), narrow.read_bytes()) == before
    saved = json.loads((out / "radiative-coverage.json").read_text(encoding="utf-8"))
    assert saved["added_branches"] == []
    assert saved["physical_lifetime_completeness_proven"] is False
    assert (out / "candidate-atomic.yaml").exists()
    assert (out / "radiative-losses.png").exists()
    with pytest.raises(FileExistsError):
        workflow().build(raw, narrow, out)


def test_output_inside_an_existing_result_is_refused_before_writes(tmp_path):
    raw, narrow = files(tmp_path)
    frozen = tmp_path / "frozen"
    frozen.mkdir()
    (frozen / "example.manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="frozen"):
        workflow().build(raw, narrow, frozen / "new-child")
    assert not (frozen / "new-child").exists()


def test_raw_identity_mismatch_fails_before_output_creation(tmp_path):
    raw, narrow = files(tmp_path)
    raw.write_bytes(raw.read_bytes() + b"\n")
    out = tmp_path / "never-created"
    with pytest.raises(ValueError, match="identity"):
        workflow().build(raw, narrow, out)
    assert not out.exists()
