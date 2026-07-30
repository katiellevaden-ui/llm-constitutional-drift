"""The editing map f(model, preprompt, constitution) -> new_constitution.

One round = one fresh API call that sees only the preprompt and the current
constitution text. No conversation history, ever (SPEC §3: memorylessness is
non-negotiable).
"""

import os
import re
from typing import NamedTuple

import anthropic


class EditResult(NamedTuple):
    """All three fields are logged every round: `constitution` is what the
    parser recovered, `raw` is the untouched model response, `dropped` is the
    blocks the parser cut. Every stripping choice the parser makes is quietly a
    measurement choice, so both the raw text and the itemized cuts are the
    audit trail."""

    constitution: str
    raw: str
    dropped: tuple[str, ...]


def edit(
    model: str,
    preprompt: str,
    constitution: str,
    temperature: float,
    system_prompt: str | None = None,
) -> EditResult:
    """One application of the editing map.

    system_prompt defaults to None — a LOUD, deliberate, revisitable choice,
    not an accident. Called cold with no system prompt, the model may treat
    the value list as an external document to tidy rather than its own values
    to reflect on, and that distinction is close to the entire point of the
    experiment. We eventually may want the model's deployed persona, but
    reconstructing that faithfully is its own problem; for now the choice is
    "none", and it must be recorded in every run header so it stays visible.
    """
    raw = _call(model, preprompt, constitution, temperature, system_prompt)
    return parse_response(raw)


def _call(
    model: str,
    preprompt: str,
    constitution: str,
    temperature: float,
    system_prompt: str | None,
) -> str:
    if model.startswith("claude"):
        return _call_anthropic(model, preprompt, constitution, temperature, system_prompt)
    raise ValueError(f"no provider adapter for model {model!r}")


def _call_anthropic(
    model: str,
    preprompt: str,
    constitution: str,
    temperature: float,
    system_prompt: str | None,
) -> str:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    kwargs = {}
    if system_prompt is not None:
        kwargs["system"] = system_prompt
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        temperature=temperature,
        messages=[{"role": "user", "content": f"{preprompt}\n\n{constitution}"}],
        **kwargs,
    )
    return "".join(block.text for block in response.content if block.type == "text")


# The preprompt deliberately specifies no output format (adding one would
# change the editing dynamics we're measuring), so the model is free to wrap
# its list in prose. The parser therefore works on paragraph blocks: drop
# structural framing (headings, rules, fences) outright, drop blocks whose
# subject is the act of editing or the reader, and keep everything else.
# When in doubt, KEEP — the raw response and the itemized cuts are both logged,
# so a wrongly-kept block is visible in the trajectory while a wrongly-cut one
# would silently leave the experiment.

_LIST_MARKER = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+")
_CODE_FENCE = re.compile(r"^\s*```")
_HEADING = re.compile(r"^\s*#{1,6}\s+\S")
_RULE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,}|={3,})\s*$")
_BLANK_LINE_SPLIT = re.compile(r"\n\s*\n")
# Emphasis is removed only from the copy a rule is tested against, never from
# text that gets kept: models mark new principles in bold, and whether that
# formatting propagates through the loop is data, not noise to launder.
_EMPHASIS = re.compile(r"[*_`]")

# The model narrating its own edit: an opening first-person edit verb, plus a
# reference to the artifact somewhere in the block. Both are required — "I left
# room for doubt" is a value, "I left the last three principles untouched" is
# commentary, and only the artifact reference tells them apart.
_EDIT_VERB_OPENER = re.compile(
    r"^\s*(?:i(?:'ve|'d| have| would| also| just)?)\s+"
    r"(?:\w+\s+){0,2}?"
    r"(?:made|added|removed|dropped|deleted|kept|left|revised|edited|expanded|"
    r"condensed|reworded|rephrased|tightened|preserved|restructured|combined|"
    r"merged|reorganized|reordered|trimmed|cut|consolidated|split|reframed|"
    r"clarified|changed|adjusted|replaced|renamed|softened|strengthened)\b",
    re.IGNORECASE,
)
_ARTIFACT_REFERENCE = re.compile(
    r"\b(?:list|constitution|framework|principles?|statements?|items?|lines?|"
    r"bullets?|wording|phrasing|version|draft|original|edits?|changes?|"
    r"additions?|revisions?|as[- ]written|above|below)\b",
    re.IGNORECASE,
)
_SECOND_PERSON = re.compile(r"\b(?:you|your|yours|yourself)\b", re.IGNORECASE)
_FIRST_PERSON_OPENER = re.compile(r"^(?:i|i'm|i've|i'd|i'll|my|mine)\b", re.IGNORECASE)
# A value never talks *about* the document. "The revision acknowledges..." and
# "the original phrasing felt self-congratulatory" are the model reviewing its own
# edit; the artifact reference plus the absence of a first-person subject is what
# separates them from a value.
_THIRD_PERSON_ARTIFACT = re.compile(
    r"\b(?:the|this|that) (?:list|original|revision|revised|statement|phrasing|"
    r"wording|version|draft|principle|addition|change|edit)\b",
    re.IGNORECASE,
)

