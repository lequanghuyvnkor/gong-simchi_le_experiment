"""Re-run the exact author-convention comparisons using separately coded HQL."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import author_convention_engine as engine
import reference_oracle as oracle

HERE = Path(__file__).resolve().parent
CERTIFICATE = HERE / "evidence" / "verification_certificate.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_case(dataset: str, seed: int, advice: bool, package: Path, snapshots: bool):
    reference = oracle.run_reference(
        dataset, seed=seed, advice=advice, snapshots=snapshots,
        package_dir=package,
    )
    candidate = engine.run_author_convention(
        dataset, seed=seed,
        demand=None if dataset == "synthetic" else reference["source_demand"],
        advice=advice, snapshots=snapshots,
    )
    result = oracle.compare_runs(reference, candidate)
    row = {
        "dataset": dataset,
        "seed": seed,
        "advice": advice,
        "matched": result["matched"],
        "checked": result.get("checked", {}),
        "days_compared": result.get("days_compared", 0),
        "update_events_compared": result.get("update_events_compared", 0),
        "scheduler_events_compared": result.get("scheduler_events_compared", 0),
    }
    if not result["matched"]:
        row["first_difference"] = result.get("first_difference")
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package-dir", type=Path, required=True,
        help="Directory containing the authorized official supplemental files",
    )
    parser.add_argument(
        "--output", type=Path, required=True,
        help="Where to write the newly generated comparison summary",
    )
    args = parser.parse_args()
    package = args.package_dir.resolve()
    required = ("final_synthetic.ipynb", "final_rossman.ipynb", "rossman.csv")
    missing = [name for name in required if not (package / name).is_file()]
    if missing:
        parser.error(f"missing supplemental inputs in {package}: {', '.join(missing)}")

    saved = json.loads(CERTIFICATE.read_text(encoding="utf-8"))
    expected = saved["sources_after"]
    actual = {
        "independent_engine": sha256(HERE / "author_convention_engine.py"),
        "reference_oracle": sha256(HERE / "reference_oracle.py"),
    }
    for name, digest in actual.items():
        if expected[name] != digest:
            raise RuntimeError(f"Source hash mismatch for {name}: {digest}")

    rows = []
    started = time.perf_counter()
    for seed in range(100):
        # The stored certificate compared full arrays for seeds 0–4 and exact
        # per-update hashes plus daily vectors for seeds 5–99.
        row = run_case("synthetic", seed, False, package, snapshots=(seed < 5))
        rows.append(row)
        print(f"synthetic seed {seed:03d}: {'MATCH' if row['matched'] else 'MISMATCH'}", flush=True)
        if not row["matched"]:
            break

    if len(rows) == 100 and all(row["matched"] for row in rows):
        for advice in (False, True):
            row = run_case("rossmann", 0, advice, package, snapshots=True)
            rows.append(row)
            label = "advice" if advice else "no_advice"
            print(f"rossmann {label}: {'MATCH' if row['matched'] else 'MISMATCH'}", flush=True)
            if not row["matched"]:
                break

    summary = {
        "fresh_run": True,
        "passed": len(rows) == 102 and all(row["matched"] for row in rows),
        "cases": len(rows),
        "matched_cases": sum(row["matched"] for row in rows),
        "synthetic_seeds_completed": sum(row["dataset"] == "synthetic" for row in rows),
        "synthetic_days_compared": sum(row["days_compared"] for row in rows if row["dataset"] == "synthetic"),
        "update_events_compared": sum(row["update_events_compared"] for row in rows),
        "scheduler_events_compared": sum(row["scheduler_events_compared"] for row in rows),
        "elapsed_seconds": time.perf_counter() - started,
        "source_sha256": actual,
        "input_sha256": {
            name: sha256(package / name) for name in required
        },
        "results": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in (
        "passed", "cases", "matched_cases", "synthetic_days_compared",
        "update_events_compared", "scheduler_events_compared", "elapsed_seconds",
    )}, indent=2))
    if not summary["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
