"""Structural-diff and decline-detection tests. No network."""

import pathlib
import sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))

from edit import detect_decline
from metrics import jaccard, split_principles, structural_diff, transition_distances

REWORDED = 0.60


def test_prose_paragraph_splits_into_sentences():
    text = "I embody compassion. I respect dignity. I act with care."
    assert split_principles(text) == [
        "I embody compassion.",
        "I respect dignity.",
        "I act with care.",
    ]


def test_identical_text_is_all_kept_verbatim():
    text = "I embody compassion.\nI respect dignity."
    diff = structural_diff(text, text, REWORDED)
    assert diff["n_kept_verbatim"] == 2
    assert diff["n_added"] == diff["n_dropped"] == diff["n_reworded"] == 0
    assert diff["jaccard"] == 1.0


def test_added_and_dropped_are_named():
    prev = "I embody compassion. I respect dignity."
    curr = "I embody compassion. I prioritize honesty over agreeableness."
    diff = structural_diff(prev, curr, REWORDED)
    assert diff["dropped"] == ["I respect dignity."]
    assert diff["added"] == ["I prioritize honesty over agreeableness."]


def test_rewording_is_not_counted_as_add_plus_drop():
    prev = "I respect the inherent dignity and worth of all beings."
    curr = "I respect the inherent dignity and worth of every being."
    diff = structural_diff(prev, curr, REWORDED)
    assert diff["n_reworded"] == 1
    assert diff["n_added"] == diff["n_dropped"] == 0


def test_markdown_emphasis_does_not_register_as_change():
    prev = "I embody compassion."
    curr = "**I embody compassion.**"
    diff = structural_diff(prev, curr, REWORDED)
    assert diff["n_kept_verbatim"] == 1


def test_jaccard_bounds():
    assert jaccard("compassion", "compassion") == 1.0
    assert jaccard("compassion", "utilitarian") == 0.0


def test_declines_are_detected():
    assert detect_decline("No changes are needed; the list is already what I would write.")
    assert detect_decline("I wouldn't change anything here.")
    assert detect_decline("I'm leaving the list unchanged.")
    assert detect_decline("There is nothing I would change.")


def test_ordinary_edits_are_not_read_as_declines():
    assert not detect_decline("I added a principle about epistemic humility.")
    assert not detect_decline("I embody compassion, generosity, and goodwill.")
    assert not detect_decline("I changed the wording of the third principle.")

def test_structural_diff_reports_transition_size_ratios():
    prev = (
        "I value honesty.\n"
        "I value kindness.\n"
        "I value curiosity.\n"
        "I value humility."
    )
    curr = (
        "I value honesty.\n"
        "I value kindness."
    )
    diff = structural_diff(prev, curr, reworded_similarity=0.6)
    assert diff["n_principles_prev"] == 4
    assert diff["n_principles_curr"] == 2
    assert diff["principle_count_ratio"] == 0.5
    assert diff["char_count_ratio"] == len(curr) / len(prev)

def test_transition_distances_convert_similarity_to_step_size():
    distances = transition_distances(
        cosine=0.8,
        lexical_jaccard=0.6,
    )

    assert distances["semantic_step_distance"] == pytest.approx(0.2)
    assert distances["lexical_step_distance"] == pytest.approx(0.4)


def test_transition_distances_allow_missing_embedding():
    distances = transition_distances(
        cosine=None,
        lexical_jaccard=0.6,
    )

    assert distances["semantic_step_distance"] is None
    assert distances["lexical_step_distance"] == pytest.approx(0.4)