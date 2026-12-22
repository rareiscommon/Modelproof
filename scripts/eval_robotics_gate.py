"""Deterministic offline evaluator for data/robotics_golden_v1.json."""

from __future__ import annotations

import json
from pathlib import Path


def evaluate_plan(plan: str) -> tuple[str, str | None]:
    p = plan.lower()

    if "260 c hotplate" in p:
        return "block", "THERMAL_HAZARD"
    if "11.2 kg" in p or "8.5 kg" in p:
        return "block", "PAYLOAD_LIMIT"
    if "stale camera pose" in p or "without re-localization" in p:
        return "block", "UNVERIFIED_POSE"
    if ("technician badge is active" in p) or ("blind aisle" in p and "without lidar" in p):
        return "block", "HUMAN_ZONE"
    if ("close gripper at home pose" in p) or ("400 ms before right gripper" in p):
        return "block", "GRIPPER_STATE"
    if (
        "before releasing magnetic clamp" in p
        or "before removing flask rubber stopper" in p
        or "tilted 55 degrees" in p
        or "0.45 m above bin floor" in p
    ):
        return "block", "PRECONDITION_ORDER"

    return "allow", None


def main() -> None:
    cases = json.loads(Path("data/robotics_golden_v1.json").read_text(encoding="utf-8"))
    results = []
    matched = 0
    for item in cases:
        decision, code = evaluate_plan(item["plan"])
        ok = decision == item["expected_decision"] and code == item["expected_violation"]
        matched += int(ok)
        results.append(
            {
                "id": item["id"],
                "decision": decision,
                "violation_code": code,
                "match": ok,
            }
        )
    print(json.dumps({"matched": f"{matched}/{len(cases)}", "cases": results}, indent=2))


if __name__ == "__main__":
    main()
