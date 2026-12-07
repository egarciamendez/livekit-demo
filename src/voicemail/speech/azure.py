"""Azure AI Speech: continuous recognition for STT, a neural voice for TTS. The plugin reads AZURE_SPEECH_KEY and
AZURE_SPEECH_REGION itself; AZURE_VOICE names the voice."""

import os
from xml.sax.saxutils import escape

from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, stt, tts
from livekit.agents.types import NOT_GIVEN
from livekit.plugins import azure

from voicebot.locale import Locale

# Azure closes a segment after this much silence (its default is about 500 ms too, but set it so the choice is
# visible). LiveKit's turn detector, not this, decides whether the turn is over: a short segment only means the
# transcript of a pause halfway through a phone number arrives early, and the detector then waits for more.
SILENCE_MS = 500


class _EscapedTTS(azure.TTS):
    """Azure TTS that escapes the text before the plugin puts it into SSML. The plugin inserts it as is, so a reply
    with "&" or "<" in it ("Jansen & Zn") is broken SSML and is not spoken at all."""

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return super().synthesize(escape(text), conn_options=conn_options)


def azure_speech(lang: Locale) -> tuple[stt.STT, tts.TTS]:
    recognition = azure.STT(
        # Azure wants the full tag ("nl-NL"); it labels each transcript with it, and the turn detector reads "nl"
        language=lang.tag,
        # Words to expect, as with Voxtral's context bias: "nul zes", "terugbellen"
        phrase_list=list(lang.speech_hints) or NOT_GIVEN,
        segmentation_silence_timeout_ms=SILENCE_MS,
    )
    # No streaming synthesis: LiveKit hands the voice the reply one sentence at a time, so each sentence is spoken
    # knowing where it ends (what Voxtral needed _SentenceStream for)
    voice = _EscapedTTS(
        # The voice must match the language pack: nl-NL-FennaNeural, nl-NL-ColetteNeural, nl-NL-MaartenNeural
        voice=os.environ["AZURE_VOICE"],
        language=lang.tag,
    )
    return recognition, voice
