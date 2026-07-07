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
src/             # harness code (built in phases; see SPEC.md §7)
runs/            # JSONL trajectories, one file per run (gitignored)
docs/            # human-reference material; not an implementation target
```