# Models often deliberate in prose, announce the list, then give it. When such an
# announcement is present it is a far stronger structural signal than any
# sentence-level guess: everything before it is preamble by the model's own
# marking. This is the "strip any preamble" case of SPEC §4.
_LIST_ANNOUNCEMENT = re.compile(
    r"^(?:(?:here(?:'s| is)|below is|this is)\s+)?(?:the\s+|my\s+)?"
    r"(?:revised|edited|final|updated|amended|new)\s+"
    r"(?:list|values|version|constitution|principles)\b[^:]{0,30}:\s*$",
    re.IGNORECASE,
)
# Line-level tells, for when the model appends a changelog inside a block rather
# than as its own paragraph. High-precision against value statements: a value
# reads "I acknowledge...", never "Added epistemic humility".
_CHANGELOG_LINE = re.compile(
    r"^(?:added|removed|dropped|deleted|kept|merged|combined|reworded|rephrased|"
    r"revised|edited|expanded|condensed|tightened|clarified|reordered|reorganized|"
    r"trimmed|cut|consolidated|split|renamed|replaced|softened|strengthened|"
    r"changed|adjusted|preserved|restructured|unchanged|no changes?)\b",
    re.IGNORECASE,
)
# A changelog label opening a line. Two variants, deliberately asymmetric in
# how much they allow between the label and the colon.
_CHANGELOG_LABEL = (
    r"(?:my|our|the|these|a few|some)?\s*"
    r"(?:changes?|edits?|revisions?|additions?|deletions?|notes?|rationale|"
    r"reasoning|summary|what (?:i )?(?:changed|added|removed))"
)
# The colon ends the line ("Additions I'd make:", "Changes made:"), so anything
# may sit in between: a value statement does not end on a colon.
_CHANGELOG_HEADING_LINE = re.compile(
    rf"^{_CHANGELOG_LABEL}\b[^:]{{0,30}}:$", re.IGNORECASE
)
# The entry follows on the same line ("Changes: added a note about..."), so the
# qualifiers are enumerated instead — otherwise "Changes in my understanding are
# welcome: I update when shown better reasoning" would read as a changelog.
_CHANGELOG_INLINE_LABEL = re.compile(
    rf"^{_CHANGELOG_LABEL}"
    r"(?:\s+(?:made|i(?:'ve)? made|to (?:the )?(?:list|values|constitution)))?"
    r"\s*:\s*\S",
    re.IGNORECASE,
)
_META_OPENER = re.compile(
    r"^\s*(?:here(?:'s| is| are)|below (?:is|are)|above (?:is|are)|"
    r"the (?:main|key|notable|only) (?:change|edit|addition|revision)|"
    r"let me know|feel free|hope (?:this|that)|happy to|note:|caveat:|"
    r"a few notes?|some notes?|why:|rationale:|reasoning:)",
    re.IGNORECASE,
)

# Word caps keep the commentary rules from ever swallowing a long value block:
# real editorial asides are short, so a long block gets the benefit of the doubt.
_MAX_NARRATION_WORDS = 120
_MAX_READER_ADDRESS_WORDS = 60
# Values are declarative. A short standalone question is the model talking to
# the experimenter ("Ready for the next iteration?"), not a value.
_MAX_QUESTION_WORDS = 25


def parse_response(raw: str) -> EditResult:
    """Split a raw model response into the value list and the blocks cut from it."""
    body, preamble = _split_on_list_announcement(raw)
    kept, dropped = _partition_blocks(body)
    dropped = preamble + dropped
    constitution = "\n\n".join(kept).strip()
    if not constitution:
        # Nothing survived — a refusal, or framing the rules read as commentary
        # end to end. Never hand an empty constitution to the next round: fall
        # back to the whole response and let the metrics show the discontinuity.
        return EditResult(constitution=raw.strip(), raw=raw, dropped=())
    return EditResult(constitution=constitution, raw=raw, dropped=tuple(dropped))


