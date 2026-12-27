from scripts.cbf_sim import SimConfig
from scripts.proof_transition_gate import verify_transition_certificate


def test_proof_transition_gate_accepts_safe_and_rejects_boundary_breach():
    cfg = SimConfig()

    safe = verify_transition_certificate(
        {"step": 0, "state": [0.0, 0.02], "velocity": [0.4, 0.0], "dt": cfg.dt},
        cfg=cfg,
    )
    assert safe["passed"] is True
    assert safe["check_ms"] < 20.0

    unsafe = verify_transition_certificate(
        {"step": 25, "state": [0.33, 0.0], "velocity": [0.6, 0.0], "dt": cfg.dt},
        cfg=cfg,
    )
    assert unsafe["passed"] is False
