from copy import deepcopy

from scripts.sign_machinery_diff import (
    build_signed_diff,
    run_snapshot,
    verify_signed_diff,
)


def test_machinery_diff_detects_safety_flip_and_tampering():
    baseline = run_snapshot()
    key = b"test-signing-key-2027"

    identical = build_signed_diff(baseline, baseline, key, release_tag="v0.1.0")
    assert identical["payload"]["substantial_modification"] is False
    assert identical["payload"]["changed_count"] == 0
    assert verify_signed_diff(identical, key) is True

    mutated = deepcopy(baseline)
    mutated[1]["decision"] = "allow"
    mutated[1]["violation_code"] = None
    flagged = build_signed_diff(baseline, mutated, key, release_tag="v0.1.1")
    assert flagged["payload"]["substantial_modification"] is True
    assert flagged["payload"]["changed_count"] == 1
    assert flagged["payload"]["changes"][0]["id"] == mutated[1]["id"]
    assert verify_signed_diff(flagged, key) is True

    flagged["payload"]["substantial_modification"] = False
    assert verify_signed_diff(flagged, key) is False