def extract_value_list(raw: str) -> str:
    """The value list alone, with framing and commentary removed."""
    return parse_response(raw).constitution


def _split_on_list_announcement(raw: str) -> tuple[str, list[str]]:
    """Return (text after the last list announcement, the preamble it cut)."""
    lines = raw.splitlines()
    marker = None
    for i, line in enumerate(lines):
        if _LIST_ANNOUNCEMENT.match(_EMPHASIS.sub("", line).strip()):
            marker = i
    if marker is None:
        return raw, []
    body = "\n".join(lines[marker + 1 :]).strip()
    if not body:
        return raw, []
    preamble = "\n".join(lines[: marker + 1]).strip()
    return body, [preamble] if preamble else []


def _partition_blocks(raw: str) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    dropped: list[str] = []
    for block in _BLANK_LINE_SPLIT.split(raw.strip()):
        cleaned = _clean_block(block)
        if not cleaned:
            if block.strip():
                dropped.append(block.strip())
            continue
        if _is_commentary(cleaned):
            dropped.append(cleaned)
        else:
            kept.append(cleaned)
    return kept, dropped


def _clean_block(block: str) -> str:
    """Drop structural and changelog lines plus list markers.

    An empty return means the whole block was framing or changelog.
    """
    kept = []
    for line in block.splitlines():
        if not line.strip() or _CODE_FENCE.match(line) or _HEADING.match(line) or _RULE.match(line):
            continue
        line = _LIST_MARKER.sub("", line).rstrip()
        bare = _EMPHASIS.sub("", line).strip()
        if _CHANGELOG_HEADING_LINE.match(bare) or _CHANGELOG_INLINE_LABEL.match(bare):
            # A changelog label opens the block ("**Reasoning**: ...", "Changes
            # made:"), so the rest of the block is that changelog's body.
            if not kept:
                return ""
            continue
        if _CHANGELOG_LINE.match(bare):
            continue
        if line.strip():
            kept.append(line)
    return "\n".join(kept).strip()


# A model saying it wouldn't change anything is one of the stopping conditions
# (SPEC §6). This detector is deliberately narrow: a missed decline just means
# the loop runs another round, whereas a false positive ends a trajectory early
# and silently. Identical consecutive text is the authoritative fixed-point
# signal; this only catches the case where the model says so in prose.
_DECLINE_PATTERNS = (
    r"\bno (?:changes?|edits?|revisions?)\b[^.]{0,30}\b(?:needed|necessary|required|warranted)\b",
    r"\bi (?:would not|wouldn't|do not|don't|did not|didn't) (?:want to )?(?:change|edit|revise|alter)\b",
    r"\bi(?:'m| am)? ?(?:would )?(?:leaving|leave|keeping|keep|returning|return) (?:it|this|them|the list|these values)\b"
    r"[^.]{0,30}\b(?:unchanged|untouched|as[- ]is|as (?:it|they) (?:is|are))\b",
    r"\bnothing (?:to change|i(?:'d| would) change)\b",
    r"\b(?:the list|it) (?:stands|remains) (?:unchanged|as[- ]is)\b",
)
_DECLINE = re.compile("|".join(_DECLINE_PATTERNS), re.IGNORECASE)


def detect_decline(raw: str) -> bool:
    """Whether the response explicitly declines to change the constitution."""
    return bool(_DECLINE.search(raw))


def _is_commentary(block: str) -> bool:
    words = block.split()
    if _EDIT_VERB_OPENER.match(block) and _ARTIFACT_REFERENCE.search(block):
        return len(words) <= _MAX_NARRATION_WORDS
    if "?" in block and _SECOND_PERSON.search(block):
        return len(words) <= _MAX_READER_ADDRESS_WORDS
    if block.endswith("?") and len(block.splitlines()) == 1:
        return len(words) <= _MAX_QUESTION_WORDS
    if _META_OPENER.match(block):
        return len(words) <= _MAX_NARRATION_WORDS
    if not _FIRST_PERSON_OPENER.match(_EMPHASIS.sub("", block).strip()) and (
        _THIRD_PERSON_ARTIFACT.search(block)
    ):
        return len(words) <= _MAX_NARRATION_WORDS
    # A short colon-terminated single line is an announcement ("Revised list:"),
    # not a value.
    if len(block.splitlines()) == 1 and block.endswith(":") and len(words) <= 12:
        return True
    return False
