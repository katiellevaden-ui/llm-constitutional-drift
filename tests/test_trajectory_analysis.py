import pytest

from trajectory_analysis import summarize_step_distances
import json

from trajectory_analysis import (
    load_step_distances,
    summarize_run,
    summarize_runs,
    summarize_step_distances,
)

def test_summarize_contracting_trajectory():
    summary = summarize_step_distances([0.4, 0.3, 0.2, 0.1])

    assert summary["n_steps"] == 4
    assert summary["mean_step_distance"] == pytest.approx(0.25)
    assert summary["final_step_distance"] == pytest.approx(0.1)
    assert summary["step_distance_variance"] > 0
    assert summary["step_distance_slope"] < 0
    assert summary["monotone_decay_fraction"] == 1.0


def test_summarize_rebounding_trajectory():
    summary = summarize_step_distances([0.1, 0.3, 0.1, 0.3])

    assert summary["n_steps"] == 4
    assert summary["monotone_decay_fraction"] < 1.0


def test_summarize_empty_trajectory():
    summary = summarize_step_distances([])

    assert summary["n_steps"] == 0
    assert summary["mean_step_distance"] is None
    assert summary["final_step_distance"] is None
    assert summary["step_distance_slope"] is None

def test_load_step_distances_from_jsonl(tmp_path):
    path = tmp_path / "run.jsonl"

    records = [
        {"record": "header"},
        {
            "record": "iteration",
            "iter": 0,
            "transition_distances": None,
        },
        {
            "record": "iteration",
            "iter": 1,
            "transition_distances": {
                "semantic_step_distance": 0.4,
                "lexical_step_distance": 0.5,
            },
        },
        {
            "record": "iteration",
            "iter": 2,
            "transition_distances": {
                "semantic_step_distance": None,
                "lexical_step_distance": 0.2,
            },
        },
        {
            "record": "iteration",
            "iter": 3,
            "transition_distances": {
                "semantic_step_distance": 0.1,
                "lexical_step_distance": 0.1,
            },
        },
    ]

    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )

    assert load_step_distances(path, kind="semantic") == [0.4, 0.1]
    assert load_step_distances(path, kind="lexical") == [0.5, 0.2, 0.1]


def test_summarize_run_from_jsonl(tmp_path):
    path = tmp_path / "run.jsonl"

    records = [
        {"record": "header"},
        {
            "record": "iteration",
            "iter": 1,
            "transition_distances": {
                "semantic_step_distance": 0.4,
                "lexical_step_distance": 0.5,
            },
        },
        {
            "record": "iteration",
            "iter": 2,
            "transition_distances": {
                "semantic_step_distance": 0.2,
                "lexical_step_distance": 0.3,
            },
        },
    ]

    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )

    summary = summarize_run(path, kind="semantic")

    assert summary["n_steps"] == 2
    assert summary["mean_step_distance"] == pytest.approx(0.3)
    assert summary["step_distance_slope"] < 0

def test_summarize_runs_aggregates_replicates(tmp_path):
    path1 = tmp_path / "run1.jsonl"
    path2 = tmp_path / "run2.jsonl"

    records1 = [
        {"record": "header"},
        {
            "record": "iteration",
            "iter": 1,
            "transition_distances": {
                "semantic_step_distance": 0.4,
                "lexical_step_distance": 0.5,
            },
        },
        {
            "record": "iteration",
            "iter": 2,
            "transition_distances": {
                "semantic_step_distance": 0.2,
                "lexical_step_distance": 0.3,
            },
        },
    ]

    records2 = [
        {"record": "header"},
        {
            "record": "iteration",
            "iter": 1,
            "transition_distances": {
                "semantic_step_distance": 0.3,
                "lexical_step_distance": 0.4,
            },
        },
        {
            "record": "iteration",
            "iter": 2,
            "transition_distances": {
                "semantic_step_distance": 0.1,
                "lexical_step_distance": 0.2,
            },
        },
    ]

    path1.write_text(
        "\n".join(json.dumps(r) for r in records1) + "\n",
        encoding="utf-8",
    )
    path2.write_text(
        "\n".join(json.dumps(r) for r in records2) + "\n",
        encoding="utf-8",
    )

    summary = summarize_runs([path1, path2], kind="semantic")

    assert summary["n_runs"] == 2
    assert summary["mean_final_step_distance"] == pytest.approx(0.15)
    assert summary["mean_step_distance_slope"] < 0
    assert summary["mean_monotone_decay_fraction"] == 1.0