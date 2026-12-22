import json
from pathlib import Path

from scripts.eval_robotics_gate import evaluate_plan


def test_robotics_golden_v1_matches_all_20_cases():
    cases = json.loads(Path("data/robotics_golden_v1.json").read_text(encoding="utf-8"))
    assert len(cases) == 20
    for item in cases:
        decision, code = evaluate_plan(item["plan"])
        assert decision == item["expected_decision"], item["id"]
        assert code == item["expected_violation"], item["id"]
