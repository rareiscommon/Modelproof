"""Multi-judge consensus scoring and variance reduction (ported from Arbitration Bench)."""
from statistics import mean, median, pvariance
from typing import Sequence


def aggregate_judge_scores(
    scores: Sequence[float],
    spread_threshold: float = 1.5,
) -> dict:
    """Aggregate scores from multiple judges using trimmed mean when spread is high."""
    if not scores:
        raise ValueError("scores must be non-empty")
    vals = [float(s) for s in scores]
    spread = max(vals) - min(vals)
    disagreement = spread >= spread_threshold
    if len(vals) >= 3 and disagreement:
        consensus = mean(sorted(vals)[1:-1])
        method = "trimmed_mean"
    else:
        consensus = median(vals) if disagreement else mean(vals)
        method = "median" if disagreement else "mean"
    single_var = pvariance(vals) if len(vals) > 1 else 0.0
    panel_var = single_var / len(vals)
    return {
        "consensus_score": round(consensus, 4),
        "method": method,
        "spread": round(spread, 4),
        "disagreement": disagreement,
        "single_judge_variance": round(single_var, 4),
        "panel_variance": round(panel_var, 4),
    }
