"""A goodbye ends the caller's turn at once, but only while LiveKit is still waiting."""

import asyncio
from collections.abc import Callable

from livekit.agents import ConversationItemAddedEvent, UserInputTranscribedEvent, llm

from voicebot.turns import QUICK_DELAY, end_turn_on_goodbye

MAX_DELAY = 5.0


class FakeSession:
    def __init__(self) -> None:
        self.handlers: dict[str, Callable] = {}
        self.agent_state = "listening"
        self.user_state = "listening"
        self.max_delays: list[float] = []
        self.commits = 0

    def on(self, event: str) -> Callable:
        def register(handler: Callable) -> Callable:
            self.handlers[event] = handler
            return handler

        return register

    def update_options(self, *, endpointing_opts: dict) -> None:
        self.max_delays.append(endpointing_opts["max_delay"])

    def commit_user_turn(self, **_: object) -> asyncio.Future:
        self.commits += 1
        future = asyncio.get_running_loop().create_future()
        future.set_result("")
        return future

    def hear(self, text: str) -> None:
        self.handlers["user_input_transcribed"](UserInputTranscribedEvent(transcript=text, is_final=True))

    def commit(self, text: str) -> None:
        item = llm.ChatMessage(role="user", content=[text])
        self.handlers["conversation_item_added"](ConversationItemAddedEvent(item=item))


class FakeAgent:
    def __init__(self, closing: bool | None, delay: float = 0.0) -> None:
        self.chat_ctx = llm.ChatContext()
        self.closing, self.delay = closing, delay
        self.asked: list[str] = []

    async def wait_caller_signal(self, name: str, within: float, chat_ctx: llm.ChatContext) -> bool | None:
        self.asked.append(chat_ctx.items[-1].text_content)
        await asyncio.sleep(self.delay)
        return self.closing


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0.01)


async def test_goodbye_ends_the_turn_and_restores_the_delay() -> None:
    session, agent = FakeSession(), FakeAgent(closing=True)
    end_turn_on_goodbye(session, agent, MAX_DELAY)
    session.hear("Ja, doei.")
    await settle()
    assert session.commits == 1
    assert session.max_delays == [QUICK_DELAY, MAX_DELAY]


async def test_no_goodbye_leaves_the_turn_alone() -> None:
    session, agent = FakeSession(), FakeAgent(closing=False)
    end_turn_on_goodbye(session, agent, MAX_DELAY)
    session.hear("Nul zes, vijf twee")
    await settle()
    assert session.commits == 0 and session.max_delays == []


async def test_turn_already_committed_is_left_alone() -> None:
    session, agent = FakeSession(), FakeAgent(closing=True, delay=0.02)
    end_turn_on_goodbye(session, agent, MAX_DELAY)
    session.hear("Nee, dat was het.")
    session.commit("Nee, dat was het.")
    session.agent_state = "thinking"
    await asyncio.sleep(0.05)
    assert session.commits == 0


async def test_caller_talking_again_is_not_cut_off() -> None:
    session, agent = FakeSession(), FakeAgent(closing=True, delay=0.02)
    end_turn_on_goodbye(session, agent, MAX_DELAY)
    session.hear("Ja, doei.")
    session.user_state = "speaking"
    await asyncio.sleep(0.05)
    assert session.commits == 0


async def test_the_whole_pending_turn_is_classified() -> None:
    session, agent = FakeSession(), FakeAgent(closing=False)
    end_turn_on_goodbye(session, agent, MAX_DELAY)
    session.hear("Nee,")
    session.hear("dat was het.")
    await settle()
    assert agent.asked[-1] == "Nee, dat was het."
