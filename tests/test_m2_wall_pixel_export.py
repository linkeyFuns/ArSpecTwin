import pytest

from arspectwin.learn.m1_frozen_predictor import pin
from workflows.export_m2_wall_pixels import require_binding


def test_require_binding_checks_both_path_and_hash(tmp_path):
    source = tmp_path / "request.json"
    source.write_text("one", encoding="utf-8")
    binding = pin(source)
    require_binding([binding], source)
    source.write_text("two", encoding="utf-8")
    with pytest.raises(ValueError, match="required source"):
        require_binding([binding], source)
    with pytest.raises(ValueError, match="required source"):
        require_binding([], source)
