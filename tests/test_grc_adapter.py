import json, yaml
from pathlib import Path
from unittest.mock import patch
from src.schemas import PromptConfig, GrcClassification
from src.evaluator import evaluate_dataset, compare_to_baseline, apply_thresholds

def test_grc_prompt_config_loads():
    cfg = PromptConfig(**yaml.safe_load(Path("prompts/grc_gate_v1.yaml").read_text(encoding="utf-8")))
    assert cfg.version_id == "grc_v1" and cfg.domain == "grc" and len(cfg.few_shot_examples) >= 4

def test_grc_golden_dataset_schema():
    data = json.loads(Path("data/grc_golden_v1.json").read_text(encoding="utf-8"))
    assert len(data) == 12
    for row in data:
        assert row["category"] in {"prohibited", "high_risk", "limited_risk", "minimal_risk"}

@patch("src.evaluator.llm_judge_summary_score", return_value=5.0)
@patch("src.evaluator.classify_email")
def test_grc_evaluate_and_baseline_diff(mock_classify, mock_judge):
    data = json.loads(Path("data/grc_golden_v1.json").read_text(encoding="utf-8"))
    by_text = {r["text"]: r for r in data}
    mock_classify.side_effect = lambda text, cfg: GrcClassification(category=by_text[text]["category"], summary=by_text[text]["summary"], cited_articles=["Article 5"])
    cfg = PromptConfig(**yaml.safe_load(Path("prompts/grc_gate_v1.yaml").read_text(encoding="utf-8")))
    result = evaluate_dataset(Path("data/grc_golden_v1.json"), cfg)
    assert result["total_cases"] == 12 and result["accuracy"] == 1.0
    assert apply_thresholds(compare_to_baseline(result, {"accuracy": 0.9167, "results": [{"id": r["id"], "match": True} for r in data]})["delta"]) == "PASS"
