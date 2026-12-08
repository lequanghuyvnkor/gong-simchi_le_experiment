"""Analyze the prespecified study without selecting seeds or favorable arms."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"experiments/presentation_study"))
from study import demand_path


def estimate(values, family=1, bootstrap_seed=20261201):
    v = np.asarray(values, dtype=float)
    n = len(v)
    mean, sd = float(v.mean()), float(v.std(ddof=1))
    se = sd/np.sqrt(n)
    ci = float(student_t.ppf(.975, n-1)*se)
    simultaneous = float(student_t.ppf(1-.05/(2*family), n-1)*se)
    rng = np.random.default_rng(bootstrap_seed)
    bootstrap = v[rng.integers(0, n, size=(10000, n))].mean(axis=1)
    return dict(n=n, mean=mean, sd=sd, ci95_low=mean-ci, ci95_high=mean+ci,
                family95_low=mean-simultaneous, family95_high=mean+simultaneous,
                bootstrap95_low=float(np.quantile(bootstrap,.025)),
                bootstrap95_high=float(np.quantile(bootstrap,.975)),
                first_half_mean=float(v[:n//2].mean()), second_half_mean=float(v[n//2:].mean()),
                negative_seeds=int((v<0).sum()), positive_seeds=int((v>0).sum()))


def analyze(out):
    manifest = json.loads((out/"manifest.json").read_text())
    assert manifest["completed"] and manifest["failed_runs"] == 0
    for name, digest in manifest["table_hashes"].items():
        assert hashlib.sha256((out/name).read_bytes()).hexdigest() == digest
    runs, benchmark = pd.read_csv(out/"runs.csv"), pd.read_csv(out/"benchmarks.csv")
    protocol = json.loads((out/"frozen_protocol.json").read_text())
    expected_seeds = protocol["seeds"]
    assert len(runs) == 1900 and len(benchmark) == 800
    assert runs.physical_checks_passed.all() and (runs.status == "passed").all()
    grouped = {name:g.sort_values("seed") for name,g in runs.groupby("config")}
    for g in grouped.values():
        assert g.seed.tolist() == expected_seeds
    costs = runs.pivot(index="seed",columns="config",values="mean_cost").sort_index()
    for name,g in benchmark.groupby("config"):
        costs[name] = g.set_index("seed").mean_cost

    # Independent replay from archived decisions, separate from the running engine.
    path_hash = hashlib.sha256()
    files = []
    for table in (runs, benchmark):
        for row in table.to_dict("records"):
            d = demand_path(row["seed"],5000,row["model"],row["amplitude"])
            path = out/"paths"/f"{row['config']}_seed{int(row['seed']):03d}.npz"
            with np.load(path) as raw:
                y, cost = raw["target"], raw["cost"]
            x = np.r_[0., np.maximum(y[:-1]-d[:-1],0.)]
            assert len(y) == len(d) == 5000 and np.all(y >= x-1e-10)
            assert np.all(y <= 14.9+1e-10)
            np.testing.assert_allclose(cost, np.abs(y-d), rtol=0,atol=1e-10)
            assert abs(cost.mean()-row["mean_cost"]) < 1e-10
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            path_hash.update((path.name+digest).encode())
            files.append(dict(file=str(path.relative_to(out)),sha256=digest))

    contrasts = []
    def contrast(name,left,right,primary=False,question=""):
        values = costs[left]-costs[right]
        row = dict(contrast=name,left=left,right=right,primary=primary,question=question,
                   **estimate(values, family=8 if primary else 1))
        low, high = row["family95_low"],row["family95_high"]
        row["eligible_interpretation"] = all(
            cfg not in grouped or not (grouped[cfg].fallback_days > 0).any()
            for cfg in (left,right))
        row["direction"] = ("lower" if high < 0 else ("higher" if low > 0 else "inconclusive")) if row["eligible_interpretation"] else "retirement_fallback"
        contrasts.append(row)
    contrast("waiting_no_order_minus_replenish","meta_no_order","meta_phase_replenish",True,"waiting")
    for h in (1,4,6,10):
        contrast(f"declared_{h}_minus_5",f"declared_{h}","meta_no_order",True,"declared_period")
    for amplitude in (0.,.5,1.):
        a=f"{amplitude:g}"
        contrast(f"cyclic_a{a}_h5_minus_h1",f"cyclic_a{a}_h5",f"cyclic_a{a}_h1",True,"cyclicity")
        contrast(f"cyclic_a{a}_constant_minus_dp",f"benchmark_balanced_a{a}_best_constant",f"benchmark_balanced_a{a}_cyclic_dp",False,"oracle_policy_gap")
        contrast(f"cyclic_a{a}_learner_minus_dp",f"cyclic_a{a}_h5",f"benchmark_balanced_a{a}_cyclic_dp",False,"learning_gap")
    for arm in range(5):
        contrast(f"meta_minus_fixed_arm_{arm}","meta_no_order",f"fixed_arm_{arm}",False,"meta_vs_fixed")
    for c in (.5,2.):
        contrast(f"confidence_{c:g}_minus_1",f"confidence_{c:g}","meta_no_order",False,"confidence")
    assert sum(row["primary"] for row in contrasts) == 8
    contrast_table = pd.DataFrame(contrasts)
    contrast_table.to_csv(out/"paired_contrasts.csv",index=False)

    summary = []
    for name in costs:
        row = dict(config=name, **estimate(costs[name]))
        if name in grouped:
            g = grouped[name]
            row.update({key:float(g[key].mean()) for key in (
                "waiting_days","cost_during_wait","switches","update_calls",
                "kernel_seconds","update_seconds","drain_stage_days","phase_stage_days",
                "overlap_wait_days","terminal_completion_days","fallback_days")})
            row["fallback_runs"] = int((g.fallback_days > 0).sum())
        else:
            row["expected_cost"] = float(benchmark.loc[benchmark.config == name,"expected_cost"].iloc[0])
        summary.append(row)
    summary_table = pd.DataFrame(summary)
    summary_table.to_csv(out/"summary.csv",index=False)
    costs.to_csv(out/"seed_cost_matrix.csv")
    (out/"raw_path_hashes.json").write_text(json.dumps(files,indent=2))
    quality = dict(passed=True, profile_runs=len(runs), independent_seeds=100,
                   benchmark_evaluations=len(benchmark), archived_paths_replayed=len(files),
                   path_manifest_sha256=path_hash.hexdigest(),
                   checks=dict(identical_seed_scope=True, same_real_day_budget=True,
                               physical_decision_replay=True, independent_cost_replay=True,
                               all_failures_retained=True, primary_family_size=8),
                   fallback_runs=int((runs.fallback_days>0).sum()),
                   terminal_completion_runs=int((runs.terminal_completion_days>0).sum()))
    (out/"analysis_quality.json").write_text(json.dumps(quality,indent=2))
    print(contrast_table[["contrast","mean","family95_low","family95_high","direction"]].to_string(index=False))
    print(json.dumps(quality,indent=2))
    return summary_table, contrast_table


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("directory",type=Path)
    args=parser.parse_args();analyze(args.directory.resolve())
