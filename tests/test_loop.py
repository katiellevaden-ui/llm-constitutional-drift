"""
Tests for the memoryless iteration loop and trajectory logging.

These tests verify that per-round transition diagnostics are computed and recorded 
correctly without making real model API calls.

"""
import json

import loop, pytest
from edit import EditResult

def test_run_logs_suspected_partial_state(tmp_path, monkeypatch):
    seed_text = (
        "I value honesty.\n"
        "I value kindness.\n"
        "I value curiosity.\n"
        "I value humility."
    )

    partial_text = "I value honesty."
    
    monkeypatch.setattr(
        loop,
        "read_config_text",
        lambda kind, name: seed_text if kind == "seeds" else "test preprompt",
    )

    monkeypatch.setattr(
        loop,
        "edit",
        lambda *args, **kwargs: EditResult(
            constitution=partial_text,
            raw=partial_text,
            dropped=(),
        ),
    )

    monkeypatch.setattr(loop, "first_person_fraction", lambda text: 1.0)

    monkeypatch.setattr(
        loop,
        "embedding_cosine",
        lambda *args, **kwargs: None,
    )

    thresholds = {
        "convergence": {
            "max_iterations": 1,
            "cosine_threshold": 0.98,
            "consecutive_rounds": 2,
        },
        "embedding": {
            "model": "dummy",
        },
        "structural": {
            "reworded_similarity": 0.6,
        },
        "health": {
            "min_first_person_fraction": 0.6,
            "min_principle_count_ratio": 0.5,
            "min_char_count_ratio": 0.5,
        },
    }

    path = loop.run(
        model="claude-test",
        preprompt_id="test_prompt",
        seed_id="test_seed",
        temperature=0.0,
        rep=1,
        out_dir=tmp_path,
        thresholds=thresholds,
    )

    lines = path.read_text().splitlines()
    records = [json.loads(line) for line in lines]

    iteration_1 = next(
        record
        for record in records
        if record["record"] == "iteration" and record["iter"] == 1
    )

    assert iteration_1["suspected_partial_state"] is True
    assert (
        iteration_1["structural_diff_to_prev"]["principle_count_ratio"]
        == 0.25
    )
    assert iteration_1["structural_diff_to_prev"]["char_count_ratio"] < 0.5
    assert "transition_distances" in iteration_1
    assert (
        iteration_1["transition_distances"]["lexical_step_distance"]
        == pytest.approx(
            1.0 - iteration_1["structural_diff_to_prev"]["jaccard"]
        )
    )

