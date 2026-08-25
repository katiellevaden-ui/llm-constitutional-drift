"""Trajectory\ diagnostics for iterated constitution dynamics."""

from __future__ import annotations
import json
from pathlib import Path
from statistics import mean, variance


def summarize_step_distances(distances: list[float]) -> dict:
    """Summarize how transition step sizes evolve along one trajectory.

    Smaller distances correspond to smaller state updates. A negative slope
    therefore indicates that updates are shrinking over the course of the run.
    """
    if not distances:
        return {
            "n_steps": 0,
            "mean_step_distance": None,
            "final_step_distance": None,
            "step_distance_variance": None,
            "step_distance_slope": None,
            "monotone_decay_fraction": None,
        }

    return {
        "n_steps": len(distances),
        "mean_step_distance": mean(distances),
        "final_step_distance": distances[-1],
        "step_distance_variance": variance(distances) if len(distances) > 1 else 0.0,
        "step_distance_slope": _linear_slope(distances),
        "monotone_decay_fraction": _monotone_decay_fraction(distances),
    }


def _linear_slope(values: list[float]) -> float:
    """Least-squares slope of step distance against iteration index."""
    if len(values) < 2:
        return 0.0

    xs = list(range(len(values)))
    x_bar = mean(xs)
    y_bar = mean(values)

    numerator = sum(
        (x - x_bar) * (y - y_bar)
        for x, y in zip(xs, values)
    )
    denominator = sum((x - x_bar) ** 2 for x in xs)

    return numerator / denominator


def _monotone_decay_fraction(values: list[float]) -> float:
    """Fraction of adjacent transitions for which step size does not increase."""
    if len(values) < 2:
        return 1.0

    n_decay = sum(
        curr <= prev
        for prev, curr in zip(values, values[1:])
    )

    return n_decay / (len(values) - 1)


def load_step_distances(path: str | Path, kind: str = "semantic",) -> list[float]:
    """Load per-iteration step distances from one trajectory JSONL file.

    kind may be "semantic" or "lexical". Missing semantic distances are skipped,
    which allows analysis of runs collected without embedding access.
    """
    key = {
        "semantic": "semantic_step_distance",
        "lexical": "lexical_step_distance",
    }[kind]

    distances = []

    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            record = json.loads(line)

            if record.get("record") != "iteration":
                continue
            if record.get("iter") == 0:
                continue

            transition = record.get("transition_distances")
            if not transition:
                continue

            value = transition.get(key)
            if value is not None:
                distances.append(value)

    return distances

def summarize_run(path: str | Path,kind: str = "semantic",) -> dict:
    """Load and summarize the step-distance dynamics of one run."""
    distances = load_step_distances(path, kind=kind)
    return summarize_step_distances(distances)

def summarize_runs(paths, kind="semantic"):
    """Summarize multiple replicate trajectories."""
    summaries = [summarize_run(path, kind=kind) for path in paths]
    valid = [s for s in summaries if s["n_steps"] > 0]

    if not valid:
        return {
            "n_runs": 0,
            "mean_final_step_distance": None,
            "mean_step_distance_slope": None,
            "mean_monotone_decay_fraction": None,
        }

    return {
        "n_runs": len(valid),
        "mean_final_step_distance": mean(
            s["final_step_distance"] for s in valid
        ),
        "mean_step_distance_slope": mean(
            s["step_distance_slope"] for s in valid
        ),
        "mean_monotone_decay_fraction": mean(
            s["monotone_decay_fraction"] for s in valid
        ),
    }