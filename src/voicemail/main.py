"""The voicemail's LiveKit worker: speech, model and turn-taking settings, and the start of each call."""

import asyncio
import os
from pathlib import Path

from livekit.agents import AgentServer, APIConnectOptions, JobContext, UserStateChangedEvent, inference
from livekit.agents.voice.agent_session import AgentSession, SessionConnectOptions
from livekit.plugins import elevenlabs, openai, silero

from voicebot.logs import log_to_file
from voicemail.agent import Voicemail

LOG_FILE = Path("logs/agent.log")

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    log_to_file(LOG_FILE)
    vad = silero.VAD.load()
    agent = Voicemail()
    # Speech in and out in the language of the agent's language pack, so recognition, voice and the word lists the
    # code listens for always agree
    language = agent.lang.code
    session = AgentSession(
        stt=elevenlabs.STT(
            model=os.environ["ELEVEN_STT_MODEL"],
            language_code=language,
            # Scribe closes a segment when it predicts the caller is done (context, not just silence), so a pause
            # halfway through a phone number does not cut them off. The default ('manual') waits for the local
            # VAD, which sometimes misses soft speech; the turn then stalls until the caller speaks again.
            commit_strategy="turn_prediction",
            # Local VAD guards against Scribe's forced commits during long speech (~36 s)
            vad=vad,
        ),
        # Qwen on vLLM: OPENAI_BASE_URL=http://<gpu-host>:8000/v1, OPENAI_API_KEY=EMPTY, LLM_MODEL=qwen
        llm=openai.LLM(model=os.environ["LLM_MODEL"], temperature=0.3),
        # A hung LLM request is retried after 4 s of silence from the endpoint, at once, instead of after LiveKit's
        # default 10 s + 2 s pause: one stuck request cost 20 s of silence. Same model, no fallback.
        conn_options=SessionConnectOptions(
            llm_conn_options=APIConnectOptions(max_retry=2, retry_interval=0.0, timeout=4.0),
        ),
        tts=elevenlabs.TTS(
            model=os.environ["ELEVEN_TTS_MODEL"],
            language=language,
            voice_id=os.environ["ELEVEN_VOICE_ID"],
        ),
        vad=vad,
        # A caller silent this long gets asked whether they are still there (or, after "nog iets?", is done);
        # see Voicemail.on_silence
        user_away_timeout=8.0,
        turn_handling={
            # The local audio model (v1-mini, Dutch supported): without a version it picks LiveKit Cloud's model in
            # dev/console mode, which needs LiveKit Cloud credentials we don't have
            "turn_detection": inference.TurnDetector(version="v1-mini"),
            # Callers pause halfway through a phone number; give the turn detector room before it cuts them off
            "endpointing": {"max_delay": 5.0},
            # A single word ("ja", "hè", or a phantom "Ja." the STT hears right after a turn) doesn't cut the
            # agent off; real barge-in takes two words or more
            "interruption": {"min_words": 2},
        },
    )

    @session.on("user_state_changed")
    def on_user_state(ev: UserStateChangedEvent) -> None:
        # A silent line never just sits there: ask whether the caller is still there, or wrap up
        if ev.new_state == "away":
            asyncio.create_task(agent.on_silence())

    async def save_on_shutdown(_reason: str) -> None:
        # Caller hung up after the message was noted but before finish: still keep the message
        agent.save_pending()

    ctx.add_shutdown_callback(save_on_shutdown)
    await session.start(agent=agent, room=ctx.room)
