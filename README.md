# Voicemail

A Dutch AI voicemail on LiveKit Agents. It takes a message (name, phone number, message), reads name and number
back, confirms them, saves the message to `messages.jsonl` and ends the call. It runs in the terminal (console
mode), against a local `livekit-server --dev`, or behind SIP, without code changes.

## Setup

Needs Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
cp .env.example .env.local                               # then fill in the keys
uv sync
uv run --env-file .env.local src/agent.py download-files # once: VAD and turn-detector models
```

The app never reads `.env` files itself; everything comes from the process environment, here via `--env-file`.
`.env.local` is never committed.

## Running

```sh
uv run --env-file .env.local src/agent.py console   # talk to it via laptop mic and speakers, no server needed
uv run --env-file .env.local src/agent.py dev       # connect to LIVEKIT_URL (e.g. ws://localhost:7880)
```

Every run writes its log as JSON lines to `logs/agent.log`. Logs and saved messages hold callers' personal data and
are not committed.

## Configuration

See `.env.example` for every setting.

| Setting | What |
|---|---|
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Only for `dev` / `start`, not for `console` |
| `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `LLM_MODEL` | The LLM, on any OpenAI-compatible endpoint (OVHcloud AI Endpoints by default) |
| `SIGNAL_MODEL` | Fast model for the yes/no checks (goodbye, form of address, advice); default `LLM_MODEL` |
| `SPEECH_PROVIDER` | `elevenlabs` (default), `voxtral` (Mistral) or `azure`: who does speech in and out |
| `ELEVEN_*` | ElevenLabs key, STT and TTS models, voice |
| `MISTRAL_*` | Mistral key, STT and TTS models, voice |
| `AZURE_*` | Azure AI Speech key and region, voice |

### Speech providers

`SPEECH_PROVIDER` picks STT and TTS together (`src/voicemail/speech/`, one module per provider). The language always comes from the agent's
language pack (`src/voicebot/locale`), so recognition, voice and the word lists the code listens for agree.

- **ElevenLabs**: Scribe for STT, which predicts the end of a turn itself; `eleven_v4_turbo` for TTS. The faster
  of the two in tests (transcript about 0.75 s after the caller stops) and the more accurate.
- **Voxtral**: `voxtral-mini-transcribe-realtime-3` and `voxtral-mini-tts-3`. Voxtral TTS has no language setting:
  the voice sets the language, so `MISTRAL_VOICE_ID` must match the language pack (`voice_3145`, Lotte, is the
  only Dutch voice). The local VAD closes each segment, and the language pack's `speech_hints` ("nul zes", …) are
  passed as context bias. Transcripts take about 1.2–1.8 s after the caller stops. The TTS gets the reply one
  whole sentence at a time: fed word by word, the ends of sentences sounded flat. It starts speaking about 1 s
  after the first sentence is in.
- **Azure**: Azure AI Speech, key and region in `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`. STT gets the full
  language tag (`nl-NL`) and the language pack's `speech_hints` as its phrase list; Azure closes each segment after
  500 ms of silence and the turn detector decides whether the turn is over. TTS takes a neural voice
  (`AZURE_VOICE`, e.g. `nl-NL-FennaNeural`) that must match the language pack. Azure TTS doesn't stream, so LiveKit
  hands it the reply one sentence at a time. The text is XML-escaped first: the plugin puts it into SSML as it is,
  and a reply with `&` in it would not be spoken. Not yet tested on a live call.

Turn detection is LiveKit's local `v1-mini` model and barge-in is plain VAD for every provider: nothing goes to
LiveKit Cloud.

## How a call goes

The LLM runs the conversation, including reading name and number back in its own words; code owns every way out:

- `note_message` refuses an invalid number, and a number the agent hasn't read back. Code takes the message verbatim
  from the transcript (the LLM only quotes its first words), speaks the LLM's one-line reaction (dropped if it looks
  like advice or a promise), notes urgency and asks whether there is anything else.
- `finish` saves (with any addition), says the fixed goodbye and hangs up. A caller who says goodbye before giving a
  message is saved as a callback request; silence after "nog iets?" or the caller hanging up saves the message too.
- `give_up` is for a caller who can't be understood; it saves what is known plus the transcript.

A hard cap on caller turns takes the `give_up` path from code if the LLM keeps looping. The agent never gives
advice: the prompt forbids it, and code refuses to speak a reaction that looks like advice. A goodbye that the turn
detector takes for unfinished ends the turn at once instead of after the 5 s maximum wait.

## Layout

| Path | What |
|---|---|
| `src/agent.py` | Entry point |
| `src/voicemail/` | The voicemail: worker setup (`main.py`), speech providers (`speech/`), agent and tools, prompt (`prompts/nl.md`), fixed phrases, message store |
| `src/voicebot/` | Generic voice-agent parts: speakable replies, fillers while the LLM is slow, yes/no signals, turn handling, language packs (`locale/`) |
| `scripts/filler_samples.py` | Speak filler candidates with the ElevenLabs voice, to compare them by ear |
| `tests/unit/` | Fast tests, no network |
| `tests/scenarios/` | Scripted callers against the real prompt and LLM, text only |

## Tests

```sh
uv run pytest                                  # unit tests
uv run pytest -m scenario                      # scenario tests: call the real LLM, need .env.local
SCENARIO_RUNS=5 uv run pytest -m scenario      # each scenario 5 times: the model is not deterministic
```

House rule: a Python module stays under about 300 lines (`tests/test_module_size.py`).
