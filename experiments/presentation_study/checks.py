"""Scientific checks required before the declared experiment matrix."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import time

import numpy as np

from author_engine import (AuthorConventionExperiment, AuthorConvention,
                           ExperimentOptions, synthetic_source_demands)
from study import (StudyConfig, PhysicalStudy, SalesOnly, demand_path, support,
                   exact_dp, best_constant, configurations)


def run_checks():
    results = []
    def record(name):
        results.append(dict(check=name, passed=True))
        print("PASS", name, flush=True)

    # Exact finite-state optimization checked against a separate exhaustive tree.
    atoms = np.array([[0, 2], [1, 3]])
    days, cap = 3, 4
    pi, value = exact_dp(atoms, days, cap)
    @lru_cache(None)
    def optimal(t, x):
        if t == days:
            return 0.
        return min(sum((abs(y-int(d))/10 + optimal(t+1, max(y-int(d), 0)))
                       for d in atoms[t % len(atoms)])/len(atoms[0])
                   for y in range(x, cap+1))
    @lru_cache(None)
    def policy_value(t, x):
        if t == days:
            return 0.
        y = int(pi[t, x])
        return sum(abs(y-int(d))/10 + policy_value(t+1, max(y-int(d), 0))
                   for d in atoms[t % len(atoms)])/len(atoms[0])
    assert abs(value-optimal(0, 0)) < 1e-12
    for t in range(days):
        for x in range(cap+1):
            assert abs(policy_value(t, x)-optimal(t, x)) < 1e-12
    record("DP agrees with exhaustive decision tree for every small state")

    for amplitude in (0., .5, 1.):
        np.testing.assert_allclose(support("balanced", amplitude).mean()/10, 6.)
    d = demand_path(10000)
    np.testing.assert_array_equal(d, synthetic_source_demands(10000)[:5000])
    target, cost = best_constant(np.array([[20, 20], [20, 20]]), 30)
    assert target == 20 and cost == 0
    record("Source demand identity, balanced cyclic means, and deterministic benchmark")

    try:
        SalesOnly([1., 2.])[2]
        raise RuntimeError("Unavailable observation did not fail")
    except AssertionError:
        pass
    record("Learning interface rejects future/unobserved days")

    # Test every declared configuration on a pilot seed, never on report seeds.
    for config in configurations():
        pilot = StudyConfig(**{**config.__dict__, "days": 600})
        d = demand_path(10000, pilot.days, pilot.model, pilot.amplitude)
        full = PhysicalStudy(pilot, d, sales_only=False, fast=False).run()
        guarded = PhysicalStudy(pilot, d, sales_only=True, fast=True).run()
        for col in ("target", "recorded_cost", "code_inventory_after"):
            np.testing.assert_array_equal(full["trace"][col], guarded["trace"][col])
        for key in ("Q", "V"):
            for w in full[key]:
                np.testing.assert_array_equal(full[key][w], guarded[key][w])
        assert full["A"] == guarded["A"] and full["live"] == guarded["live"]
        record(f"{config.name}: physical feasibility and exact full-demand/sales-only/fast state parity")

    # Future changes must not change a prefix of decisions.
    cfg = StudyConfig("future_test", days=800)
    a = demand_path(10001, 800)
    b = a.copy(); b[700:] = 14.
    ra, rb = PhysicalStudy(cfg, a).run(), PhysicalStudy(cfg, b).run()
    np.testing.assert_array_equal(ra["trace"].target[:700], rb["trace"].target[:700])
    record("Changing future demand leaves preceding decisions unchanged")

    # Full-horizon parity against the inherited, unoptimized physical profile.
    d = synthetic_source_demands(10002)
    options = ExperimentOptions(phasewait_inventory_correct=True, phasewait_no_order=True)
    spec = AuthorConvention("synthetic", 5, 5000, 15, .1, 0, 1.)
    inherited = AuthorConventionExperiment(spec, d, snapshots=False, options=options)
    inherited.live = [0]
    original = inherited.run()
    fast = PhysicalStudy(StudyConfig("long_pilot",fixed_arm=0), d[:5000]).run()
    for col in ("target", "recorded_cost", "code_inventory_after"):
        np.testing.assert_array_equal(original["trace"][col][:4999], fast["trace"][col][:4999])
    record("Single-copy decisions preserve inherited updates before the terminal intervention")
    cfg = StudyConfig("complete_episode_test", declared_period=1, days=800)
    one = PhysicalStudy(cfg,demand_path(10002,800)).run()
    assert one["metrics"]["update_calls"] <= 800
    assert one["metrics"]["terminal_completion_days"] == 0
    record("H=1 stops at T and cannot count empty episodes as new learning")
    cfg = StudyConfig("hidden_demand_test",days=800)
    hidden_a = np.full(800,20.)
    hidden_b = 20.+np.random.RandomState(10003).randint(0,21,size=800)
    a,b = PhysicalStudy(cfg,hidden_a).run(),PhysicalStudy(cfg,hidden_b).run()
    np.testing.assert_array_equal(a["trace"].target,b["trace"].target)
    assert a["history"] == b["history"] and a["A"] == b["A"] and a["live"] == b["live"]
    for key in ("Q","V"):
        for w in a[key]:
            np.testing.assert_array_equal(a[key][w],b[key][w])
    record("Hidden lost demand cannot change Meta arm statistics, Q/V, candidate sets or decisions")
    return results


if __name__ == "__main__":
    started = time.perf_counter()
    result = run_checks()
    path = Path(__file__).with_name("checks_result.json")
    path.write_text(json.dumps(dict(passed=True, checks=result, seconds=time.perf_counter()-started), indent=2))
