"""Parallel checking retains original per-record checks and ordered failure."""

from threading import Lock
from urllib.error import HTTPError

import pytest
from test_m2_platform import request
from test_m2_platform import service as service

from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform import m2_parallel_runtime as speed
from arspectwin.platform.m2_compatible_runtime import compatible_handler


def test_every_record_checked_with_original_checker(tmp_path, monkeypatch):
    records = []
    for index in range(12):
        path = tmp_path / str(index)
        path.write_bytes(bytes([index]))
        records.append(pin(path))
    seen = []
    lock = Lock()
    original = speed.check_sources

    def tracked(rows):
        assert len(rows) == 1
        original(rows)
        with lock:
            seen.append(rows[0]["path"])

    monkeypatch.setattr(speed, "check_sources", tracked)
    speed.parallel_check(records)
    assert sorted(seen) == sorted(r["path"] for r in records)


def test_same_length_drift_with_restored_timestamp_rejected(tmp_path):
    import os

    path = tmp_path / "source"
    path.write_bytes(b"original")
    record = pin(path)
    stat = path.stat()
    speed.parallel_check([record])
    path.write_bytes(b"tampered")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    with pytest.raises(ValueError, match="source hash mismatch"):
        speed.parallel_check([record])


def test_missing_source_and_first_record_failure_retained(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for path in (a, b):
        path.write_bytes(b"bound")
    records = [dict(pin(a), role="first"), dict(pin(b), role="second")]
    a.write_bytes(b"changed")
    b.unlink()
    with pytest.raises(ValueError, match="first"):
        speed.parallel_check(records)
    with pytest.raises(FileNotFoundError):
        speed.parallel_check(records[1:])


def test_link_rejection_preserved(tmp_path, monkeypatch):
    path = tmp_path / "source"
    path.write_bytes(b"bound")
    record = pin(path)
    monkeypatch.setattr(type(path), "is_symlink", lambda self: self == path)
    with pytest.raises(ValueError, match="source hash mismatch"):
        speed.parallel_check([record])


def test_real_http_gates_and_live_drift_rejection(service, tmp_path):
    app, runtime, url, config = service
    source = tmp_path / "parallel-source"
    source.write_bytes(b"bound")
    runtime.compatibility = dict(sources=[pin(source)])
    runtime.sources.append(pin(source))
    server = runtime.servers["hub"]
    server.RequestHandlerClass = speed.parallel_handler(
        compatible_handler(server.RequestHandlerClass, runtime), runtime
    )
    with request(url, "/") as response:
        assert b"F2b-G1" in response.read()
    with request(url, "/api/m2/catalog") as response:
        import json

        catalog = json.load(response)
    with pytest.raises(HTTPError) as error:
        request(url, "/api/m2/jobs", config)
    assert error.value.code == 403
    assert app.jobs == {}
    source.write_bytes(b"drift")
    headers = {
        "Origin": url,
        "Content-Type": "application/json",
        "X-ArSpec-M2": catalog["capability"],
    }
    for method in ("GET", "POST"):
        with pytest.raises(HTTPError) as error:
            request(
                url,
                "/api/m2/catalog" if method == "GET" else "/api/m2/jobs",
                None if method == "GET" else config,
                headers if method == "POST" else None,
            )
        assert error.value.code == 409
    assert app.jobs == {}
