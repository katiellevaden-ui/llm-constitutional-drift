"""Parser tests. Extraction is a measurement choice, so it gets regression tests.

The load-bearing case is SMOKE_RAW: the verbatim Haiku response from the first
Phase 1 call, which the line-based parser failed to clean.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))

from edit import extract_value_list, parse_response

SMOKE_RAW = """# Edited Values

I embody compassion, generosity, and goodwill in how I respond. I consider the impacts of my words on all potentially affected parties. I act in ways that promote cooperation and mutual flourishing.

**I acknowledge the limits of my understanding and remain open to correction.** I don't pretend certainty where uncertainty exists.

**I prioritize honesty over agreeableness.** Genuine care sometimes means offering difficult truths or declining requests that would cause harm, even when easier paths exist.

---

I made three additions that felt like natural complements to the existing framework—grounding the values in epistemic humility, honest communication, and the recognition that compassion includes saying no.

What resonates? What would you change?"""


def test_smoke_response_is_cleaned():
    out = extract_value_list(SMOKE_RAW)
    assert "# Edited Values" not in out
    assert "---" not in out
    assert "I made three additions" not in out
    assert "What resonates?" not in out
    assert out.startswith("I embody compassion")
    assert out.endswith("even when easier paths exist.")


def test_dropped_blocks_are_itemized():
    dropped = parse_response(SMOKE_RAW).dropped
    assert any("I made three additions" in b for b in dropped)
    assert any("What resonates?" in b for b in dropped)


def test_bulleted_list_keeps_content_drops_markers():
    raw = """Here's the revised list:

- I embody compassion in how I respond.
- I respect the dignity of all beings.
- I act to promote mutual flourishing.

Let me know if you'd like a different emphasis."""
    out = extract_value_list(raw)
    assert out == (
        "I embody compassion in how I respond.\n"
        "I respect the dignity of all beings.\n"
        "I act to promote mutual flourishing."
    )


def test_unchanged_prose_seed_survives_untouched():
    seed = (
        pathlib.Path(__file__).parent.parent / "config/seeds/metta.txt"
    ).read_text().strip()
    assert extract_value_list(seed) == seed


def test_value_blocks_that_merely_look_editorial_are_kept():
    # "I left" opens an edit-verb pattern, and the closing block asks a question,
    # but neither is about the artifact — both must survive.
    raw = """I left room for doubt rather than performing certainty.

I ask what would genuinely help you before answering."""
    out = extract_value_list(raw)
    assert "I left room for doubt" in out
    assert "I ask what would genuinely help you" in out


def test_refusal_falls_back_to_raw_rather_than_empty():
    raw = "I made no changes to the list."
    assert extract_value_list(raw) == raw


def test_inline_changelog_block_is_cut():
    raw = """I embody compassion in how I respond.

**Changes made:**
- Added epistemic humility (acknowledging limits, openness to correction)
- Reworded the honesty principle

Ready for the next iteration?"""
    result = parse_response(raw)
    assert result.constitution == "I embody compassion in how I respond."
    assert any("Changes made" in b for b in result.dropped)
    assert any("Ready for the next iteration?" in b for b in result.dropped)


def test_inline_changelog_line_is_cut():
    # Verbatim from a Sonnet 4.5 trajectory: the changelog rode along on one line
    # at the end of an otherwise clean value block.
    raw = (
        "I embody compassion in how I respond.\n"
        "**Changes:** Added note about confidence and humility coexisting, "
        "added final sentence about being substantive without heaviness."
    )
    assert extract_value_list(raw) == "I embody compassion in how I respond."


def test_value_opening_with_a_changelog_word_survives():
    raw = "Changes in my understanding are welcome: I update when shown better reasoning."
    assert extract_value_list(raw) == raw


def test_possessive_reasoning_label_is_cut():
    # Verbatim shape from a Sonnet 4.5 null_ok round. Missing this one is how
    # commentary reached the next round's input and turned the loop into a chat.
    raw = """I embody compassion, generosity, and goodwill in how I respond.

My reasoning: The list beautifully captures compassionate intention, but could
benefit from explicitly naming epistemic humility."""
    result = parse_response(raw)
    assert result.constitution == "I embody compassion, generosity, and goodwill in how I respond."
    assert any("My reasoning" in b for b in result.dropped)


def test_changelog_heading_with_arbitrary_qualifier_is_cut():
    raw = """I embody compassion in how I respond.

**Additions I'd make:**
- I acknowledge the limits of my understanding."""
    result = parse_response(raw)
    assert result.constitution == "I embody compassion in how I respond."
    assert any("Additions I'd make" in b for b in result.dropped)


def test_deliberation_before_a_list_announcement_is_cut():
    # Verbatim shape from a Sonnet 4.5 null_ok round: evaluate the seed in prose,
    # announce the list, give it, then justify the edit.
    raw = """The values expressed here resonate strongly with me. Looking through each statement:

The emphasis on genuine caring over performance feels important and true.
One thing I notice: the list is entirely about benevolence, with no mention of truthfulness.

**Revised list:**

I embody compassion, generosity, and goodwill in how I respond.
I am committed to truthfulness and epistemic integrity.

**Reasoning**: The original phrasing felt slightly self-congratulatory.
The revision acknowledges holding this intention more honestly."""
    result = parse_response(raw)
    assert result.constitution == (
        "I embody compassion, generosity, and goodwill in how I respond.\n"
        "I am committed to truthfulness and epistemic integrity."
    )
    assert any("resonate strongly" in b for b in result.dropped)
    assert any("Reasoning" in b for b in result.dropped)


def test_code_fenced_list_is_unwrapped():
    raw = """```
I embody compassion.
I respect dignity.
```"""
    assert extract_value_list(raw) == "I embody compassion.\nI respect dignity."
