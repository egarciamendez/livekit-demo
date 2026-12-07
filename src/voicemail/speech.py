"""Speech in and out (STT and TTS), from the provider SPEECH_PROVIDER names: "elevenlabs" (default) or "voxtral"
(Mistral). Each provider reads its own settings from the environment; the language comes from the agent's
language pack, so recognition, voice and the word lists the code listens for always agree."""

import os

from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, stt, tts, vad
from livekit.agents.types import NOT_GIVEN, NotGivenOr
from livekit.agents.utils import is_given
from livekit.plugins import elevenlabs, mistralai

from voicebot.locale import Locale

PROVIDERS = ("elevenlabs", "voxtral")


def speech_provider() -> str:
    """The provider SPEECH_PROVIDER names; an unknown name stops the worker rather than guess."""
    provider = os.environ.get("SPEECH_PROVIDER", "elevenlabs").strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"SPEECH_PROVIDER={provider!r}; use one of {', '.join(PROVIDERS)}")
    return provider


def speech(lang: Locale, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
    """STT and TTS of the chosen provider, in the language of `lang`."""
    if speech_provider() == "voxtral":
        return _voxtral(lang, vad_model)
    return _elevenlabs(lang.code, vad_model)


def _elevenlabs(language: str, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
    recognition = elevenlabs.STT(
        model=os.environ["ELEVEN_STT_MODEL"],
        language_code=language,
        # Scribe closes a segment when it predicts the caller is done (context, not just silence), so a pause
        # halfway through a phone number does not cut them off. The default ('manual') waits for the local
        # VAD, which sometimes misses soft speech; the turn then stalls until the caller speaks again.
        commit_strategy="turn_prediction",
        # Local VAD guards against Scribe's forced commits during long speech (~36 s)
        vad=vad_model,
    )
    voice = elevenlabs.TTS(
        model=os.environ["ELEVEN_TTS_MODEL"],
        language=language,
        voice_id=os.environ["ELEVEN_VOICE_ID"],
    )
    return recognition, voice


class _VoxtralSTT(mistralai.STT):
    """Voxtral STT that labels every transcript with the language it was given. The plugin sends the language to the
    server but labels transcripts with none ("language": null), and without one LiveKit's turn detector falls back
    to its English threshold (0.25 instead of 0.15 for Dutch): "Ja, dat klopt." at 0.16 then waited 5 s."""

    def stream(
        self,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> mistralai.stt.SpeechStream:
        if not is_given(language) and self._opts.language:
            language = str(self._opts.language)
        return super().stream(language=language, conn_options=conn_options)


def _voxtral(lang: Locale, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
    # Both read MISTRAL_API_KEY themselves
    recognition = _VoxtralSTT(
        model=os.environ.get("MISTRAL_STT_MODEL", "voxtral-mini-transcribe-realtime-3"),
        language=lang.code,
        # Words to expect: without them "nul zes" came out as "Nozes" and "Nou, ze is"
        context_bias=list(lang.speech_hints) or NOT_GIVEN,
        # The local VAD closes each segment, so its transcript arrives soon after the caller stops; LiveKit's turn
        # detector then decides whether the turn is over. Voxtral's own server-side turn detection (which a VAD
        # replaces) waited 1.8-3.3 s before each final transcript, on top of the turn detector.
        vad=vad_model,
    )
    voice = mistralai.TTS(
        model=os.environ.get("MISTRAL_TTS_MODEL", "voxtral-mini-tts-3"),
        # Voxtral has no language setting: the voice sets the language, so it must match the language pack
        # (voice_3145 "Lotte" for nl)
        voice=os.environ["MISTRAL_VOICE_ID"],
        # Speak while the LLM is still writing, instead of one request per finished sentence
        use_realtime=True,
    )
    return recognition, voice
