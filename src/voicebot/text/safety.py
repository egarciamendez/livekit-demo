"""Last line of defence on model text that is spoken as-is: no advice, no promises."""

import re

from loguru import logger

# Code's last line of defence for "never advice": a reactie that looks like advice, an instruction or a promise is
# not spoken. The prompt is the first line; this catches what slips through.
ADVICE_PATTERN = re.compile(
    r"\b(?:u moet|moet u|u kunt|kunt u|u zou|zou u|probeer|zorg|draai|sluit|bel\b|belt u|doe\b|doet u|zet\b|zet u|ga |gaat u|raad|advies|"
    r"tip|beter\b|112|we komen|wij komen|komt er|komen eraan|beloof|vandaag nog|meteen|direct|"
    # Callback promises: only the fixed goodbye talks about calling back
    r"teruggebeld|terugbel|bellen u|belt u terug|contact met u|contact op|zo snel mogelijk|zo spoedig)",
    re.IGNORECASE,
)


def safe_reaction(reactie: str) -> str:
    """The LLM's reaction if it is short and without advice or promises; otherwise nothing. Questions in it are
    dropped: code asks "nog iets?" itself right after."""
    sentences = [s for s in re.split(r"(?<=[.?!…])\s+", reactie.strip()) if s and not s.endswith("?")]
    text = " ".join(sentences)
    if not text or len(text.split()) > 25 or ADVICE_PATTERN.search(text):
        if reactie.strip():
            logger.warning("reactie niet uitgesproken: {}", reactie.strip())
        return ""
    return text
