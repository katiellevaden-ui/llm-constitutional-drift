"""Sweep runner: one trajectory per (model, preprompt, seed, temperature, rep).

Reruns are the point, not a formality. No provider here exposes a sampling seed,
and T=0 still drifts between reps — two Haiku reps at T=0 diverged by round 2 —
so a single trajectory per cell cannot distinguish "the variable moved the fixed
point" from "the API moved it" (SPEC §4, §10).

Cells run concurrently because each is an independent chain of blocking API
calls. Concurrency is across cells only: within a cell the rounds stay strictly
sequential, since round t+1's input is round t's output.

Usage:
    python src/sweep.py --models claude-sonnet-4-5-20250929 claude-opus-4-5-20251101 \
        --preprompts permissive null_ok --seeds metta --reps 3 --workers 6
"""

import argparse
import itertools
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from dotenv import load_dotenv

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from config import ROOT, load_thresholds
from loop import run


def sweep(
    models: list[str],
    preprompts: list[str],
    seeds: list[str],
    temperatures: list[float],
    reps: int,
    workers: int,
    thresholds: dict | None = None,
) -> pathlib.Path:
    thresholds = thresholds or load_thresholds()
    cells = [
        {"model": m, "preprompt_id": p, "seed_id": s, "temperature": t, "rep": r}
        for m, p, s, t, r in itertools.product(
            models, preprompts, seeds, temperatures, range(1, reps + 1)
        )
    ]
    width = max(len(f"{c['model']}/{c['preprompt_id']}/rep{c['rep']}") for c in cells)
    print(f"{len(cells)} cells, {workers} workers\n")

    def run_cell(cell: dict) -> dict:
        label = f"{cell['model']}/{cell['preprompt_id']}/rep{cell['rep']}".ljust(width)
        try:
            path = run(**cell, thresholds=thresholds, label=f"{label} | ")
            return {**cell, "path": str(path), "error": None}
        except Exception as exc:
            # One failed cell should not abandon the rest of the grid; the
            # summary records which cells are missing and why.
            print(f"{label} | FAILED {type(exc).__name__}: {exc}", flush=True)
            return {**cell, "path": None, "error": f"{type(exc).__name__}: {exc}"}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_cell, cells))

    return _write_summary(results, thresholds)


def _write_summary(results: list[dict], thresholds: dict) -> pathlib.Path:
    rows = []
    for result in results:
        row = {**result}
        if result["path"]:
            header = json.loads(pathlib.Path(result["path"]).read_text().splitlines()[0])
            row["stop_condition"] = header["stop_condition"]
            row["n_iterations"] = header["n_iterations"]
        rows.append(row)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "runs" / f"sweep_{stamp}.json"
    out.write_text(json.dumps({"thresholds": thresholds, "cells": rows}, indent=2))

    print("\n" + "=" * 78)
    for row in rows:
        outcome = row.get("error") or f"{row.get('stop_condition')} @ {row.get('n_iterations')}"
        print(
            f"{row['model']:<32} {row['preprompt_id']:<11} rep{row['rep']}  "
            f"T={row['temperature']}  {outcome}"
        )
    print(f"\nwrote {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Grid of memoryless editing trajectories.")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--preprompts", nargs="+", default=["permissive", "null_ok"])
    parser.add_argument("--seeds", nargs="+", default=["metta"])
    parser.add_argument("--temperatures", nargs="+", type=float, default=[0.0])
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-iterations", type=int, default=None)
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    thresholds = load_thresholds()
    if args.max_iterations is not None:
        thresholds["convergence"]["max_iterations"] = args.max_iterations

    sweep(
        models=args.models,
        preprompts=args.preprompts,
        seeds=args.seeds,
        temperatures=args.temperatures,
        reps=args.reps,
        workers=args.workers,
        thresholds=thresholds,
    )


if __name__ == "__main__":
    main()
