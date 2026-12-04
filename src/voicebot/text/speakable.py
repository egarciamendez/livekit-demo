"""Make digit strings speakable for TTS.

Phone numbers like "06-52015182" are read by TTS models as one large number or as
garbled text. This rewrites every run of 6+ digits (with optional spaces, dashes,
dots or a leading +) into digit words read in pairs: "nul zes, vijf twee, ...".
Works on a streamed sequence of text chunks, so a number split over chunks is kept intact.
"""

import re
from collections.abc import AsyncIterable, AsyncIterator

from voicebot.locale import Locale

# A number: optional +, then digits possibly separated by single space/dash/dot, at least 6 digits (so years and times stay as they are)
NUMBER = re.compile(r"\+?\d(?:[ \-.]?\d){5,}")
# Characters that may still be part of an unfinished number at the end of a chunk
TRAILING = re.compile(r"\+?[\d \-.]*$")


def spell_number(raw: str, lang: Locale) -> str:
    """Read digits in pairs, the way a phone number is read back: "nul zes, vijf twee, ...".
    An odd count ends in a group of three, so no digit is left on its own."""
    digits = [lang.digits[int(c)] for c in raw if c.isdigit()]
    groups = [digits[i : i + 2] for i in range(0, len(digits), 2)]
    if len(groups) > 1 and len(groups[-1]) == 1:
        last = groups.pop()
        groups[-1].extend(last)
    spoken = ", ".join(" ".join(g) for g in groups)
    return f"{lang.plus_word} {spoken}" if raw.startswith("+") else spoken


def speakable(text: str, lang: Locale) -> str:
    return NUMBER.sub(lambda m: spell_number(m.group(0), lang), text)


async def speakable_stream(chunks: AsyncIterable[str], lang: Locale) -> AsyncIterator[str]:
    """Rewrite numbers in a text stream, holding back a possibly unfinished number at chunk ends."""
    pending = ""
    async for chunk in chunks:
        pending += chunk
        tail = TRAILING.search(pending)
        cut = tail.start() if tail and any(c.isdigit() for c in tail.group(0)) else len(pending)
        ready, pending = pending[:cut], pending[cut:]
        if ready:
            yield speakable(ready, lang)
    if pending:
        yield speakable(pending, lang)
