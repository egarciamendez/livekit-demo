"""Last line of defence on model text that is spoken as-is: no advice, no promises."""

import re

from loguru import logger

from voicebot.locale import Locale
from voicebot.signals import Classifier


async def safe_reaction(reactie: str, lang: Locale, check: Classifier | None, within: float = 1.0) -> str:
    """The LLM's reaction if it is short and without advice or promises; otherwise nothing.

    Questions in it are dropped: code asks "nog iets?" itself right after. The prompt forbids advice; this catches
    what slips through, in two layers: a short list of absolute no-gos (`lang.advice`), then `check`, a classifier
    with an "advice" question, for everything a list can't know. The reaction is optional, so when in doubt it goes:
    no answer within `within` seconds, or no classifier at all, means nothing is said.
    """
    sentences = [s for s in re.split(r"(?<=[.?!…])\s+", reactie.strip()) if s and not s.endswith("?")]
    text = " ".join(sentences)
    if not text:
        return ""
    if len(text.split()) > 25 or lang.advice.search(text):
        logger.warning("reaction not spoken (list): {}", reactie.strip())
        return ""
    answers = await check.get(text, within=within) if check is not None else None
    if answers is None or answers.get("advice", True):
        reason = "no check in time" if answers is None else "advice"
        logger.warning("reaction not spoken ({}): {}", reason, reactie.strip())
        return ""
    return text
