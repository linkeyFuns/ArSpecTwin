from pathlib import Path

import pytest

from workflows import run_m2_window_retrieval as flow

CASE = Path("reports/m2_return_self_describing_4pct_20261119_v0.1.0")
LIBRARY = Path("reports/m2_window_library_750_850_20261124_v0.1.0")


def test_pipeline_rejects_overlapping_outputs_before_forward(tmp_path, monkeypatch):
    monkeypatch.setattr(
        flow.simulate_m2_instrument_window, "run", lambda *_: pytest.fail("unexpected forward")
    )
    forward = tmp_path / "forward"
    with pytest.raises(ValueError, match="overlaps"):
        flow.run_pipeline(CASE, LIBRARY, forward, forward / "ranking", "covered-lines")
    assert not forward.exists()


@pytest.mark.local_reports
def test_pipeline_rejects_clipped_two_line_coverage_before_forward(tmp_path, monkeypatch):
    monkeypatch.setattr(
        flow.simulate_m2_instrument_window, "run", lambda *_: pytest.fail("unexpected forward")
    )
    with pytest.raises(ValueError, match="two-line scoring requires full coverage"):
        flow.run_pipeline(CASE, LIBRARY, tmp_path / "forward", tmp_path / "ranking", "two-line")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.local_reports
def test_rank_failure_retains_forward_and_reports_retry(tmp_path, monkeypatch):
    forward, ranking = tmp_path / "forward", tmp_path / "ranking"

    def fake_forward(source, destination, low, high, count):
        assert source == CASE.resolve() and destination == forward
        assert (low, high, count) == (750, 850, 1024)
        destination.mkdir()
        (destination / "saved").write_text("completed", encoding="utf-8")

    def fail_rank(source, library, destination, aperture):
        assert (source, library, destination, aperture) == (
            forward,
            LIBRARY.resolve(),
            ranking,
            "covered-lines",
        )
        assert (source / "saved").is_file()
        raise OSError("injected ranking write failure")

    monkeypatch.setattr(flow.simulate_m2_instrument_window, "run", fake_forward)
    monkeypatch.setattr(flow, "retrieve", fail_rank)
    with pytest.raises(RuntimeError, match="workflows.retrieve_m2_instrument_window") as failure:
        flow.run_pipeline(CASE, LIBRARY, forward, ranking, "covered-lines")
    assert str(forward) in str(failure.value)
    assert isinstance(failure.value.__cause__, OSError)
    assert (forward / "saved").read_text(encoding="utf-8") == "completed"
    assert not ranking.exists()
