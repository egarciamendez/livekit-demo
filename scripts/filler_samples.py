"""Speak filler candidates with the agent's own voice, to compare them by ear.

Each candidate is synthesized on its own, the way the agent speaks a filler (a separate short segment); raise
TAKES to hear how the voice varies from take to take. The files go to logs/filler_samples/ (not committed).

    uv run --env-file .env.local scripts/filler_samples.py              # the built-in candidates
    uv run --env-file .env.local scripts/filler_samples.py "Uhm…" "Eh…"  # your own
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

OUT = Path("logs/filler_samples")
TAKES = 1

CANDIDATES = [
    # The current ones, for comparison
    "Hmhm.",
    "[thoughtfully] Hmhm.",
    "[thinking] Hmm, even kijken…",
    # Plain thinking sounds
    "Uhm…",
    "Uuh…",
    "Eh…",
    "Ehm…",
    # Sound plus words
    "Uhm, even kijken…",
    "Eh, even kijken…",
    "Uuh, momentje…",
    "Ehm, even denken…",
    # Words only
    "Even kijken…",
    "Momentje…",
    "Even denken…",
    # With an audio tag for the delivery
    "[thinking] Uhm…",
    "[thinking] Even kijken…",
    "[hesitates] Eh…",
    "[hesitates] Uhm, even kijken…",
]


def synthesize(text: str) -> bytes:
    voice = os.environ["ELEVEN_VOICE_ID"]
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
        data=json.dumps({"text": text, "model_id": os.environ["ELEVEN_TTS_MODEL"], "language_code": "nl"}).encode(),
        headers={"xi-api-key": os.environ["ELEVEN_API_KEY"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(sys.argv[1:] or CANDIDATES, start=1):
        name = re.sub(r"[^\w]+", "_", text).strip("_").lower()[:40]
        for take in range(1, TAKES + 1):
            path = OUT / f"{i:02}_{name}_take{take}.mp3"
            path.write_bytes(synthesize(text))
            print(path)


if __name__ == "__main__":
    main()
