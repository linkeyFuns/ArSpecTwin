"""Use local real atomic identities; generated rates below are algebraic model checks."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.cli import app
from arspectwin.learn.branch_features import background_separation, branch_features, discover_pairs
from arspectwin.learn.m1_branch_ablation import validate_branch_ablation

pytestmark = pytest.mark.local_reports


def _real_pairs():
    repo = Path(__file__).resolve().parents[1]
    path = repo / "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
    if not path.exists():
        pytest.skip("local atomic snapshot is not distributed")
    loaded = load_atomic_snapshot(path)
    selection = load_line_selection(repo / "configs/models/ar_i_m0_line_selection_v0.1.0.yaml")
    transitions = sorted(
        match_line_selection(loaded.snapshot, selection), key=lambda t: t.wavelength_nm
    )
    centers = np.array([t.wavelength_nm * 1e-9 for t in transitions])
    return transitions, centers, discover_pairs(transitions)


def test_pair_identity_and_population_cancellation_on_current_energy_convention():
    transitions, centers, pairs = _real_pairs()
    assert [(p.first_index, p.second_index) for p in pairs] == [(0, 10), (1, 2)]
    r = np.array([-0.1, 0.0, 0.1])
    x = 2 * (centers - 650e-9) / 900e-9
    # Positive normalization is an arbitrary algebraic count scale, not measured population.
    coefficient = np.array([t.einstein_a_s / (t.wavelength_nm * 1e-9) for t in transitions])
    integrals = coefficient[None, :] / coefficient.max() * 1000 * (1 + r[:, None] * x)
    f = branch_features(integrals, centers, pairs, (200e-9, 1100e-9))
    np.testing.assert_allclose(f.response_proxy, r, atol=1e-12)
    changed = integrals.copy()
    changed[:, [0, 10]] *= 13
    changed[:, [1, 2]] *= 0.7
    other = branch_features(changed, centers, pairs, (200e-9, 1100e-9))
    np.testing.assert_allclose(f.values, other.values, atol=1e-12)
    assert f.valid.all()


def test_nonpositive_or_unphysical_branch_is_masked_not_clipped():
    transitions, centers, pairs = _real_pairs()
    coefficient = np.array([t.einstein_a_s / (t.wavelength_nm * 1e-9) for t in transitions])
    areas = np.broadcast_to(coefficient, (2, len(centers))).copy()
    areas[0, 0] = -1
    areas[0, 1] = np.nan
    x = 2 * (centers - 650e-9) / 900e-9
    areas[1] *= 1 + 1.5 * x
    f = branch_features(areas, centers, pairs, (200e-9, 1100e-9))
    assert not np.isfinite(f.response_proxy).any()
    assert f.status[0, 0] == "invalid_integral"
    assert f.status[1, 0] == "nonphysical_response_proxy"
    assert f.valid[1, :2].all()  # log branch ratios remain usable even if proxy fails
    assert np.isnan(f.values[0]).all()


def test_background_proxy_recovers_ideal_affine_product_without_labels():
    w = np.linspace(650e-9, 950e-9, 101)
    centers = np.array([700e-9, 800e-9])  # abstract exclusion coordinates, no atomic data
    r, b = np.array([0.12, -0.12]), np.array([0.2, -0.2])
    x = 2 * (w - 650e-9) / 900e-9
    rate = 2000 * (1 + r[:, None] * x) * (1 + b[:, None] * x) + 0.1
    t = np.array([0.1, 0.2])
    f = background_separation(
        w,
        rate * t[:, None],
        np.ones_like(rate, bool),
        t,
        centers,
        0.65e-9,
        r,
        (200e-9, 1100e-9),
        (200e-9, 1100e-9),
        0.1,
    )
    assert f.valid.all()
    np.testing.assert_allclose(f.values[:, 0], np.log(2000), atol=1e-10)
    np.testing.assert_allclose(f.values[:, 1], b, atol=1e-10)
    np.testing.assert_allclose(f.values[:, 2], 0, atol=1e-10)
    bad = background_separation(
        w,
        rate * t[:, None],
        np.ones_like(rate, bool),
        t,
        centers,
        0.65e-9,
        np.full(2, np.nan),
        (200e-9, 1100e-9),
        (200e-9, 1100e-9),
        0.1,
    )
    assert not bad.valid.any() and set(bad.status) == {"response_unavailable"}


def test_branch_cli_refuses_overwrite_before_config_read(tmp_path):
    r = CliRunner().invoke(
        app, ["simulate", "ablate-m1-branch-features", str(tmp_path), "missing.yaml"]
    )
    assert r.exit_code == 1 and "exists" in r.output


def test_local_ablation_replay_rejects_rehashed_branch_change(tmp_path):
    saved = (
        Path(__file__).resolve().parents[1]
        / "reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0"
    )
    if not saved.exists():
        pytest.skip("local source-bound ablation is not distributed")
    root = tmp_path / "run"
    shutil.copytree(saved, root)
    validate_branch_ablation(root)
    a_path = root / "branch-ablation.npz"
    with np.load(a_path, allow_pickle=False) as npz:
        arrays = {k: npz[k] for k in npz.files}
    arrays["branch_values"][0, 0] += 0.1
    np.savez_compressed(a_path, **arrays)
    manifest = root / "m1-branch-ablation.manifest.json"
    p = json.loads(manifest.read_text(encoding="utf-8"))
    p["output_hashes"][a_path.name] = file_sha256(a_path)
    manifest.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_branch_ablation(root)
