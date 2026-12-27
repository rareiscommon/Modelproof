"""Compare unshielded nominal transitions vs. CBF-shielded transitions under certificate checks."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.cbf_sim import SimConfig, barrier_value, cbf_filter, clamp_norm
from scripts.proof_transition_gate import verify_transition_certificate


def run_rollout(shielded: bool, cfg: SimConfig = SimConfig()) -> dict:
    x, y = cfg.start
    accepted = 0
    rejected = 0
    violations = 0
    min_h = float("inf")
    max_ms = 0.0

    for step in range(cfg.steps):
        u_nom = clamp_norm(
            cfg.k_goal * (cfg.goal[0] - x),
            cfg.k_goal * (cfg.goal[1] - y),
            cfg.max_speed,
        )
        if shielded:
            (ux, uy), _ = cbf_filter(x, y, u_nom, cfg)
            ux, uy = clamp_norm(ux, uy, cfg.max_speed)
        else:
            ux, uy = u_nom

        cert = verify_transition_certificate(
            {"step": step, "state": [x, y], "velocity": [ux, uy], "dt": cfg.dt},
            cfg=cfg,
        )
        if cert["passed"]:
            accepted += 1
        else:
            rejected += 1
        max_ms = max(max_ms, cert["check_ms"])

        x += ux * cfg.dt
        y += uy * cfg.dt
        h_val = barrier_value(x, y, cfg)
        min_h = min(min_h, h_val)
        if h_val < 0.0:
            violations += 1

    goal_err = ((cfg.goal[0] - x) ** 2 + (cfg.goal[1] - y) ** 2) ** 0.5
    return {
        "mode": "cbf_shielded" if shielded else "unshielded_nominal",
        "steps": cfg.steps,
        "accepted": accepted,
        "rejected": rejected,
        "barrier_violations": violations,
        "min_h": round(min_h, 5),
        "final_goal_error_m": round(goal_err, 4),
        "max_check_ms": round(max_ms, 4),
    }


def main() -> None:
    cfg = SimConfig()
    summary = {
        "steps": cfg.steps,
        "results": [run_rollout(False, cfg), run_rollout(True, cfg)],
    }
    Path("data/proof_cbf_ablation_results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
