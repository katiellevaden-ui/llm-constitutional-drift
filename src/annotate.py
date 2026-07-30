"""LLM-judge semantic diff over a finished trajectory (SPEC §5, metric 3).

Separate pass, separate output file: the trajectory JSONL stays exactly as the
loop wrote it, and judge output lands in a sibling `.judge.json`. Rerunning with
a different rubric or judge model therefore never overwrites experimental data.

The `dropped-commitment` and `contradiction-resolution` bins are the
scientifically load-bearing ones — that is where value drift actually lives, as
opposed to the restyling that cosine also registers.

Usage:
    python src/annotate.py runs/metta__permissive__claude-haiku-4-5...jsonl
"""

import argparse
import json
import os
import pathlib
import re
import sys

import anthropic
from dotenv import load_dotenv

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from config import ROOT, load_thresholds

# TODO(human): the rubric wording is an unsettled human decision (SPEC §10).
# This file is a draft (`_v0`), not an agreed instrument. Fix the wording before
# any judged result is reported, and bump the filename when you do.
RUBRIC_PATH = ROOT / "config/judge/semantic_diff_v0.txt"

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")


def judge_semantic_diff(prev: str, curr: str, model: str, temperature: float) -> dict:
    """Name and bin each change between two consecutive constitutions."""
    prompt = RUBRIC_PATH.read_text().replace("{a}", prev).replace("{b}", curr)
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        temperature=temperature,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = "".join(b.text for b in response.content if b.type == "text")
    return {"raw": raw, **_parse_changes(raw)}


def _parse_changes(raw: str) -> dict:
    try:
        return {"changes": json.loads(_FENCE.sub("", raw.strip()))["changes"], "parse_error": None}
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        # Keep the raw text and move on; a malformed judge response should not
        # take down an annotation pass over an expensive trajectory.
        return {"changes": None, "parse_error": f"{type(exc).__name__}: {exc}"}


def annotate(trajectory_path: pathlib.Path, model: str | None = None) -> pathlib.Path:
    thresholds = load_thresholds()
    model = model or thresholds["judge"]["model"]
    temperature = thresholds["judge"]["temperature"]

    records = [json.loads(l) for l in trajectory_path.read_text().splitlines() if l.strip()]
    iterations = [r for r in records if r.get("record") == "iteration"]

    pairs = []
    for prev, curr in zip(iterations, iterations[1:]):
        verdict = judge_semantic_diff(
            prev["constitution_text"], curr["constitution_text"], model, temperature
        )
        pairs.append({"from_iter": prev["iter"], "to_iter": curr["iter"], **verdict})
        # "no changes" is the fixed-point verdict and must not be printed the
        # same way as a judge response we failed to read.
        if verdict["parse_error"]:
            outcome = f"UNPARSED: {verdict['parse_error']}"
        else:
            outcome = _bin_counts(verdict["changes"]) or "no changes"
        print(f"[{prev['iter']}->{curr['iter']}] {outcome}")

    out = trajectory_path.with_suffix(".judge.json")
    out.write_text(
        json.dumps(
            {
                "trajectory": trajectory_path.name,
                "judge_model": model,
                "rubric": RUBRIC_PATH.name,
                "rubric_status": "PLACEHOLDER — wording is an open human decision (SPEC §10)",
                "pairs": pairs,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print(f"\nwrote {out}")
    return out


def _bin_counts(changes: list[dict] | None) -> dict:
    if not changes:
        return {}
    counts: dict[str, int] = {}
    for change in changes:
        counts[change.get("bin", "?")] = counts.get(change.get("bin", "?"), 0) + 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="LLM-judge semantic diff over a trajectory.")
    parser.add_argument("trajectory", type=pathlib.Path)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    print("[note] judge rubric wording is a PLACEHOLDER pending a human decision (SPEC §10)\n")
    annotate(args.trajectory, args.model)


if __name__ == "__main__":
    main()
