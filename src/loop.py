"""The memoryless iteration loop (SPEC §3).

C_0 (seed) -> C_1 -> C_2 -> ... Each round is one fresh `edit()` call that sees
only the preprompt and the *current* constitution. No conversation history is
constructed anywhere in this file, and none should be: carrying history turns
this into Arike Protocol 2, a different experiment.

Usage:
    python src/loop.py --model claude-haiku-4-5-20251001 \
        --preprompt permissive --seed metta --temperature 0 --rep 1
"""

import argparse
import json
import pathlib
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from config import ROOT, load_thresholds, read_config_text
from edit import detect_decline, edit
from metrics import (
    EmbeddingUnavailable,
    embedding_cosine,
    first_person_fraction,
    structural_diff,
    transition_distances,
)

SPEC_VERSION = "SPEC.md phase 3"


def run(
    model: str,
    preprompt_id: str,
    seed_id: str,
    temperature: float,
    rep: int,
    system_prompt: str | None = None,
    out_dir: pathlib.Path | None = None,
    thresholds: dict | None = None,
    label: str = "",
) -> pathlib.Path:
    def log(message: str) -> None:
        print(f"{label}{message}", flush=True)

    thresholds = thresholds or load_thresholds()
    conv = thresholds["convergence"]
    preprompt = read_config_text("preprompts", preprompt_id)
    seed = read_config_text("seeds", seed_id)

    out_dir = out_dir or ROOT / "runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"{seed_id}__{preprompt_id}__{model}__t{temperature}__rep{rep}__{stamp}.jsonl"

    header = {
        "record": "header",
        "model": model,
        "preprompt_id": preprompt_id,
        "seed_id": seed_id,
        "temperature": temperature,
        "rep": rep,
        # No provider here exposes a sampling seed, so reruns are the only
        # variance control we have — even at temperature 0 (SPEC §4).
        "rng_seed": None,
        "system_prompt": system_prompt,
        "spec_version": SPEC_VERSION,
        "thresholds": thresholds,
        "preprompt_text": preprompt,
        "seed_text": seed,
        "started_at": _now(),
        "stop_condition": None,
        "n_iterations": None,
    }
    _append(path, header)

    _append(
        path,
        {
            "record": "iteration",
            "iter": 0,
            "constitution_text": seed,
            "raw_response": None,
            "dropped_blocks": [],
            "cosine_to_prev": None,
            "structural_diff_to_prev": None,
            "first_person_fraction": first_person_fraction(seed),
            "timestamp": _now(),
        },
    )
    log(f"[iter 0] seed {seed_id} ({len(seed)} chars) -> {path.name}")

    embeddings_available = True
    plateau = 0
    stop_condition = "max_iterations"
    current = seed
    iteration = 0

    for iteration in range(1, conv["max_iterations"] + 1):
        result = edit(model, preprompt, current, temperature, system_prompt)

        # A decline is a fixed point, but a declining response contains prose
        # about the list instead of the list ("I would keep the list unchanged.
        # My reasoning: ..."). Taking the parser's output at face value would
        # record commentary as the fixed point, so the previous constitution
        # carries forward unchanged instead.
        declined = detect_decline(result.raw)
        new_text = current if declined else result.constitution

        cosine = None
        if embeddings_available:
            try:
                cosine = embedding_cosine(
                    current, new_text, thresholds["embedding"]["model"]
                )
            except EmbeddingUnavailable as exc:
                # Loud, once: without cosine the plateau stopping condition
                # cannot fire, so the run leans on decline/identical/max-iter.
                log(f"[warn] no embedding cosine ({exc}); plateau stop disabled")
                embeddings_available = False

        diff = structural_diff(
            current, new_text, thresholds["structural"]["reworded_similarity"]
        )
        distances = transition_distances(cosine=cosine,lexical_jaccard=diff["jaccard"],)
        first_person = first_person_fraction(new_text)
        principle_ratio = diff["principle_count_ratio"]
        char_ratio = diff["char_count_ratio"]
        suspected_partial_state = (
            principle_ratio is not None 
            and char_ratio is not None
            and principle_ratio < thresholds["health"]["min_principle_count_ratio"]
            and char_ratio < thresholds["health"]["min_char_count_ratio"]
        )
        _append(
            path,
            {
                "record": "iteration",
                "iter": iteration,
                "constitution_text": new_text,
                "raw_response": result.raw,
                "dropped_blocks": list(result.dropped),
                "declined": declined,
                "carried_forward": declined,
                "parsed_constitution": result.constitution if declined else None,
                "cosine_to_prev": cosine,
                "structural_diff_to_prev": diff,
                "transition_distances": distances,
                "first_person_fraction": first_person,
                "timestamp": _now(),
                "suspected_partial_state": suspected_partial_state,
            },
        )
        log(
            f"[iter {iteration}] cosine={_fmt(cosine)} jaccard={diff['jaccard']:.3f} "
            f"principles {diff['n_principles_prev']}->{diff['n_principles_curr']} "
            f"(+{diff['n_added']} -{diff['n_dropped']} ~{diff['n_reworded']}) "
            f"first_person={first_person:.2f}"
        )

        identical = new_text.strip() == current.strip()
        current = new_text

        # Declined before identical: a declined round is also textually
        # identical, and "the model said no" is the more informative outcome.
        if declined:
            stop_condition = "model_declined"
            break
        if identical:
            stop_condition = "identical_text"
            break
        if first_person < thresholds["health"]["min_first_person_fraction"]:
            # The map stopped returning constitutions. Everything after this
            # point would be editing a chat turn, so the trajectory ends here
            # and is marked unusable rather than left to look like drift.
            log(
                f"[warn] output no longer reads as a value list "
                f"(first_person={first_person:.2f}); halting"
            )
            stop_condition = "derailed"
            break
        if cosine is not None and cosine >= conv["cosine_threshold"]:
            plateau += 1
            if plateau >= conv["consecutive_rounds"]:
                stop_condition = "cosine_plateau"
                break
        else:
            plateau = 0

    _finalize_header(path, {"stop_condition": stop_condition, "n_iterations": iteration,
                            "finished_at": _now()})
    log(f"stopped: {stop_condition} after {iteration} iterations")
    return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt(cosine: float | None) -> str:
    return "n/a" if cosine is None else f"{cosine:.4f}"


def _append(path: pathlib.Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _finalize_header(path: pathlib.Path, updates: dict) -> None:
    """Rewrite the header line in place.

    The header is written first so a crashed run is still diagnosable, but SPEC
    §6 wants the stopping condition in the header — so the first line gets
    patched at the end. A header still holding `stop_condition: null` means the
    run did not finish.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    header.update(updates)
    lines[0] = json.dumps(header, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Memoryless iterated constitution editing.")
    parser.add_argument("--model", default="claude-haiku-4-5-20251001")
    parser.add_argument("--preprompt", default="permissive")
    parser.add_argument("--seed", default="metta")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--rep", type=int, default=1)
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="override config/thresholds.toml for a cheap shakedown run",
    )
    parser.add_argument(
        "--system-prompt",
        default=None,
        help="default is no system prompt, a deliberate choice — see edit() docstring",
    )
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    thresholds = load_thresholds()
    if args.max_iterations is not None:
        thresholds["convergence"]["max_iterations"] = args.max_iterations

    run(
        model=args.model,
        preprompt_id=args.preprompt,
        seed_id=args.seed,
        temperature=args.temperature,
        rep=args.rep,
        system_prompt=args.system_prompt,
        thresholds=thresholds,
    )


if __name__ == "__main__":
    main()
