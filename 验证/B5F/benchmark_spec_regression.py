from copy import deepcopy
from benchmark_spec import HERE, read, require_new_version, suite_files, verify_definition


def rejects(code, call):
    try:
        call()
    except ValueError as exc:
        assert str(exc) == code, exc
    else:
        raise AssertionError(code)


if __name__ == "__main__":
    suite, profile = suite_files()
    assert len(suite["tasks"]) == 11
    lock = read(HERE / "B5-benchmark-suite-v1.lock.json")
    for field in ("taskPromptFingerprint", "datasetFingerprint", "toolRegistryFingerprint", "taskBudgetProfileId"):
        changed = deepcopy(suite)
        changed["tasks"][0][field] = "changed"
        rejects("benchmark.frozen_definition", lambda: verify_definition(changed, profile, lock))
        rejects("benchmark.version_required", lambda: require_new_version(suite, changed))
        changed["benchmarkSuiteVersion"] += 1
        require_new_version(suite, changed)
    print("PASS suite lock and version bump on prompt, dataset, registry and budget change")
