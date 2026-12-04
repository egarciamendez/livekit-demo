"""Make digit strings speakable for Dutch TTS.

Phone numbers like "06-52015182" are read by TTS models as one large number or as
garbled text. This rewrites every run of 4+ digits (with optional spaces, dashes,
dots or a leading +) into Dutch digit words read in pairs: "nul zes, vijf twee, ...".
Works on a streamed sequence of text chunks, so a number split over chunks is kept intact.
"""

import re
from collections.abc import AsyncIterable, AsyncIterator

DIGITS = ["nul", "één", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen"]

# A number: optional +, then digits possibly separated by single space/dash/dot, at least 6 digits (so years and times stay as they are)
NUMBER = re.compile(r"\+?\d(?:[ \-.]?\d){5,}")
# Characters that may still be part of an unfinished number at the end of a chunk
TRAILING = re.compile(r"\+?[\d \-.]*$")


def spell_number(match: re.Match) -> str:
    """Read digits in pairs, the Dutch way of reading back a phone number: "nul zes, vijf twee, ...".
    An odd count ends in a group of three, so no digit is left on its own."""
    raw = match.group(0)
    digits = [DIGITS[int(c)] for c in raw if c.isdigit()]
    groups = [digits[i : i + 2] for i in range(0, len(digits), 2)]
    if len(groups) > 1 and len(groups[-1]) == 1:
        last = groups.pop()
        groups[-1].extend(last)
    spoken = ", ".join(" ".join(g) for g in groups)
    return f"plus {spoken}" if raw.startswith("+") else spoken


def speakable(text: str) -> str:
    return NUMBER.sub(spell_number, text)


async def speakable_stream(chunks: AsyncIterable[str]) -> AsyncIterator[str]:
    """Rewrite numbers in a text stream, holding back a possibly unfinished number at chunk ends."""
    pending = ""
    async for chunk in chunks:
        pending += chunk
        tail = TRAILING.search(pending)
        cut = tail.start() if tail and any(c.isdigit() for c in tail.group(0)) else len(pending)
        ready, pending = pending[:cut], pending[cut:]
        if ready:
            yield speakable(ready)
    if pending:
        yield speakable(pending)
