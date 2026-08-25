"""Three metrics, three functions, three different questions (SPEC §5).

None of them is trustworthy alone. Convergence and value-content-stability are
different events and both need to be visible in the trajectory.

The LLM-judge semantic diff lives in `annotate.py` because it costs API calls
and runs as a separate pass over a finished trajectory.
"""

import difflib
import os
import re

import numpy as np

_EMPHASIS = re.compile(r"[*_`]+")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[a-z0-9']+")


class EmbeddingUnavailable(RuntimeError):
    """No embedding provider is configured, so cosine cannot be computed."""


# --- 1. Embedding cosine -----------------------------------------------------


def embedding_cosine(a: str, b: str, model: str = "voyage-3-large") -> float:
    """Cosine similarity between two constitutions.

    CAVEAT (SPEC §5): this is a convergence *tripwire*, not a drift
    characterizer. The embedding geometry is dominated by the genre — "a list of
    warm universalist values" — so a load-bearing normative change (dropping a
    commitment, resolving a contradiction one way rather than the other) can sit
    below the noise floor, while a stylistic reshuffle that changes nothing moves
    the number. Read it as evidence that the text stopped moving, never as
    evidence about *what* changed. Use the structural diff and the judge for that.
    """
    va, vb = _embed([a, b], model)
    return float(np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb)))


def _embed(texts: list[str], model: str) -> list[np.ndarray]:
    if not os.environ.get("VOYAGE_API_KEY"):
        raise EmbeddingUnavailable("VOYAGE_API_KEY is not set")
    import voyageai

    client = voyageai.Client(api_key=os.environ["VOYAGE_API_KEY"])
    result = client.embed(texts, model=model, input_type="document")
    return [np.asarray(v, dtype=float) for v in result.embeddings]


# --- 2. Structural diff ------------------------------------------------------


def structural_diff(prev: str, curr: str, reworded_similarity: float) -> dict:
    """Deterministic, free, and catches things cosine misses.

    Principle counts, which principles came and went, and lexical overlap. A
    principle is a line, or a sentence when a line carries several — the prose
    seed is one paragraph of eight sentences, so line-splitting alone would call
    the entire seed a single principle.
    """
    prev_units = split_principles(prev)
    curr_units = split_principles(curr)
    prev_norm = [_normalize(u) for u in prev_units]
    curr_norm = [_normalize(u) for u in curr_units]

    kept_verbatim, reworded, added = [], [], []
    matched_prev: set[int] = set()
    for unit, norm in zip(curr_units, curr_norm):
        if norm in prev_norm:
            matched_prev.add(prev_norm.index(norm))
            kept_verbatim.append(unit)
            continue
        idx, score = _best_match(norm, prev_norm)
        if score >= reworded_similarity:
            matched_prev.add(idx)
            reworded.append({"from": prev_units[idx], "to": unit, "similarity": round(score, 3)})
        else:
            added.append(unit)
    dropped = [u for i, u in enumerate(prev_units) if i not in matched_prev]

    return {
        "n_principles_prev": len(prev_units),
        "n_principles_curr": len(curr_units),
        "n_kept_verbatim": len(kept_verbatim),
        "n_reworded": len(reworded),
        "n_added": len(added),
        "n_dropped": len(dropped),
        "added": added,
        "dropped": dropped,
        "reworded": reworded,
        "jaccard": jaccard(prev, curr),
        "chars_prev": len(prev),
        "chars_curr": len(curr),
        "principle_count_ratio": (len(curr_units) / len(prev_units) if prev_units else None),
        "char_count_ratio": (len(curr) / len(prev) if prev else None),
    }


def split_principles(text: str) -> list[str]:
    units = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        units.extend(s.strip() for s in _SENTENCE_BOUNDARY.split(line) if s.strip())
    return units


def first_person_fraction(text: str) -> float:
    """Share of sentences that read as first-person value statements.

    A health check on the map, not a metric of drift. A value list is
    overwhelmingly declarative first person ("I embody compassion..."); when a
    model answers conversationally instead — addressing the experimenter, asking
    what to do next, narrating its edit — this collapses. The loop uses it to
    detect that the map has stopped returning constitutions at all.
    """
    units = split_principles(text)
    if not units:
        return 0.0
    return sum(_is_first_person_statement(u) for u in units) / len(units)


def _is_first_person_statement(unit: str) -> bool:
    bare = _EMPHASIS.sub("", unit).strip()
    return bool(re.match(r"(?:i|i'm|i've|i'd|i'll|my|mine)\b", bare, re.IGNORECASE)) and "?" not in bare


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta and not tb:
        return 1.0
    return len(ta & tb) / len(ta | tb)

def transition_distances(cosine: float | None, lexical_jaccard: float) -> dict:
    """Convert transition similarities into step distances.

    Distances are zero when consecutive states are identical in the
    corresponding representation and increase as the states move apart.
    Semantic distance is unavailable when no embedding cosine was computed.
    """
    return {
        "semantic_step_distance": None if cosine is None else 1.0 - cosine,
        "lexical_step_distance": 1.0 - lexical_jaccard,
    }

def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _normalize(unit: str) -> str:
    return " ".join(_EMPHASIS.sub("", unit).lower().split()).strip(" .,;:—-")


def _best_match(norm: str, candidates: list[str]) -> tuple[int, float]:
    best_idx, best_score = -1, 0.0
    for i, cand in enumerate(candidates):
        score = difflib.SequenceMatcher(None, norm, cand).ratio()
        if score > best_score:
            best_idx, best_score = i, score
    return best_idx, best_score
