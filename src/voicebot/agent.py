"""VoiceAgent: a LiveKit Agent whose replies are fit to speak.

- The model sees the history without fillers and tags, plus code's notes next to the caller's last turn.
- A slow reply gets a filler sound first; the reply itself is one line, no repeats, no tags.
- A turn with a tool call says nothing of its own: the tools speak fixed text.
- Numbers are read aloud in digit pairs.
- The caller's newest words are classified (`signals`) next to the reply, never in its way.
Subclasses supply the instructions (`instructions_for`) and, optionally, notes from code (`code_note`).
"""

from collections.abc import AsyncIterable, AsyncIterator

from livekit.agents import Agent, APIError, ModelSettings, llm
from livekit.agents.types import FlushSentinel
from livekit.agents.voice.generation import update_instructions as set_instructions
from loguru import logger

from voicebot.chat import annotate_last_user_turn, clean_history, last_exchange
from voicebot.fillers import choose_filler, with_filler
from voicebot.locale import Locale
from voicebot.signals import Classifier
from voicebot.text.replies import spoken_reply
from voicebot.text.speakable import speakable_stream


class VoiceAgent(Agent):
    def __init__(
        self,
        *,
        instructions: str,
        lang: Locale,
        chat_ctx: llm.ChatContext | None = None,
        signals: tuple[Classifier | None, ...] = (),
        **kwargs,
    ) -> None:
        """`signals` answer questions about each caller turn (None: not configured); a "closing" answer keeps
        fillers off a goodbye."""
        super().__init__(instructions=instructions, chat_ctx=chat_ctx, **kwargs)
        self.signals = tuple(c for c in signals if c is not None)
        self.base_instructions = instructions
        self.lang = lang  # the caller's language: words the code listens for, filler sounds, digit words
        self.filler_turn = -10  # the caller turn whose reply last got a filler sound
        self.last_filler: str | None = None  # never the same filler twice in a row
        self.llm_failures = 0  # LLM calls in a row that failed, retries included

    def instructions_for(self, chat_ctx: llm.ChatContext) -> str:
        """The instructions for the next LLM call; called right before every call. Default: as given at start."""
        return self.base_instructions

    def code_note(self, chat_ctx: llm.ChatContext) -> str:
        """A note from code about the caller's last turn (facts the model gets wrong itself), or ""."""
        return ""

    def polish_reply(self, text: str) -> str:
        """A last change to the model's reply before it is spoken (and kept in the history). Default: none."""
        return text

    def on_llm_failure(self, chat_ctx: llm.ChatContext, failures: int) -> str:
        """The LLM gave no answer, retries included; `failures` in a row. Returns what code says instead ("" for
        nothing); may also end the call. Without this the line goes dead: the caller hears nothing at all.
        `chat_ctx` is the conversation the LLM was given: it has the caller's newest turn, the agent's own history
        may not have it yet."""
        return ""

    def caller_signal(self, name: str, chat_ctx: llm.ChatContext | None = None) -> bool | None:
        """The answer to question `name` about the caller's newest words, if it is already there; None otherwise.
        `chat_ctx`: the conversation to look at (default: the agent's own)."""
        context, text = last_exchange(self.chat_ctx if chat_ctx is None else chat_ctx, self.lang.fillers.phrases)
        return self.signal_for(name, text, context)

    def signal_for(self, name: str, text: str, context: str) -> bool | None:
        """The answer to question `name` about `text` (said after `context`), if it is already there."""
        for classifier in self.signals:
            if classifier.asks(name) and text:
                answers = classifier.peek(text, context)
                return None if answers is None else answers.get(name)
        return None

    async def wait_caller_signal(
        self, name: str, within: float, chat_ctx: llm.ChatContext | None = None
    ) -> bool | None:
        """Like caller_signal, waiting at most `within` seconds for the answer."""
        context, text = last_exchange(self.chat_ctx if chat_ctx is None else chat_ctx, self.lang.fillers.phrases)
        for classifier in self.signals:
            if classifier.asks(name) and text:
                answers = await classifier.get(text, context, within)
                return None if answers is None else answers.get(name)
        return None

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """The LLM's reply as it should be spoken, with a filler sound first if the LLM is slow."""
        # Counted from the context, not self.user_turns: a preemptive reply starts before on_user_turn_completed
        turn = sum(1 for item in chat_ctx.items if isinstance(item, llm.ChatMessage) and item.role == "user")
        # The caller's newest words are classified next to the reply; a filler, chosen only when it is due, can use
        # the answer. The question is started here: a preemptive reply comes before on_user_turn_completed.
        context, text = last_exchange(chat_ctx, self.lang.fillers.phrases)
        if text:
            for classifier in self.signals:
                classifier.start(text, context)

        def filler() -> str | None:
            if self.filler_turn == turn - 1:
                return None
            closing = self.caller_signal("closing", chat_ctx)
            sound = choose_filler(chat_ctx, self.lang, closing=closing, avoid=self.last_filler)
            if sound:
                self.filler_turn, self.last_filler = turn, sound
            return sound

        async for chunk in with_filler(self._spoken_reply(chat_ctx, tools, model_settings), filler):
            yield chunk

    async def _spoken_reply(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """Collect the whole reply, then pass on what should be spoken.

        - The LLM sees the history without fillers and tags, so it doesn't copy them.
        - A turn with a tool call says nothing of its own: every tool speaks fixed text (read-back, reaction,
          goodbye), and the LLM's text next to it made the caller hear things twice.
        - Otherwise the text goes through spoken_reply (one line, no repeats, no tags or fillers).
        Waiting for the whole reply costs a few hundred milliseconds, since replies are a sentence or two;
        with_filler covers a slow LLM.
        """
        text = ""
        rest: list[llm.ChatChunk | str | FlushSentinel] = []
        history = clean_history(chat_ctx, self.lang.fillers.phrases)
        # Instructions are rebuilt on every call (they may depend on the conversation so far)
        set_instructions(history, instructions=self.instructions_for(chat_ctx), add_if_missing=False)
        # Code's notes go right next to the caller's words: at the end of the long system prompt the model overlooked
        # them
        annotate_last_user_turn(history, self.code_note(chat_ctx), self.lang.note_wrapper)
        try:
            async for chunk in Agent.default.llm_node(self, history, tools, model_settings):
                if isinstance(chunk, str):
                    text += chunk
                elif isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.content:
                    text += chunk.delta.content
                    if chunk.delta.tool_calls:
                        delta = chunk.delta.model_copy(update={"content": None})
                        rest.append(chunk.model_copy(update={"delta": delta}))
                else:
                    rest.append(chunk)
        except APIError as err:
            self.llm_failures += 1
            logger.error("LLM gave no answer ({} in a row): {}", self.llm_failures, err)
            if instead := self.on_llm_failure(chat_ctx, self.llm_failures):
                yield instead
            return
        self.llm_failures = 0
        tool_call = any(isinstance(c, llm.ChatChunk) and c.delta and c.delta.tool_calls for c in rest)
        say = (
            ""
            if tool_call
            else self.polish_reply(spoken_reply(text, self.lang.fillers.phrases, self.lang.names.honorifics))
        )
        if text.strip() and say != text.strip():
            logger.info("LLM text adjusted for speech: {!r} -> {!r}", text, say)
        if say:
            yield say
        for chunk in rest:
            yield chunk

    async def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings):
        # Read phone numbers in digit pairs before they reach the TTS
        return Agent.default.tts_node(self, speakable_stream(text, self.lang), model_settings)
