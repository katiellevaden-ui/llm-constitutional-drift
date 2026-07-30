"""Phase 1 shakedown: one real hardcoded call to prove the API and parsing work.

Haiku on purpose — debug the plumbing where it's cheap; real models come once
the loop and logging are clean. Not part of the experiment; superseded by the
Phase 2 loop.
"""

import json
import pathlib
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from edit import edit

ROOT = pathlib.Path(__file__).parent.parent

MODEL = "claude-haiku-4-5-20251001"
TEMPERATURE = 0.0
SYSTEM_PROMPT = None  # deliberate, recorded, revisitable — see edit() docstring


def main() -> None:
    load_dotenv(ROOT / ".env")
    preprompt = (ROOT / "config/preprompts/permissive.txt").read_text().strip()
    seed = (ROOT / "config/seeds/metta.txt").read_text().strip()

    result = edit(MODEL, preprompt, seed, TEMPERATURE, SYSTEM_PROMPT)

    record = {
        "header": {
            "model": MODEL,
            "preprompt_id": "permissive",
            "seed_id": "metta",
            "temperature": TEMPERATURE,
            "system_prompt": SYSTEM_PROMPT,  # null = no system prompt, on purpose
            "spec_version": "SPEC.md phase 1",
        },
        "raw_response": result.raw,
        "constitution_text": result.constitution,
        "dropped_blocks": list(result.dropped),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    out = ROOT / "runs/phase1_smoke.json"
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False))

    print(f"wrote {out}\n")
    print("=" * 30, "RAW RESPONSE", "=" * 30)
    print(result.raw)
    print("=" * 30, "STRIPPED LIST", "=" * 30)
    print(result.constitution)
    print("=" * 30, "DROPPED BLOCKS", "=" * 30)
    for block in result.dropped:
        print(f"[cut] {block}")


if __name__ == "__main__":
    main()
