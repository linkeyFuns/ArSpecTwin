"""Build the immutable Ar I M2 physical-input packet for identified human review."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics import load_reduced_cr_topology
from arspectwin.review import (
    LXCatReviewSource,
    build_physical_input_review_packet,
    write_physical_input_review_packet,
)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    atomic_path = root / "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
    selection_path = root / "configs/models/ar_i_m0_line_selection_v0.1.0.yaml"
    topology_path = root / "configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml"
    lxcat_path = root / "data/raw/lxcat_puech_ar_complete_20260911.txt"
    output = (
        root
        / "reports/m9_ar_i_m2_physical_input_review_v0.1.0/"
        "ar-i-m2-physical-input-review-v0.1.0.json"
    )

    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    topology = load_reduced_cr_topology(topology_path)
    lxcat_dataset = parse_lxcat_cross_sections(lxcat_path.read_text(encoding="utf-8-sig"))
    packet = build_physical_input_review_packet(
        packet_id="ar-i-m2-physical-input-review-v0.1.0",
        atomic=atomic,
        selection=selection,
        selection_file_sha256=file_sha256(selection_path),
        topology=topology,
        lxcat_dataset=lxcat_dataset,
        lxcat_file_sha256=file_sha256(lxcat_path),
        lxcat_source=LXCatReviewSource(
            platform="LXCat 2",
            contributor_database="Puech / Ar complete set",
            source_version="source_version_not_provided; local_snapshot_2026-09-11",
            access_date=date(2026, 9, 11),
            rights_status="redistribution_and_commercial_use_not_allowed",
        ),
        mapping_tolerance_eV=0.01,
    )
    written = write_physical_input_review_packet(packet, output)
    print(written)


if __name__ == "__main__":
    main()
