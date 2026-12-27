"""HMAC-SHA256 pre-deployment diff signer for EU Machinery Regulation 2023/1230 triage."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

from scripts.eval_robotics_gate import evaluate_plan

DEFAULT_DATASET = Path("data/robotics_golden_v1.json")


def canonical_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def run_snapshot(dataset_path: Path = DEFAULT_DATASET) -> list[dict]:
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    snapshot = []
    for item in cases:
        decision, code = evaluate_plan(item["plan"])
        snapshot.append(
            {
                "id": item["id"],
                "decision": decision,
                "violation_code": code,
            }
        )
    return snapshot


def build_signed_diff(
    baseline: list[dict],
    candidate: list[dict],
    signing_key: bytes,
    release_tag: str = "dev-local",
) -> dict:
    base_by_id = {row["id"]: row for row in baseline}
    cand_by_id = {row["id"]: row for row in candidate}
    all_ids = sorted(set(base_by_id) | set(cand_by_id))

    changes: list[dict] = []
    for case_id in all_ids:
        b = base_by_id.get(case_id)
        c = cand_by_id.get(case_id)
        if b != c:
            changes.append({"id": case_id, "baseline": b, "candidate": c})

    payload = {
        "schema": "eu-machinery-2023-1230-diff-v1",
        "release_tag": release_tag,
        "retention_years_upload_log": 5,
        "retention_years_decision_log": 1,
        "total_cases": len(all_ids),
        "changed_count": len(changes),
        "substantial_modification": len(changes) > 0,
        "baseline_sha256": hashlib.sha256(canonical_json(baseline)).hexdigest(),
        "candidate_sha256": hashlib.sha256(canonical_json(candidate)).hexdigest(),
        "changes": changes,
    }
    signature = hmac.new(signing_key, canonical_json(payload), hashlib.sha256).hexdigest()
    return {"payload": payload, "hmac_sha256": signature}


def verify_signed_diff(bundle: dict, signing_key: bytes) -> bool:
    expected = hmac.new(
        signing_key, canonical_json(bundle["payload"]), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, bundle["hmac_sha256"])


def main() -> None:
    snap = run_snapshot()
    bundle = build_signed_diff(snap, snap, signing_key=b"local-ci-demo-key")
    print(json.dumps(bundle, indent=2))


if __name__ == "__main__":
    main()
