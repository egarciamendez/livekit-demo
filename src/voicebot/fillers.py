"""Filler sounds ("Hmhm.") while the LLM is slow, so the caller knows the line is still open."""

import asyncio
from collections.abc import AsyncIterator, Callable

from livekit.agents import llm
from livekit.agents.types import FlushSentinel

from voicebot.locale import Locale

# Filler sounds: when the LLM has produced nothing audible after FILLER_AFTER seconds, a filler is spoken first, so
# the caller knows the line is still open. Spoken by the same TTS voice, as its own short speech segment. Which one
# depends on what the caller just said (see choose_filler); the sounds themselves come from the Locale. Only for a
# real outlier, and never two caller turns in a row: with a slow endpoint, a filler on every reply sounds like a tic.
FILLER_AFTER = 2.5


def choose_filler(chat_ctx: llm.ChatContext, lang: Locale, closing: bool | None = None) -> str | None:
    """The filler that fits what the caller just said, or None when a filler would sound odd: the agent speaks
    first (nothing new from the caller), or the caller is wrapping up (`closing`; None = not known)."""
    last = chat_ctx.items[-1] if chat_ctx.items else None
    if not isinstance(last, llm.ChatMessage) or last.role != "user":
        return None
    text = (last.text_content or "").strip()
    if not text or closing:
        return None
    # A long turn first: a story that ends in "Oké?" is still a story, not a question
    if len(text.split()) >= 12:
        return lang.fillers.long_turn
    if text.endswith("?"):
        return lang.fillers.question
    return lang.fillers.default


def _audible(chunk: object) -> bool:
    """Whether an LLM output chunk will make the agent say or do something."""
    if isinstance(chunk, str):
        return bool(chunk.strip())
    if isinstance(chunk, llm.ChatChunk) and chunk.delta:
        return bool((chunk.delta.content or "").strip() or chunk.delta.tool_calls)
    return False


async def with_filler(
    source: AsyncIterator[llm.ChatChunk | str | FlushSentinel],
    filler: str | Callable[[], str | None] | None,
    after: float = FILLER_AFTER,
) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
    """Pass `source` through unchanged; if nothing audible arrives within `after` seconds, first yield `filler`
    plus a flush, so the TTS speaks it right away as its own segment while the LLM is still busy. `filler` may be
    a function, called only then: it can use what became known while waiting (None from it = no filler)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + after
    waiting = filler is not None
    nxt: asyncio.Future | None = None
    try:
        while True:
            if nxt is None:
                nxt = asyncio.ensure_future(anext(source))
            if waiting:
                done, _ = await asyncio.wait({nxt}, timeout=max(0.0, deadline - loop.time()))
                if not done:
                    waiting = False
                    sound = filler() if callable(filler) else filler
                    if sound:
                        yield sound
                        yield FlushSentinel()
                    continue
            try:
                chunk = await nxt
            except StopAsyncIteration:
                return
            nxt = None
            if waiting and _audible(chunk):
                waiting = False
            yield chunk
    finally:
        if nxt is not None and not nxt.done():
            nxt.cancel()
            await asyncio.gather(nxt, return_exceptions=True)
        # An async generator (the usual source) is closed, so the LLM request behind it stops too
        aclose = getattr(source, "aclose", None)
        if aclose is not None:
            await aclose()
