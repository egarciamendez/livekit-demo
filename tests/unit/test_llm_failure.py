"""A model that gives no answer (retries included) never leaves the line dead: code speaks instead.
Text-only session; the model is replaced by one that always fails, so no endpoint is needed."""

import json

import pytest
from livekit.agents import Agent, AgentSession, APIConnectionError, llm
from livekit.plugins import openai

from voicemail import store
from voicemail.agent import Voicemail
from voicemail.phrases import GREETING, REGISTERS

U = REGISTERS["u"]


@pytest.fixture
async def call(tmp_path, monkeypatch):
    async def failing_llm_node(*_args, **_kwargs):
        raise APIConnectionError("failed to generate LLM completion after 3 attempts")
        yield  # an async generator, like the real node

    monkeypatch.setattr(Agent.default, "llm_node", failing_llm_node)
    monkeypatch.setattr(store, "MESSAGES", tmp_path / "messages.jsonl")
    history = llm.ChatContext()
    history.add_message(role="assistant", content=GREETING)
    history.add_message(role="user", content="Ja, Jan de Koning ben ik.")
    history.add_message(role="assistant", content="Even controleren: Jan de Koning, op 0652015182. Klopt dat?")
    # The model is never reached; it only has to exist for the session to generate replies
    async with AgentSession(llm=openai.LLM(model="none", api_key="none")) as session:
        agent = Voicemail(chat_ctx=history)
        await session.start(agent)
        yield session, agent, tmp_path / "messages.jsonl"


def said(result) -> list[str]:
    return [e.item.text_content for e in result.events if e.type == "message" and e.item.role == "assistant"]


async def test_first_failure_asks_to_repeat(call):
    session, agent, _ = call
    result = await session.run(user_input="Ja, dat is helemaal goed.")
    assert said(result) == [U["llm_failed"]]
    assert not agent.finished


async def test_second_failure_in_a_row_ends_the_call_and_saves(call):
    session, agent, messages = call
    await session.run(user_input="Ja, dat is helemaal goed.")
    result = await session.run(user_input="Ja, klopt.")
    await session.current_speech.wait_for_playout() if session.current_speech else None
    assert agent.finished
    [record] = [json.loads(line) for line in messages.read_text().splitlines()]
    assert record["onvolledig"] and record["reden"] == "taalmodel gaf geen antwoord"
    assert record["transcript"] == ["Ja, Jan de Koning ben ik.", "Ja, dat is helemaal goed.", "Ja, klopt."]
    assert U["llm_failed"] not in said(result)


async def test_noted_message_is_saved_when_the_model_fails(call):
    session, agent, messages = call
    agent.pending = {"naam": "Jan de Koning", "telefoonnummer": "0652015182", "bericht": "De kraan lekt."}
    agent.turns_at_note = 1  # one caller turn when the message was noted
    await session.run(user_input="O ja, en het is dringend.")
    await session.current_speech.wait_for_playout() if session.current_speech else None
    [record] = [json.loads(line) for line in messages.read_text().splitlines()]
    assert record["bericht"] == "De kraan lekt." and record["aanvulling"] == "O ja, en het is dringend."
