"""Choosing the speech provider, and what the Voxtral STT tells the turn detector."""

import pytest
from livekit.plugins import silero

from voicebot.locale.nl import NL
from voicemail.speech import speech, speech_provider


@pytest.fixture
def voxtral_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPEECH_PROVIDER", "voxtral")
    monkeypatch.setenv("MISTRAL_API_KEY", "test")
    monkeypatch.setenv("MISTRAL_VOICE_ID", "voice_3145")


def test_unknown_provider_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPEECH_PROVIDER", "whisper")
    with pytest.raises(ValueError, match="SPEECH_PROVIDER"):
        speech_provider()


def test_elevenlabs_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPEECH_PROVIDER", raising=False)
    assert speech_provider() == "elevenlabs"


async def test_voxtral_transcripts_carry_the_language(voxtral_env: None) -> None:
    # Without a language on its transcripts, the turn detector uses its English threshold
    recognition, _ = speech(NL, silero.VAD.load())
    stream = recognition.stream()
    try:
        assert stream._detected_language == "nl"
    finally:
        await stream.aclose()


def test_voxtral_gets_the_speech_hints(voxtral_env: None) -> None:
    recognition, _ = speech(NL, silero.VAD.load())
    assert recognition._opts.context_bias == list(NL.speech_hints)
