"""Lab 15 (Ch 15): FastAPI offline backend contract, run_id guard, and path sanitization."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.main import create_app  # noqa: E402


def main() -> int:
    app = create_app()
    client = TestClient(app)

    # 1. Read-only EXP-AR-v1.0.0 experiment interface status
    exp_resp = client.get("/api/experiment/status")
    exp_data = exp_resp.json()

    # 2. Historical read-only status must never leak host absolute paths
    m2_status_resp = client.get("/api/m2/retrieval/status")
    m2_status_text = m2_status_resp.text
    m2_status_json = m2_status_resp.json()

    # 3. Malicious run_id path-traversal attempt must be rejected
    bad_run_resp = client.get("/api/runs/..%2F..%2FAGENTS.md")
    bad_hex_resp = client.get("/api/runs/not_a_12_hex")

    contract_id = exp_data.get("contract_id", exp_data.get("status"))
    print("[Lab 15] FastAPI Offline Fullstack Contract & Security Audit")
    print(f"  GET /api/experiment/status   -> {exp_resp.status_code}, contract={contract_id}")
    print(
        f"  GET /api/m2/retrieval/status -> {m2_status_resp.status_code}, "
        f"available={m2_status_json.get('available')}"
    )
    print(
        f"  Traversal run_id={bad_run_resp.status_code} | "
        f"Non-hex run_id={bad_hex_resp.status_code}"
    )

    assert exp_resp.status_code == 200
    assert m2_status_resp.status_code == 200
    assert "D:\\" not in m2_status_text and "C:\\" not in m2_status_text
    assert bad_run_resp.status_code in {400, 404, 422}
    assert bad_hex_resp.status_code in {400, 404, 422}
    print("Lab 15 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
