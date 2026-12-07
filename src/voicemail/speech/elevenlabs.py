"""ElevenLabs speech: Scribe for STT, an ElevenLabs voice for TTS (ELEVEN_* settings)."""

import os

from livekit.agents import stt, tts, vad
from livekit.plugins import elevenlabs

from voicebot.locale import Locale


def elevenlabs_speech(lang: Locale, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
    recognition = elevenlabs.STT(
        model=os.environ["ELEVEN_STT_MODEL"],
        language_code=lang.code,
        # Scribe closes a segment when it predicts the caller is done (context, not just silence), so a pause
        # halfway through a phone number does not cut them off. The default ('manual') waits for the local
        # VAD, which sometimes misses soft speech; the turn then stalls until the caller speaks again.
        commit_strategy="turn_prediction",
        # Local VAD guards against Scribe's forced commits during long speech (~36 s)
        vad=vad_model,
    )
    voice = elevenlabs.TTS(
        model=os.environ["ELEVEN_TTS_MODEL"],
        language=lang.code,
        voice_id=os.environ["ELEVEN_VOICE_ID"],
    )
    return recognition, voice
