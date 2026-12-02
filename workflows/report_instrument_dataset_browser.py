"""Audit a running loopback dataset browser against saved arrays; never generate spectra."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_browser import InstrumentDatasetBrowser, _nullable
from arspectwin.simulate.m1_simulation_job import _canonical


def report(config_path: Path, output: Path) -> dict[str, Any]:
    output = output.resolve()
    if output.exists():
        raise FileExistsError("browser report exists; no overwrite")
    app = InstrumentDatasetBrowser(config_path)
    protected = list(app.roots.values())
    for dataset in app.datasets.values():
        protected.extend(Path(j["job_directory"]) for j in dataset.payload["jobs"])
        protected.extend(
            Path(r["path"]).parent
            for r in dataset.payload["source_bindings"]
            if Path(r["path"]).name == "m1-simulation-demo.manifest.json"
        )
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in protected):
        raise ValueError("report/input directory overlap")

    def get(route: str) -> bytes:
        connection = http.client.HTTPConnection("127.0.0.1", app.config.port, timeout=10)
        try:
            connection.request("GET", route)
            response = connection.getresponse()
            body = response.read()
            if response.status != 200:
                raise ValueError(f"browser HTTP {response.status}: {route}")
            return body
        finally:
            connection.close()

    live = json.loads(get("/api/meta"))
    if live != app.metadata():
        raise ValueError("running browser identity differs from registered files")
    summaries = []
    downloads = []
    for alias, dataset in app.datasets.items():
        if json.loads(get("/api/datasets/" + alias)) != app.dataset_metadata(alias):
            raise ValueError("browser metadata projection mismatch")
        for row in dataset.payload["sample_records"]:
            profile, index = row["profile_id"], row["sample_index"]
            observed = json.loads(get(f"/api/datasets/{alias}/profiles/{profile}/samples/{index}"))
            arrays, local = dataset.domains[profile], row["domain_row_index"]
            expected = dict(
                record=row,
                case=dataset.payload["case_records"][row["case_index"]],
                target_names=dataset.payload["target_names"],
                target_units=dataset.payload["target_units"],
            )
            for key in ("pixel_centers_m", "pixel_edges_m", "bad_pixel_mask"):
                expected[key] = arrays[key].tolist()
            for key in (
                "spectra_counts",
                "cpu_expected_counts",
                "sigma_counts",
                "usable_mask",
                "feature_mask",
                "saturated_mask",
                "targets_SI",
                "exposure_s",
            ):
                expected[key] = arrays[key][local].tolist()
            if observed != _nullable(expected):
                raise ValueError("browser row projection mismatch")
        for relative, digest in app.download_hashes[alias].items():
            received = get(f"/downloads/{alias}/{relative}")
            if "sha256:" + hashlib.sha256(received).hexdigest() != digest:
                raise ValueError("browser download hash mismatch")
            downloads.append(
                dict(alias=alias, artifact=relative, bytes=len(received), sha256=digest)
            )
        for domain in dataset.payload["domains"]:
            arrays = dataset.domains[domain["profile_id"]]
            summaries.append(
                dict(
                    alias=alias,
                    profile_id=domain["profile_id"],
                    shape=list(arrays["spectra_counts"].shape),
                    eligible_row_count=int(np.count_nonzero(arrays["eligible_for_model"])),
                    physical_group_count=domain["physical_group_count"],
                )
            )
    app._check()
    payload = dict(
        schema_version="1.0.0",
        method="actual_loopback_metadata_all_rows_and_downloads_exact_saved_projection",
        created_utc=datetime.now(UTC).isoformat(),
        browser_identity=app.identity,
        source_bindings=[dict(path=p, sha256=h) for p, h in sorted(app.bindings.items())]
        + [dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__))],
        sample_projection_count=sum(d.payload["sample_count"] for d in app.datasets.values()),
        array_projection_tolerance=0.0,
        domains=summaries,
        downloads=downloads,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        sources_unchanged_after_reads=True,
        original_dataset_tier_preserved=True,
    )
    output.mkdir(parents=True, exist_ok=False)
    (output / "browser-audit.manifest.json").write_bytes(_canonical(payload) + b"\n")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = report(args.config, args.output)
    print(
        json.dumps(
            {
                "samples": result["sample_projection_count"],
                "domains": result["domains"],
                "downloads": len(result["downloads"]),
            },
            indent=2,
        )
    )
