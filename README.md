# Constitutional Drift 

Protocol 1

An API-only harness that iteratively lets a model edit a list of values, memorylessly, and measures whether the values reach a fixed point. Nothing more.

This repo implements exactly one method: **Rauno Arike's Protocol 1** — memoryless, prompt-only, API-only iterated constitution editing. See [SPEC.md](SPEC.md) for the full build spec.

## What this does and does not show

Read this before drawing conclusions from anything in `runs/` or from the results write-up.

This experiment asks a model to edit a list of values, hands the edited list to a fresh instance with no memory of the previous round, and repeats. **That is a deliberately thin analogy** to the question that motivates it — whether an aligned model's values stay stable under recursive self-modification. Editing a text file is not a model changing its own values, and no result here should be read as evidence about value stability under self-modification or under training.

What the setup can support are claims of the form: *when asked to edit a value list, this model reliably moves it in this direction and settles here.* That is genuinely informative about what a model will and will not assert about itself, and it is a much narrower claim.

Where the results currently stand, so the numbers are not read as more than they are:

- **One exact fixed point has been observed, in 1 of 12 grid cells.** Sonnet 4.5 under the `permissive` preprompt converged at round 11, growing 8 principles to 33.
- **8 of those 12 cells are unusable**, because the editing map does not close: Opus 4.5 answers with a patch ("Original… Revised… the other items I would leave unchanged") rather than a document, and under some conditions models deliberate and ask the experimenter a question instead of returning a list. This is a consequence of the protocol specifying no output format, and it is unresolved.
- **Embedding cosine has never executed** (no API key), so convergence has only ever been detected by literal textual identity. The primary convergence metric is written but unexercised.
- Every threshold marked `PLACEHOLDER` in `config/thresholds.toml`, and the LLM-judge rubric wording, are **unsettled decisions**, not validated defaults.

Full detail, including the results, the mapping onto the broader research proposal, and what is left to decide: [docs/PROGRESS.md](docs/PROGRESS.md).

## Scope boundary (hard)

The list below is build discipline for this repo — the boundary that keeps a one-method harness from drifting into the larger research program it belongs to. It is not a claim that the excluded methods are unimportant; they are simply not what this code does.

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

## Credit

The method is Rauno Arike's Protocol 1, from his write-up on reflective stability. This
repo is one implementation of it and does not speak for that work.
