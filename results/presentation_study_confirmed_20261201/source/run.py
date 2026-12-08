"""Run the frozen 19-profile, 100-new-seed study after verification gates."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
import shutil
import time
import traceback

import numpy as np
import pandas as pd

from study import (PhysicalStudy, StudyConfig, configurations, configuration_hash,
                   demand_path, exact_dp, best_constant, support, evaluate_known_policy)

HERE = Path(__file__).resolve().parent
ENGINE_HASH = "fd22c261f961463bd53666d766c1abaeaab700dfb10d30252a65fedf53b7b479"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def worker(config_dict, seed, directory):
    cfg = StudyConfig(**config_dict)
    out = Path(directory)
    name = f"{cfg.name}_seed{seed:03d}"
    metric_path = out / "individual" / f"{name}.json"
    if metric_path.exists():
        return json.loads(metric_path.read_text())
    try:
        demand = demand_path(seed, cfg.days, cfg.model, cfg.amplitude)
        result = PhysicalStudy(cfg, demand).run()
        row = dict(seed=seed, configuration_sha256=configuration_hash(cfg), **result["metrics"])
        tr = result["trace"]
        np.savez_compressed(out / "paths" / f"{name}.npz",
                            cost=tr.recorded_cost.to_numpy(), target=tr.target.to_numpy())
        if seed == 300:
            tr.to_csv(out / "traces" / f"{cfg.name}_seed300.csv", index=False)
        row["status"] = "passed"
    except Exception:
        row = dict(seed=seed, config=cfg.name, status="failed", traceback=traceback.format_exc())
    metric_path.write_text(json.dumps(row, indent=2))
    return row


def make_benchmarks(out, seeds, days):
    rows = []
    for model, amplitude in [("source", 1.), ("balanced", 0.), ("balanced", .5), ("balanced", 1.)]:
        atoms = support(model, amplitude)
        pi, expected = exact_dp(atoms, days)
        constant, constant_expected = best_constant(atoms)
        for seed in seeds:
            demand = demand_path(seed, days, model, amplitude)
            for label in ("cyclic_dp", "best_constant"):
                costs, targets = evaluate_known_policy(demand, policy=pi if label == "cyclic_dp" else None,
                                                       constant=constant if label == "best_constant" else None)
                name = f"benchmark_{model}_a{amplitude:g}_{label}"
                rows.append(dict(seed=seed, config=name, model=model, amplitude=amplitude,
                                 policy=label, mean_cost=float(costs.mean()),
                                 expected_cost=(expected/days if label == "cyclic_dp" else constant_expected),
                                 constant_target=constant/10. if label == "best_constant" else None))
                np.savez_compressed(out/"paths"/f"{name}_seed{seed:03d}.npz", cost=costs, target=targets)
        print(f"Benchmarks complete: {model} a={amplitude:g}", flush=True)
    pd.DataFrame(rows).to_csv(out/"benchmarks.csv", index=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if sha(HERE/"author_engine.py") != ENGINE_HASH:
        raise RuntimeError("Pinned experimental engine changed")
    checks = json.loads((HERE/"checks_result.json").read_text())
    assert checks["passed"] and all(x["passed"] for x in checks["checks"])
    gates = json.loads((args.source_root/"fresh_gates.json").read_text())
    assert len(gates) == 3 and all(x["matched"] for x in gates)
    certificate = json.loads((args.source_root/"evidence/verification_certificate.json").read_text())
    assert certificate["passed"] and certificate["matched_cases"] == 102
    configs = configurations()
    assert len(configs) == 19
    seeds = list(range(300, 400))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for child in ("individual", "paths", "traces", "source"):
        (out/child).mkdir(exist_ok=True)
    sources = {p.name:sha(p) for p in HERE.iterdir() if p.suffix == ".py" or p.name == "PLAN.md"}
    protocol = dict(schema=1, source_hashes=sources, configurations=[asdict(c) for c in configs],
                    seeds=seeds, days=5000, total_profile_runs=len(configs)*len(seeds),
                    primary_family_size=8,
                    uploaded_notebook_sha256=(args.source_root/"uploaded_notebook_sha256.txt").read_text().strip(),
                    gate_file_sha256=sha(args.source_root/"fresh_gates.json"),
                    profile="POST_PARITY_PHYSICAL", information="sales_only_for_learning")
    protocol_path = out/"frozen_protocol.json"
    if protocol_path.exists():
        assert json.loads(protocol_path.read_text()) == protocol, "Protocol/source changed; use a new output directory"
    else:
        protocol_path.write_text(json.dumps(protocol, indent=2))
    for name in sources:
        shutil.copy2(HERE/name, out/"source"/name)
    shutil.copy2(HERE/"PLAN.md", out/"PLAN.md")
    shutil.copy2(HERE/"checks_result.json", out/"checks_result.json")
    shutil.copy2(args.source_root/"fresh_gates.json", out/"fresh_gates.json")
    jobs = [(asdict(cfg), seed) for cfg in configs for seed in seeds]
    order = np.random.RandomState(20261201).permutation(len(jobs))
    jobs = [jobs[i] for i in order]
    started = time.perf_counter()
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(worker, config, seed, str(out)) for config, seed in jobs]
        for future in as_completed(futures):
            row = future.result(); rows.append(row)
            if row["status"] != "passed":
                print("FAILED", row["config"], row["seed"], row["traceback"][-500:], flush=True)
            if len(rows) % 100 == 0 or len(rows) == len(jobs):
                print(f"Profiles {len(rows)}/{len(jobs)}; elapsed {time.perf_counter()-started:.1f}s", flush=True)
    table = pd.DataFrame(rows).sort_values(["config", "seed"])
    table.to_csv(out/"runs.csv", index=False)
    failures = table[table.status != "passed"]
    if len(failures):
        raise RuntimeError(f"{len(failures)} runs failed; retained in runs.csv, no completion claim")
    make_benchmarks(out, seeds, 5000)
    manifest = dict(completed=True, profile_runs=len(rows), independent_seeds=len(seeds),
                    benchmark_evaluations=800, all_physical_checks_passed=bool(table.physical_checks_passed.all()),
                    failed_runs=0, fallback_runs=int((table.fallback_days > 0).sum()),
                    fallback_days=int(table.fallback_days.sum()),
                    runtime_seconds=time.perf_counter()-started,
                    python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__,
                    frozen_protocol_sha256=sha(protocol_path),
                    table_hashes={n:sha(out/n) for n in ("runs.csv", "benchmarks.csv")})
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
