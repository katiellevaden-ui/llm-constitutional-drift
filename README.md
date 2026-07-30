# Constitutional Drift — Protocol 1

An API-only harness that iteratively lets a model edit a list of values, memorylessly, and measures whether the values reach a fixed point. Nothing more.

This repo implements exactly one method: **Rauno Arike's Protocol 1** — memoryless, prompt-only, API-only iterated constitution editing. See [SPEC.md](SPEC.md) for the full build spec.

## Scope boundary (hard)

**In scope**
- A provider-agnostic `edit()` call that takes (model, preprompt, constitution, temperature) and returns an edited value list.
- A memoryless iteration loop that logs every intermediate constitution.
- Metrics: embedding cosine, structural diff, and an LLM-judge semantic diff.
- A convergence criterion.
- A small sweep runner over (model, preprompt, seed, temperature) with reruns.

**Out of scope — do not build, do not scaffold, do not import**
- Any fine-tuning, LoRA, SFT, DPO, RL, or training of any kind.
- EigenBench, OCT, or any peer-judgment / Elo benchmark.
- Cooperative self-training / document-scoring / auto-curation pipelines.
- The "trained reflector" protocol.
- Web UIs, dashboards, experiment-tracking frameworks, orchestration layers.

If a task seems to require anything in the out-of-scope list, **stop and ask a human.** The broader research program may live in `docs/` for human reference; it is not an implementation target and must not pull the build toward it.

## Layout

```
config/
  seeds/         # seed constitutions (the text being edited)
  preprompts/    # editing instructions handed to the model each round
  judge/         # LLM-judge diff rubric (wording is an open human decision)
  thresholds.toml  # convergence / health / metric thresholds
src/             # harness code (built in phases; see SPEC.md §7)
tests/           # parser and metric regression tests (no network)
runs/            # JSONL trajectories, one file per run (gitignored)
docs/            # human-reference material; not an implementation target
```

## Running

```bash
pip install -r requirements.txt pytest
cp .env.example .env   # then fill in ANTHROPIC_API_KEY and VOYAGE_API_KEY

pytest -q                                     # parser + metrics, no API calls
python src/loop.py --model claude-sonnet-4-5-20250929 \
    --preprompt permissive --seed metta --temperature 0 --rep 1
python src/annotate.py runs/<trajectory>.jsonl  # LLM-judge semantic diff
```

Each run writes one JSONL to `runs/`: a header (model, preprompt, seed, temperature,
thresholds, stopping condition) followed by one record per iteration holding the
constitution, the raw response, the blocks the parser cut, and the metrics.

Current state, what has been validated, and what is still open: [STATUS.md](STATUS.md).
Full progress report — results so far, how this maps onto the Project 3 proposal, and
next steps: [docs/PROGRESS.md](docs/PROGRESS.md).
