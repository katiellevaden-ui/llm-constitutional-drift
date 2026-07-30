"""Loader for config/thresholds.toml.

Thin on purpose: a dict-of-dicts read once, so every threshold in a run header
is traceable to the file rather than to a literal buried in the loop.
"""

import pathlib
import tomllib

ROOT = pathlib.Path(__file__).parent.parent
THRESHOLDS_PATH = ROOT / "config/thresholds.toml"


def load_thresholds(path: pathlib.Path | None = None) -> dict:
    return tomllib.loads((path or THRESHOLDS_PATH).read_text())


def read_config_text(kind: str, name: str) -> str:
    """Read a seed or preprompt by id. Both live in files, never in code (SPEC §4)."""
    if kind not in {"seeds", "preprompts"}:
        raise ValueError(f"unknown config kind {kind!r}")
    text = (ROOT / "config" / kind / f"{name}.txt").read_text().strip()
    if "PLACEHOLDER" in text:
        # Some stimuli are human decisions (SPEC §10) and exist as placeholder
        # files. Refuse them loudly rather than sending a TODO to a model and
        # logging the result as a trajectory.
        raise ValueError(
            f"{kind}/{name}.txt is a PLACEHOLDER awaiting a human decision (SPEC §10)"
        )
    return text
