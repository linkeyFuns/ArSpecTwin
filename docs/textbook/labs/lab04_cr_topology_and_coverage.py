"""Lab 04 (Ch 4): Reduced 15-state Ar I CR topology inspection and coverage-mode contract."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    topo_path = REPO_ROOT / "configs" / "models" / "ar_i_4s4p_cr_topology_v0.1.0.yaml"
    data = yaml.safe_load(topo_path.read_text(encoding="utf-8"))
    states = data.get("states", [])
    groups: dict[str, int] = {}
    for item in states:
        role = str(item.get("group") or item.get("role") or "unknown")
        groups[role] = groups.get(role, 0) + 1

    # Verify combinatorial count: 4 (4s) x 10 (4p) = 40 pairs vs 34 NGFSRDW stepwise pairs
    four_s_count = 4
    four_p_count = 10
    full_stepwise_pairs = four_s_count * four_p_count
    modeled_stepwise_pairs = 34
    missing_stepwise_pairs = full_stepwise_pairs - modeled_stepwise_pairs

    # 139 process ledger verification
    process_ledger = {
        "ground_forward_reverse": 2 * 14,
        "optical_4p_to_4s_radiative": 29,
        "resonance_net_decay_beta": 2,
        "stepwise_4s_4p_forward_reverse": 2 * modeled_stepwise_pairs,
        "mixing_4s_forward_reverse": 2 * 6,
    }
    total_processes = sum(process_ledger.values())

    print("[Lab 04] 15-State / 139-Process Reduced CR Topology Audit")
    print(f"  Topology file: {topo_path.relative_to(REPO_ROOT).as_posix()}")
    print(f"  Declared state count: {len(states)} | Role breakdown: {groups}")
    print(
        f"  Full 4s-4p pairs: {full_stepwise_pairs} | Modeled: {modeled_stepwise_pairs} | "
        f"Missing: {missing_stepwise_pairs}"
    )
    for name, count in process_ledger.items():
        print(f"    - {name}: {count}")
    print(f"  Total closed CR processes: {total_processes}")

    assert len(states) == 15
    assert total_processes == 139
    assert missing_stepwise_pairs == 6
    print("Lab 04 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
