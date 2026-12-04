"""Filler sounds ("Hmhm.") while the LLM is slow, so the caller knows the line is still open."""

import asyncio
from collections.abc import AsyncIterator

from livekit.agents import llm
from livekit.agents.types import FlushSentinel

from voicebot.text.caller import CLOSING_WORDS

# Filler sounds: when the LLM has produced nothing audible after FILLER_AFTER seconds, a filler is spoken first, so
# the caller knows the line is still open. Spoken by the same TTS voice, as its own short speech segment. Which one
# depends on what the caller just said (see choose_filler). Bracketed text is an ElevenLabs audio tag (delivery
# instruction, not read aloud); picked by ear on eleven_v4_turbo. Only for a real outlier, and never two caller
# turns in a row: with a slow endpoint, a filler on every reply sounds like a tic.
FILLER_AFTER = 2.5
FILLER_QUESTION = "[thinking] Hmm, even kijken…"
FILLER_LONG_TURN = "[thoughtfully] Hmhm."
FILLER_DEFAULT = "Hmhm."


def choose_filler(chat_ctx: llm.ChatContext) -> str | None:
    """The filler that fits what the caller just said, or None when a filler would sound odd: the agent speaks
    first (nothing new from the caller), or the caller is wrapping up."""
    last = chat_ctx.items[-1] if chat_ctx.items else None
    if not isinstance(last, llm.ChatMessage) or last.role != "user":
        return None
    text = (last.text_content or "").strip()
    if not text or CLOSING_WORDS.search(text):
        return None
    # A long turn first: a story that ends in "Oké?" is still a story, not a question
    if len(text.split()) >= 12:
        return FILLER_LONG_TURN
    if text.endswith("?"):
        return FILLER_QUESTION
    return FILLER_DEFAULT


def _audible(chunk: object) -> bool:
    """Whether an LLM output chunk will make the agent say or do something."""
    if isinstance(chunk, str):
        return bool(chunk.strip())
    if isinstance(chunk, llm.ChatChunk) and chunk.delta:
        return bool((chunk.delta.content or "").strip() or chunk.delta.tool_calls)
    return False


async def with_filler(
    source: AsyncIterator[llm.ChatChunk | str | FlushSentinel],
    filler: str | None,
    after: float = FILLER_AFTER,
) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
    """Pass `source` through unchanged; if nothing audible arrives within `after` seconds, first yield `filler`
    plus a flush, so the TTS speaks it right away as its own segment while the LLM is still busy."""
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
                    yield filler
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
        if hasattr(source, "aclose"):
            await source.aclose()
