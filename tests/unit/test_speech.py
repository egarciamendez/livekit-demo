"""Choosing the speech provider, and what the Voxtral STT tells the turn detector."""

import pytest
from livekit.plugins import mistralai, silero

from voicebot.locale.nl import NL
from voicemail.speech import _SentenceStream, complete_sentences, speech, speech_provider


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


@pytest.mark.parametrize(
    ("text", "ready", "rest"),
    [
        ("Goed. En wat is uw", "Goed.", " En wat is uw"),
        ("Goed. En wat is uw telefoonnummer?", "Goed.", " En wat is uw telefoonnummer?"),  # last end: next word?
        ("Goed. En wat is uw telefoonnummer? ", "Goed. En wat is uw telefoonnummer?", " "),
        ("Dat is 3.5 meter", "", "Dat is 3.5 meter"),
        ("Even kijken… Ja", "Even kijken…", " Ja"),
        ("", "", ""),
    ],
)
def test_complete_sentences(text: str, ready: str, rest: str) -> None:
    assert complete_sentences(text) == (ready, rest)


def test_voxtral_gets_whole_sentences(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(mistralai.tts.SynthesizeStream, "push_text", lambda self, text: sent.append(text))
    monkeypatch.setattr(mistralai.tts.SynthesizeStream, "flush", lambda self: sent.append("<flush>"))
    stream = object.__new__(_SentenceStream)  # no connection: only what reaches Voxtral is checked
    for token in ["Ik geef", " door dat", " het dringend", " is.", " Wilt u", " verder nog", " iets", " doorgeven?"]:
        stream.push_text(token)
    stream.flush()
    assert sent == ["Ik geef door dat het dringend is.", " Wilt u verder nog iets doorgeven?", "<flush>"]
