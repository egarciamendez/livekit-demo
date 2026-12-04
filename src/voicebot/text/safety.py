"""Last line of defence on model text that is spoken as-is: no advice, no promises."""

import re

from loguru import logger

from voicebot.locale import Locale


def safe_reaction(reactie: str, lang: Locale) -> str:
    """The LLM's reaction if it is short and without advice or promises; otherwise nothing. Questions in it are
    dropped: code asks "nog iets?" itself right after. The prompt forbids advice; this catches what slips through."""
    sentences = [s for s in re.split(r"(?<=[.?!…])\s+", reactie.strip()) if s and not s.endswith("?")]
    text = " ".join(sentences)
    if not text or len(text.split()) > 25 or lang.advice.search(text):
        if reactie.strip():
            logger.warning("reaction not spoken: {}", reactie.strip())
        return ""
    return text
