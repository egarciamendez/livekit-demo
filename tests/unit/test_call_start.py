"""The call opens with the fixed greeting, before the caller says anything. Text-only session, no model needed."""

from livekit.agents import AgentSession

from voicemail.agent import Voicemail
from voicemail.phrases import GREETING


async def test_greeting_is_said_first():
    async with AgentSession() as session:
        await session.start(Voicemail())
        assert session.current_speech is not None, "nothing said at the start of the call"
        await session.current_speech.wait_for_playout()
        said = [item.text_content for item in session.history.items if item.type == "message"]
        assert said == [GREETING]
