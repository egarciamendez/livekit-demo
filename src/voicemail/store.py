"""Where noted messages go: one JSON line per call in messages.jsonl."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

MESSAGES = Path("messages.jsonl")


def append(fields: Mapping[str, object], transcript: list[str]) -> None:
    """Save one record; an incomplete one ("onvolledig") gets the caller's whole transcript with it."""
    record: dict[str, object] = {"ts": datetime.now(UTC).isoformat(), **fields}
    if record.get("onvolledig"):
        record["transcript"] = transcript
    with MESSAGES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
