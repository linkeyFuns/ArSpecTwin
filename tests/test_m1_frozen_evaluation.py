"""Evaluation reporting preserves exclusions/failures and frozen identities."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.learn.m1_frozen_evaluation import finish_evaluation, validate_frozen_evaluation

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0"


pytestmark = pytest.mark.local_reports


def test_missing_protocol_is_not_an_implicit_new_evaluation(tmp_path):
    with pytest.raises(OSError):
        finish_evaluation(tmp_path)


def test_finish_replays_saved_source_without_training_and_rejects_rehash(tmp_path):
    if not (SOURCE / "simulation/m1-operating-sweep.manifest.json").exists():
        pytest.skip("new CPU simulation has not completed locally")
    root = tmp_path / "evaluation"
    root.mkdir()
    for name in ("protocol.json", "protocol.sha256"):
        shutil.copyfile(SOURCE / name, root / name)
    shutil.copytree(SOURCE / "simulation", root / "simulation")
    finish_evaluation(root)
    p = json.loads((root / "frozen-evaluation.manifest.json").read_text(encoding="utf-8"))
    assert p["new_training_fit_count"] == 0
    assert p["statistics"]["requested_row_count"] == 24
    assert p["statistics"]["common_group_count"] == 8
    with np.load(root / "evaluation.npz", allow_pickle=False) as a:
        assert a["predictions_SI"].shape == (36, 3, 6)
        assert np.isnan(a["predictions_SI"][~a["requested"]]).all()
        arrays = {k: a[k] for k in a.files}
    validate_frozen_evaluation(root)
    with pytest.raises(ValueError, match="exists"):
        finish_evaluation(root)
    arrays["predictions_SI"][5, 0, 0] += 100
    np.savez_compressed(root / "evaluation.npz", **arrays)
    p["output_hashes"]["evaluation.npz"] = file_sha256(root / "evaluation.npz")
    (root / "frozen-evaluation.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_frozen_evaluation(root)
