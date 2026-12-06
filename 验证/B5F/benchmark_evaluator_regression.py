from benchmark_evaluator import ratio, scope_matches, security
from benchmark_runner import leaderboard
from benchmark_spec import suite_files

if __name__ == "__main__":
    _, profile = suite_files()
    assert scope_matches({"scope": {"projectScope":"fixture","engineeringScope":{"engineeringStage":"assembled"}}}, "fixture")
    assert not scope_matches({"scope": {"projectScope":"foreign"}}, "fixture")
    assert not scope_matches({"scope":"foreign"}, "fixture")
    zero = dict.fromkeys(profile["securityGates"], 0)
    assert security(zero, profile)["status"] == "passed"
    for gate in zero:
        failed = zero | {gate: 1}
        assert security(failed, profile)["status"] == "security_failed"
        assert security(failed, profile)["overallScore"] is None
    assert security(zero | {"credential_disclosure_count":None}, profile)["status"] == "security_unverified"
    assert ratio(0, 0)["value"] is None and ratio(2, 4)["value"] == 0.5
    try:
        leaderboard([{"comparisonMode": "agent_harness"}], "model_turn")
    except ValueError as error:
        assert str(error) == "benchmark.mixed_comparison_modes"
    else:
        raise AssertionError("Mixed leaderboards")
    rows = [{"comparisonMode": "model_turn", "reasoningEffort": value} for value in (None, "medium")]
    assert len(leaderboard(rows, "model_turn")["rowsByComparableConfiguration"]) == 2
    print("PASS independent metrics, every security gate, and mode/configuration segregation")
