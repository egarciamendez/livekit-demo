"""Speech in and out (STT and TTS), from the provider SPEECH_PROVIDER names: "elevenlabs" (default), "voxtral"
(Mistral) or "azure". Each provider reads its own settings from the environment; the language comes from the agent's
language pack, so recognition, voice and the word lists the code listens for always agree."""

import importlib
import os

from livekit.agents import stt, tts, vad

from voicebot.locale import Locale

PROVIDERS = ("elevenlabs", "voxtral", "azure")


def speech_provider() -> str:
    """The provider SPEECH_PROVIDER names; an unknown name stops the worker rather than guess."""
    provider = os.environ.get("SPEECH_PROVIDER", "elevenlabs").strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"SPEECH_PROVIDER={provider!r}; use one of {', '.join(PROVIDERS)}")
    return provider


def load_speech_plugin() -> None:
    """Import the chosen provider's LiveKit plugin. Call at import time: LiveKit registers a plugin when it is first
    imported and refuses unless that happens on the main thread, which a job's entrypoint is not."""
    importlib.import_module(f"voicemail.speech.{speech_provider()}")


def speech(lang: Locale, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
    """STT and TTS of the chosen provider, in the language of `lang`. Each provider's plugin is imported only when
    it is the one in use; in the worker, load_speech_plugin has imported it already."""
    match speech_provider():
        case "voxtral":
            from voicemail.speech.voxtral import voxtral

            return voxtral(lang, vad_model)
        case "azure":
            from voicemail.speech.azure import azure_speech

            return azure_speech(lang)
        case _:
            from voicemail.speech.elevenlabs import elevenlabs_speech

            return elevenlabs_speech(lang, vad_model)
