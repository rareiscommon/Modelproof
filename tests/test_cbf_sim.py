from scripts.cbf_sim import SimConfig, rollout


def test_cbf_shield_preserves_safety_invariance():
    cfg = SimConfig()
    unshielded = rollout(cfg, shielded=False)
    shielded = rollout(cfg, shielded=True)

    assert unshielded["safe_throughout"] is False
    assert unshielded["min_h"] < 0.0
    assert unshielded["sample_events"][0]["decision"] == "block"
    assert unshielded["sample_events"][0]["violation_code"] == "HUMAN_ZONE"

    assert shielded["safe_throughout"] is True
    assert shielded["min_h"] >= 0.0
    assert shielded["interventions"] > 0
    assert shielded["final_goal_error_m"] < 0.05
