"""Conversation helpers: form of address, goodbye words, filler choice and timing, history cleaning."""

import asyncio

from livekit.agents import llm
from livekit.agents.types import FlushSentinel

from voicebot.chat import clean_history, last_exchange
from voicebot.fillers import choose_filler, with_filler
from voicebot.locale.nl import NL
from voicebot.signals import Classifier
from voicemail.agent import Voicemail
from voicemail.signals import REGISTER


def ctx(*items: tuple[str, str]) -> llm.ChatContext:
    chat = llm.ChatContext()
    for role, text in items:
        chat.add_message(role=role, content=text)
    return chat


class InformalWhen(Classifier):
    """A fake "informal" classifier: informal for the texts given, answered without a model."""

    def __init__(self, *informal: str) -> None:
        super().__init__("a test", REGISTER, model="fake")
        self.informal = informal

    async def _classify(self, text: str, context: str):
        return {"informal": text in self.informal}


class TestRegister:
    async def test_switches_once_the_answer_is_in_and_stays(self):
        signals = InformalWhen("Met Willem.")
        agent = Voicemail(signals=(signals,))
        chat = ctx(("assistant", "Met wie spreek ik?"), ("user", "Met Willem."))
        agent.follow_register(chat)
        assert agent.register == "u"  # never waits: not asked yet
        signals.start("Met Willem.", "Met wie spreek ik?")
        await asyncio.sleep(0)
        agent.follow_register(chat)
        assert agent.register == "je"
        assert agent.phrase("ask_anything_else") == "Wil je verder nog iets doorgeven?"
        assert '"je"' in agent._current_instructions()

    async def test_formal_caller_stays_formal(self):
        signals = InformalWhen()
        agent = Voicemail(signals=(signals,))
        signals.start("Jan de Koning.", "Met wie spreek ik?")
        await asyncio.sleep(0)
        agent.follow_register(ctx(("assistant", "Met wie spreek ik?"), ("user", "Jan de Koning.")))
        assert agent.phrase("ask_anything_else") == "Wilt u verder nog iets doorgeven?"


class TestChooseFiller:
    def test_one_of_the_phrases_never_the_same_twice(self):
        chat = ctx(("user", "Wat was mijn nummer?"))
        assert choose_filler(chat, NL) in NL.fillers.phrases
        for previous in NL.fillers.phrases:
            for _ in range(20):
                assert choose_filler(chat, NL, avoid=previous) != previous

    def test_none_when_wrapping_up_or_agent_speaks_first(self):
        assert choose_filler(ctx(("user", "Nee hoor, doei.")), NL, closing=True) is None
        assert choose_filler(ctx(("user", "Nee hoor, doei.")), NL, closing=None) in NL.fillers.phrases
        assert choose_filler(ctx(("user", "Jan."), ("assistant", "En uw nummer?")), NL) is None
        assert choose_filler(llm.ChatContext(), NL) is None


class TestWithFiller:
    @staticmethod
    async def source(delay: float):
        await asyncio.sleep(delay)
        yield "Prima."

    async def test_fast_reply_gets_no_filler(self):
        out = [c async for c in with_filler(self.source(0.01), "Hmhm.", after=0.2)]
        assert out == ["Prima."]

    async def test_slow_reply_gets_filler_first_as_own_segment(self):
        out = [c async for c in with_filler(self.source(0.2), "Hmhm.", after=0.01)]
        assert out[0] == "Hmhm." and isinstance(out[1], FlushSentinel) and out[2] == "Prima."

    async def test_filler_chosen_only_when_due(self):
        chosen: list[str] = []

        def late() -> str | None:
            chosen.append("asked")
            return None  # e.g. the caller turned out to be saying goodbye

        assert [c async for c in with_filler(self.source(0.01), late, after=0.2)] == ["Prima."]
        assert chosen == []
        assert [c async for c in with_filler(self.source(0.05), late, after=0.01)] == ["Prima."]
        assert chosen == ["asked"]

    async def test_no_filler_given(self):
        out = [c async for c in with_filler(self.source(0.05), None, after=0.01)]
        assert out == ["Prima."]


def test_clean_history_drops_the_filler_phrases():
    # A filler is spoken as part of the reply, so it lands in the history; the model would copy it
    cleaned = clean_history(ctx(("assistant", "Een moment. Even kijken. En uw nummer?")), NL.fillers.phrases)
    assert [item.text_content for item in cleaned.items] == ["En uw nummer?"]
    assert last_exchange(ctx(("assistant", "Ogenblikje. Klopt dat?"), ("user", "Ja.")), NL.fillers.phrases) == (
        "Klopt dat?",
        "Ja.",
    )


def test_clean_history_cleans_only_agent_lines():
    cleaned = clean_history(ctx(("assistant", "[thoughtfully] Hmhm. En uw nummer?"), ("user", "Hmm, 06.")))
    texts = [item.text_content for item in cleaned.items]
    assert texts == ["En uw nummer?", "Hmm, 06."]


def test_last_exchange_joins_caller_turns_since_the_agent_spoke():
    chat = ctx(("assistant", "[thoughtfully] Hmhm. Met wie spreek ik?"), ("user", "Met Jan."), ("user", "De Vries."))
    assert last_exchange(chat) == ("Met wie spreek ik?", "Met Jan. De Vries.")
    assert last_exchange(ctx(("user", "Hallo?"))) == ("", "Hallo?")
    assert last_exchange(ctx(("user", "Jan."), ("assistant", "En uw nummer?"))) == ("", "")
