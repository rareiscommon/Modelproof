"""Lightweight proof-carrying checker for discrete-to-continuous hybrid task transitions."""

from __future__ import annotations

import hashlib
import json
import time

from scripts.cbf_sim import SimConfig, barrier_value, cbf_filter, clamp_norm


def canonical_bytes(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_transition_certificate(cert: dict, cfg: SimConfig = SimConfig()) -> dict:
    t0 = time.perf_counter()
    x0, y0 = float(cert["state"][0]), float(cert["state"][1])
    ux, uy = clamp_norm(float(cert["velocity"][0]), float(cert["velocity"][1]), cfg.max_speed)
    dt = float(cert.get("dt", cfg.dt))

    h0 = barrier_value(x0, y0, cfg)
    x1 = x0 + ux * dt
    y1 = y0 + uy * dt
    h1 = barrier_value(x1, y1, cfg)

    cbf_lhs = h1 - h0
    cbf_rhs = -cfg.alpha * h0 * dt
    passed = h0 >= 0.0 and h1 >= 0.0 and cbf_lhs >= cbf_rhs
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    digest = hashlib.sha256(
        canonical_bytes(
            {
                "step": cert.get("step", 0),
                "state": [round(x0, 6), round(y0, 6)],
                "velocity": [round(ux, 6), round(uy, 6)],
                "h0": round(h0, 6),
                "h1": round(h1, 6),
                "passed": passed,
            }
        )
    ).hexdigest()
    return {
        "passed": passed,
        "h0": round(h0, 6),
        "h1": round(h1, 6),
        "check_ms": round(elapsed_ms, 4),
        "certificate_sha256": digest,
    }


def main() -> None:
    cfg = SimConfig()
    x, y = cfg.start
    accepted = 0
    max_ms = 0.0
    for step in range(cfg.steps):
        u_nom = clamp_norm(
            cfg.k_goal * (cfg.goal[0] - x),
            cfg.k_goal * (cfg.goal[1] - y),
            cfg.max_speed,
        )
        (ux, uy), _ = cbf_filter(x, y, u_nom, cfg)
        ux, uy = clamp_norm(ux, uy, cfg.max_speed)
        res = verify_transition_certificate(
            {"step": step, "state": [x, y], "velocity": [ux, uy], "dt": cfg.dt},
            cfg=cfg,
        )
        accepted += int(res["passed"])
        max_ms = max(max_ms, res["check_ms"])
        x += ux * cfg.dt
        y += uy * cfg.dt

    print(
        json.dumps(
            {
                "steps": cfg.steps,
                "accepted": accepted,
                "accept_rate": round(accepted / cfg.steps, 4),
                "max_check_ms": round(max_ms, 4),
                "kill_signal_triggered": (accepted / cfg.steps) < 0.30 or max_ms > 20.0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
