"""A goodbye ends the caller's turn at once.

LiveKit's turn detector rates a short goodbye ("Ja, doei.") as unfinished now and then (0.10 against a threshold of
0.15), and the agent then waits the session's full maximum delay (5 s, there for callers who pause halfway through a
phone number) before it answers. The "closing" signal knows within half a second that the caller is wrapping up:
when it says so while LiveKit is still waiting, the wait is cut short and the turn goes the normal way (with
on_user_turn_completed and the agent's reply), only sooner.

LiveKit has no call to end a pending wait, so this lowers the maximum delay for a moment and commits the turn
(both public calls), then puts the delay back.
"""

import asyncio

from livekit.agents import AgentSession, ConversationItemAddedEvent, UserInputTranscribedEvent, llm
from loguru import logger

from voicebot.agent import VoiceAgent

# The maximum delay while the turn is committed: no wait left, as the caller stopped talking well before
QUICK_DELAY = 0.5
# How long to wait for the "closing" answer; a later answer is of no use: the turn has ended by then
SIGNAL_WAIT = 1.5
# A commit that takes longer than this has gone wrong; the delay is put back regardless
COMMIT_WAIT = 2.0


def end_turn_on_goodbye(session: AgentSession, agent: VoiceAgent, max_delay: float) -> None:
    """Watch the caller's transcripts: when the newest words are a goodbye and LiveKit is still deciding whether the
    turn is over, end the turn now. `max_delay` is the session's normal maximum endpointing delay."""
    heard: list[str] = []  # final transcripts of the caller's turn that has not been committed yet

    @session.on("conversation_item_added")
    def on_item(ev: ConversationItemAddedEvent) -> None:
        if isinstance(ev.item, llm.ChatMessage) and ev.item.role == "user":
            heard.clear()  # the turn was committed

    @session.on("user_input_transcribed")
    def on_transcript(ev: UserInputTranscribedEvent) -> None:
        if ev.is_final and ev.transcript.strip():
            heard.append(ev.transcript.strip())
            asyncio.create_task(end_if_goodbye(list(heard)))

    async def end_if_goodbye(said: list[str]) -> None:
        # The caller's words as the turn will be: same text and context as the agent classifies, so the answer is
        # asked once and reused
        chat_ctx = agent.chat_ctx.copy()
        chat_ctx.add_message(role="user", content=" ".join(said))
        if not await agent.wait_caller_signal("closing", within=SIGNAL_WAIT, chat_ctx=chat_ctx):
            return
        # Only while LiveKit is still waiting: not after the turn was committed (the agent is thinking or speaking,
        # or `heard` was cleared), nor when the caller said more since or is talking again
        if heard != said or session.agent_state != "listening" or session.user_state == "speaking":
            return
        logger.info("goodbye: turn ended without waiting ({!r})", " ".join(said))
        session.update_options(endpointing_opts={"max_delay": QUICK_DELAY})
        try:
            # The final transcript is already in: don't wait for another one
            await asyncio.wait_for(session.commit_user_turn(transcript_timeout=0.1), COMMIT_WAIT)
        except Exception as err:  # noqa: BLE001 - worst case the turn ends after the normal wait, as before
            logger.warning("goodbye: committing the turn failed: {!r}", err)
        finally:
            session.update_options(endpointing_opts={"max_delay": max_delay})
