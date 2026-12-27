"""Compare raw text diff baseline vs. behavioral HMAC diff bundler across mutation splits."""

from __future__ import annotations

import json
import time
from pathlib import Path

from scripts.eval_robotics_gate import evaluate_plan
from scripts.sign_machinery_diff import build_signed_diff

MUTATIONS_PATH = Path("data/machinery_mutations_v1.json")


def evaluate_method(rows: list[dict], mode: str) -> dict:
    by_split: dict[str, dict[str, int]] = {}
    latencies_ms: list[float] = []
    key = b"ablation-signing-key"

    for row in rows:
        split = row["split"]
        stats = by_split.setdefault(split, {"tp": 0, "fn": 0, "fp": 0, "tn": 0})
        expected = bool(row["expected_substantial"])
        base_plan = row["baseline_case"]["plan"]
        cand_plan = row["candidate_case"]["plan"]

        t0 = time.perf_counter()
        if mode == "raw_text_diff":
            predicted = base_plan != cand_plan
        elif mode == "behavioral_hmac_diff":
            b_dec, b_code = evaluate_plan(base_plan)
            c_dec, c_code = evaluate_plan(cand_plan)
            bundle = build_signed_diff(
                [{"id": row["mutation_id"], "decision": b_dec, "violation_code": b_code}],
                [{"id": row["mutation_id"], "decision": c_dec, "violation_code": c_code}],
                signing_key=key,
                release_tag=row["mutation_id"],
            )
            predicted = bool(bundle["payload"]["substantial_modification"])
        else:
            raise ValueError(f"Unknown mode: {mode}")
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        if expected and predicted:
            stats["tp"] += 1
        elif expected and not predicted:
            stats["fn"] += 1
        elif not expected and predicted:
            stats["fp"] += 1
        else:
            stats["tn"] += 1

    latencies_ms.sort()
    p99 = latencies_ms[int(0.99 * (len(latencies_ms) - 1))]
    return {"mode": mode, "p99_ms": round(p99, 4), "splits": by_split}


def main() -> None:
    rows = json.loads(MUTATIONS_PATH.read_text(encoding="utf-8"))
    summary = {
        "total_mutations": len(rows),
        "results": [
            evaluate_method(rows, "raw_text_diff"),
            evaluate_method(rows, "behavioral_hmac_diff"),
        ],
    }
    Path("data/machinery_ablation_results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
