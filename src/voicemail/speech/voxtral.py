"""Mistral Voxtral speech: realtime transcription for STT, a Voxtral voice for TTS (MISTRAL_* settings)."""

import os
import re

from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, stt, tts, vad
from livekit.agents.types import NOT_GIVEN, NotGivenOr
from livekit.agents.utils import is_given
from livekit.plugins import mistralai

from voicebot.locale import Locale

# The end of a sentence, once the next word has begun: "zit. Wilt" (not "3.5", nor "zit." before more arrives)
SENTENCE_END = re.compile(r"[.!?…]+(?=\s)")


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


def complete_sentences(text: str) -> tuple[str, str]:
    """`text` split into its complete sentences and the rest: ("Goed. En wat is uw", ...) -> ("Goed.", " En wat
    is uw"). ("", text) when no sentence has ended yet."""
    ends = list(SENTENCE_END.finditer(text))
    if not ends:
        return "", text
    cut = ends[-1].end()
    return text[:cut], text[cut:]


class _SentenceStream(mistralai.tts.SynthesizeStream):
    """Voxtral's realtime stream, fed whole sentences only. Fed word by word (as the LLM writes), Voxtral starts
    speaking before it sees where the sentence ends, and the ends of sentences sounded flat: no fall at the end.
    Listening tests (7 Dec) picked a whole sentence at once every time over word by word."""

    _held = ""  # text of a sentence that hasn't ended yet

    def push_text(self, token: str) -> None:
        ready, self._held = complete_sentences(self._held + token)
        if ready:
            super().push_text(ready)

    def flush(self) -> None:
        # The end of the reply, or of a filler: whatever is held is all there is of that sentence
        if self._held:
            super().push_text(self._held)
            self._held = ""
        super().flush()


class _VoxtralTTS(mistralai.TTS):
    def stream(self, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS) -> tts.SynthesizeStream:
        return _SentenceStream(tts=self, conn_options=conn_options)


def voxtral(lang: Locale, vad_model: vad.VAD) -> tuple[stt.STT, tts.TTS]:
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
    voice = _VoxtralTTS(
        model=os.environ.get("MISTRAL_TTS_MODEL", "voxtral-mini-tts-3"),
        # Voxtral has no language setting: the voice sets the language, so it must match the language pack
        # (voice_3145 "Lotte" for nl)
        voice=os.environ["MISTRAL_VOICE_ID"],
        # Realtime: one open connection, sentence by sentence (_SentenceStream) while the LLM is still writing
        use_realtime=True,
    )
    return recognition, voice
