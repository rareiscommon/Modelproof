"""Minimal 2D planar robot Control Barrier Function (CBF) shield simulation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class SimConfig:
    start: tuple[float, float] = (0.0, 0.02)
    goal: tuple[float, float] = (1.0, 0.0)
    obstacle: tuple[float, float] = (0.5, 0.0)
    safe_radius: float = 0.18
    k_goal: float = 1.6
    alpha: float = 4.0
    max_speed: float = 0.6
    dt: float = 0.02
    steps: int = 180


def clamp_norm(vx: float, vy: float, limit: float) -> tuple[float, float]:
    speed = math.hypot(vx, vy)
    if speed <= limit or speed == 0.0:
        return vx, vy
    scale = limit / speed
    return vx * scale, vy * scale


def barrier_value(x: float, y: float, cfg: SimConfig) -> float:
    dx = x - cfg.obstacle[0]
    dy = y - cfg.obstacle[1]
    return dx * dx + dy * dy - cfg.safe_radius * cfg.safe_radius


def cbf_filter(
    x: float, y: float, u_nom: tuple[float, float], cfg: SimConfig
) -> tuple[tuple[float, float], bool]:
    """Project u_nom onto the half-space 2*(x - c)^T u + alpha * h(x) >= 0."""
    gx = 2.0 * (x - cfg.obstacle[0])
    gy = 2.0 * (y - cfg.obstacle[1])
    h = barrier_value(x, y, cfg)
    rhs = -cfg.alpha * h
    lhs = gx * u_nom[0] + gy * u_nom[1]
    if lhs >= rhs:
        return u_nom, False
    grad_norm_sq = gx * gx + gy * gy
    if grad_norm_sq == 0.0:
        return u_nom, True
    lam = (rhs - lhs) / grad_norm_sq
    return (u_nom[0] + lam * gx, u_nom[1] + lam * gy), True


def rollout(cfg: SimConfig, shielded: bool) -> dict:
    x, y = cfg.start
    min_h = float("inf")
    interventions = 0
    events: list[dict] = []

    for step in range(cfg.steps):
        u_nom = clamp_norm(
            cfg.k_goal * (cfg.goal[0] - x),
            cfg.k_goal * (cfg.goal[1] - y),
            cfg.max_speed,
        )
        if shielded:
            (ux, uy), intervened = cbf_filter(x, y, u_nom, cfg)
            if intervened:
                interventions += 1
        else:
            ux, uy = u_nom
            intervened = False

        ux, uy = clamp_norm(ux, uy, cfg.max_speed)
        x += ux * cfg.dt
        y += uy * cfg.dt
        h = barrier_value(x, y, cfg)
        min_h = min(min_h, h)

        if h < 0.0 and len(events) < 3:
            events.append(
                {
                    "step": step,
                    "decision": "block",
                    "violation_code": "HUMAN_ZONE",
                    "h_value": round(h, 5),
                    "reason": f"End-effector entered exclusion zone (h={h:.4f} < 0).",
                }
            )
        elif intervened and len(events) < 3:
            events.append(
                {
                    "step": step,
                    "decision": "allow",
                    "violation_code": None,
                    "h_value": round(h, 5),
                    "reason": "CBF shield projected nominal velocity onto safe boundary.",
                }
            )

    goal_err = math.hypot(cfg.goal[0] - x, cfg.goal[1] - y)
    return {
        "mode": "cbf_shielded" if shielded else "unshielded_nominal",
        "min_h": round(min_h, 5),
        "safe_throughout": min_h >= 0.0,
        "interventions": interventions,
        "final_goal_error_m": round(goal_err, 4),
        "sample_events": events,
    }


def main() -> None:
    cfg = SimConfig()
    summary = {
        "unshielded": rollout(cfg, shielded=False),
        "shielded": rollout(cfg, shielded=True),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
