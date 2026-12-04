"""Conversation helpers: form of address, goodbye words, filler choice and timing, history cleaning."""

import asyncio

from livekit.agents import llm
from livekit.agents.types import FlushSentinel

from voicebot.chat import clean_history
from voicebot.fillers import FILLER_DEFAULT, FILLER_LONG_TURN, FILLER_QUESTION, choose_filler, with_filler
from voicebot.text.caller import CLOSING_WORDS, informal_caller
from voicemail.agent import Voicemail


def ctx(*items: tuple[str, str]) -> llm.ChatContext:
    chat = llm.ChatContext()
    for role, text in items:
        chat.add_message(role=role, content=text)
    return chat


class TestRegister:
    def test_full_name_stays_formal(self):
        assert not informal_caller("Ja, Jan de Koning ben ik. Hallo.", first_turn=True)

    def test_first_name_only_is_informal(self):
        assert informal_caller("Ja, met, uh, Willem.", first_turn=True)

    def test_first_name_only_counts_on_first_turn_only(self):
        assert not informal_caller("Willem.", first_turn=False)

    def test_je_to_the_agent_is_informal(self):
        assert informal_caller("Kun je dat herhalen?", first_turn=False)
        assert informal_caller("Ja hoor, doei.", first_turn=False)

    def test_generic_je_is_not(self):
        assert not informal_caller("Dan weet je het niet meer.", first_turn=False)

    def test_agent_switches_once_and_for_all(self):
        agent = Voicemail()
        assert agent.phrase("ask_anything_else") == "Wilt u verder nog iets doorgeven?"
        agent.follow_register(ctx(("user", "Met Willem.")))
        assert agent.register == "je"
        assert agent.phrase("ask_anything_else") == "Wil je verder nog iets doorgeven?"
        assert '"je"' in agent._current_instructions()


class TestClosingWords:
    def test_goodbyes(self):
        for text in ("Ja, hoor, is goed, hoor. Doei .", "Nee hoor, dank je wel.", "Dat was het."):
            assert CLOSING_WORDS.search(text), text

    def test_not_goodbyes(self):
        for text in ("Ja, klopt.", "Oma is zaterdag jarig.", "Daglicht"):
            assert not CLOSING_WORDS.search(text), text


class TestChooseFiller:
    def test_by_what_the_caller_said(self):
        assert choose_filler(ctx(("user", "Wat was mijn nummer?"))) == FILLER_QUESTION
        assert choose_filler(ctx(("user", "Ja, klopt."))) == FILLER_DEFAULT
        story = "de kamer was vies toen we terugkwamen, overal modder en zand en de dozen stonden er nog. Oké?"
        assert choose_filler(ctx(("user", story))) == FILLER_LONG_TURN

    def test_none_when_wrapping_up_or_agent_speaks_first(self):
        assert choose_filler(ctx(("user", "Nee hoor, doei."))) is None
        assert choose_filler(ctx(("user", "Jan."), ("assistant", "En uw nummer?"))) is None
        assert choose_filler(llm.ChatContext()) is None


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

    async def test_no_filler_given(self):
        out = [c async for c in with_filler(self.source(0.05), None, after=0.01)]
        assert out == ["Prima."]


def test_clean_history_cleans_only_agent_lines():
    cleaned = clean_history(ctx(("assistant", "[thoughtfully] Hmhm. En uw nummer?"), ("user", "Hmm, 06.")))
    texts = [item.text_content for item in cleaned.items]
    assert texts == ["En uw nummer?", "Hmm, 06."]
