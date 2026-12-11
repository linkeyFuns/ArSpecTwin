"""Reconcile the synthetic exchange fixture against a local spectra-platform reader."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from arspectwin.atomic.io import file_sha256, normalize_sha256
from arspectwin.experiment.spectra_object import import_spectra_object

_FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/spectra_object_v04"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spectra_platform", type=Path)
    args = parser.parse_args()
    platform = args.spectra_platform.resolve()
    if not (platform / "spectra_core" / "schema.py").is_file():
        parser.error("spectra-platform checkout is missing spectra_core/schema.py")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(platform))
    from spectra_core.schema import from_dict, validate

    path = _FIXTURE / "object.json"
    upstream = from_dict(json.loads(path.read_bytes()))
    fields = upstream.extensions["arspectwin_oes_exchange"]["fields"]
    source = import_spectra_object(path, expected_sha256=file_sha256(path), data_root=_FIXTURE)
    raw, processed = upstream.measures
    expected_wavelengths = tuple(nm * 1e-9 for nm in upstream.axes[0].values)
    checks = {
        "object ID": source.upstream_object_id == upstream.id,
        "wavelength axis": source.wavelength_m == expected_wavelengths,
        "wavelength medium": source.wavelength_medium.value == fields["wavelength_medium"],
        "raw counts": source.raw_counts == tuple(raw.values),
        "processed intensity": source.processed_intensity == tuple(processed.values),
        "processed unit": source.processed_intensity_unit == processed.unit,
        "processed missing data": source.processed_missing_semantics == processed.missing_semantics,
        "variance": source.variance == tuple(
            None if sigma is None else sigma**2 for sigma in processed.sigma
        ),
        "mask": source.usable_mask == tuple(fields["usable_mask"]),
        "mask reasons": source.mask_reasons == tuple(map(tuple, fields["mask_reasons"])),
        "time": source.acquired_at.isoformat() == fields["acquired_at"],
        "exposure": source.exposure_s == tuple(fields["exposure_s"]),
        "instrument": source.instrument_id == fields["instrument_id"],
        "calibration": source.calibration_id == fields["calibration_id"],
        "sources": source.source_sha256 == {
            key: normalize_sha256(value) for key, value in upstream.provenance.source_sha256.items()
        },
        "parents": source.parent_sha256 == {
            key: source.source_sha256[value] for key, value in fields["parent_source_paths"].items()
        },
        "relations": source.relations == tuple(upstream.relations),
        "history": source.processing_history == tuple(fields["processing_history"]),
        "recipe": source.upstream_recipe == upstream.provenance.recipe,
    }
    failures = [name for name, matched in checks.items() if not matched]
    if failures:
        parser.exit(1, f"Exchange differences: {', '.join(failures)}\n")
    warnings = [entry["code"] for entry in validate(upstream)["warnings"]]
    print(
        f"{len(raw.values)} aligned points, {len(checks)} fields checked, "
        f"upstream warnings={warnings}"
    )


if __name__ == "__main__":
    main()
