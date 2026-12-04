"""Dutch AI voicemail — a minimal LiveKit Agents demo.

Takes a message (name, phone number, message), confirms it, saves it to messages.jsonl
and ends the call. Runs in the terminal (console mode), against a local `livekit-server --dev`,
or behind SIP later, without code changes.

    uv run agent.py download-files   # once: VAD + turn-detector models
    uv run agent.py console          # talk to it via laptop mic/speakers, no server needed
    uv run agent.py dev              # connect to LIVEKIT_URL (e.g. ws://localhost:7880)

Configuration comes only from the process environment (LIVEKIT_*,
OPENAI_BASE_URL, OPENAI_API_KEY, LLM_MODEL, ELEVEN_API_KEY). The app never reads .env files itself.
Every run writes its log as JSON lines to logs/agent.log.

Flow control is split between prompt and code: the LLM runs the conversation, including reading name and number
back in its own words, but code owns every way out:
  note_message — refuses an invalid number, and a number the agent hasn't read back to the caller; code takes the
                 message verbatim from the transcript (the LLM only quotes its first words, which keeps this turn
                 fast), speaks the LLM's one-line reaction (dropped if it looks like advice or a promise), notes
                 urgency and asks whether there is anything else
  finish       — saves (with any addition), says the fixed goodbye and hangs up; a caller who says goodbye
                 before giving a message is saved as a callback request; silence after
                 "nog iets?" or the caller hanging up saves the message too
  give_up      — the caller can't be understood; saves what is known plus the transcript
A hard cap on user turns takes the give_up path from code if the LLM keeps looping anyway.
The agent never gives advice: the prompt forbids it, and code refuses to speak a reaction that looks like advice.
"""

import asyncio
import json
import logging
import os
import re
from collections.abc import AsyncIterable, AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from livekit import api
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    APIConnectOptions,
    JobContext,
    ModelSettings,
    RunContext,
    StopResponse,
    ToolError,
    UserStateChangedEvent,
    cli,
    function_tool,
    get_job_context,
    llm,
)
from livekit.agents.types import FlushSentinel
from livekit.agents.voice import SpeechHandle
from livekit.agents.voice.agent_session import SessionConnectOptions
from livekit.agents.voice.generation import update_instructions as set_instructions
from livekit.api.twirp_client import ServerError
from livekit.plugins import elevenlabs, openai, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel
from loguru import logger

from spoken import DIGITS, speakable_stream

MESSAGES = Path("messages.jsonl")
LOG_FILE = Path("logs/agent.log")

# Safety net: after this many caller turns without a saved message, code ends the call
MAX_USER_TURNS = 14

INSTRUCTIONS = """Je bent de digitale voicemail van de familie Van Asperen. Je neemt alleen een bericht aan.
Doel: noteer naam, terugbelnummer en het bericht van de beller.

NOOIT ADVIES. Geef nooit advies, tips, instructies of suggesties over wat de beller moet doen, ook niet als het
dringend of gevaarlijk klinkt. Geef geen informatie en doe geen toezeggingen (niet wanneer er iemand komt of belt,
niet wat er gaat gebeuren). Vraagt de beller erom, zeg dan kort dat je alleen het bericht kunt doorgeven.

Toon: zakelijk, beleefd en rustig, in gewone spreektaal en korte zinnen.
- Je mag kort en natuurlijk zeggen hoe de situatie klinkt ("dat klinkt ernstig", "dat klinkt goed", "dat is niet
  de bedoeling"). Leef niet mee met de beller en troost niet: geen "wat naar voor u", "sterkte", "sorry", "helaas",
  "vervelend".
- Ga niet in op discussie, klachten of vragen over de inhoud. Zeg kort dat je alleen het bericht doorgeeft en ga
  verder met wat je nog nodig hebt.
{aanspreekvorm}
- Reageer op een antwoord met hooguit één kort woord en wissel af (bijvoorbeeld "prima", "goed", "fijn", "oké"),
  of stel meteen de volgende vraag. Gebruik niet steeds hetzelfde woord.
- Antwoord altijd met één korte alinea. Herhaal nooit je eigen zin.
- Vertel niet wat je aan het doen bent (dus niet "ik noteer nu..."); vraag gewoon.
- Stel open vragen zoals mensen dat doen, niet in formuliertaal.
- Vraag alleen naar wat nog ontbreekt, één vraag tegelijk.

Naam: verbetert de beller zichzelf terwijl hij of zij praat, neem dan de laatste versie. Twijfel je over één deel
van de naam, vraag dan kort alleen dat deel na, in plaats van de hele naam opnieuw te vragen.

Telefoonnummer: een Nederlands nummer heeft 10 cijfers en begint met 0 (of +31 met 9 cijfers erna).
Mist er een cijfer of is er één te veel, herhaal dan de cijfers die je wél hoorde en vraag of er iets ontbreekt.
Leg de regel van 10 cijfers alleen uit als dat niet helpt.

Als je iets niet (goed) verstaat:
- Past het antwoord niet bij je vraag, zeg dan dat je het niet goed verstond en stel je vraag opnieuw.
- Stel nooit twee keer letterlijk dezelfde vraag. Tweede poging: verander je aanpak. Vraag bij een nummer om het
  rustig in groepjes van twee te zeggen; vraag bij een naam om de achternaam te spellen. Noem nooit zelf een
  voorbeeldnummer.
- Hoogstens twee herhaalpogingen per gegeven. Lukt de naam daarna nog niet, noteer hem zoals je hem verstond en ga
  verder. Lukt het nummer daarna nog niet, of is de verbinding duidelijk te slecht: roep give_up aan.

Volgorde van afronden:
1. Zodra je naam en nummer hebt, lees ze allebei in één korte zin voor en vraag of het klopt, in de vorm
   "Even controleren: <naam>, op <nummer>. Klopt dat?". Noem altijd de naam én het nummer. Schrijf het nummer in
   cijfers, de naam zoals je hem verstond. Klopt iets niet, vraag alleen dat gegeven opnieuw en lees daarna opnieuw
   voor. Zeg niets bij een tool-aanroep: wat je dan zegt wordt niet uitgesproken.
2. Na de bevestiging vraag je waar het over gaat (als je dat nog niet weet). Vertelde de beller het bericht al
   eerder, gebruik dat dan.
3. Heb je het bericht, roep note_message aan. Dat neemt het bericht letterlijk over, zegt jouw korte reactie en
   vraagt of er nog iets bij moet; zeg er zelf niets bij.
4. Antwoordt de beller daarop: roep finish aan, met iets_toegevoegd = True als de beller nog iets toevoegde, en
   voorrang_gevraagd = True als de beller om voorrang, haast of prioriteit vraagt (zeg daar zelf niets over).
   Past het antwoord niet bij de vraag (de beller lijkt even met iemand anders te praten, of zegt alleen "hallo"
   of "hè"), vraag dan nog één keer kort of er verder nog iets bij moet, en roep daarna finish aan.
Neemt de beller afscheid voordat er een bericht is (bijvoorbeeld "doei" na het bevestigen van naam en nummer),
roep dan direct finish aan, met naam en nummer als je die hebt.
Zeg zelf nooit afscheid en bedank niet voor het bericht; finish en give_up doen dat."""

# Forms of address. The call starts formal ("u") and switches to "je" for good once the caller is informal: says
# "je"/"jij" to the agent, or gives only a first name. Prompt and every fixed sentence follow the switch.
REGISTERS = {
    "u": {
        "aanspreekvorm": (
            '- Zeg "u" tegen de beller.\n'
            '- Noem de naam van de beller niet in je antwoorden (dus niet "Fijn, Willem"): een voornaam past niet bij\n'
            '  "u", en meneer of mevrouw kun je niet weten. Alleen bij het voorlezen ter controle noem je de naam.'
        ),
        "goodbye": "Dank u wel, uw bericht is genoteerd. We bellen u zo snel mogelijk terug. Tot ziens.",
        "ask_anything_else": "Wilt u verder nog iets doorgeven?",
        "goodbye_silent": "Ik hoor u helaas niet meer. Belt u gerust nog eens. Tot ziens.",
        "goodbye_unclear": (
            "Het lukt me helaas niet goed u te verstaan. Ik heb genoteerd wat ik kon verstaan. "
            "Belt u gerust later nog eens. Tot ziens."
        ),
    },
    "je": {
        "aanspreekvorm": (
            '- De beller praat informeel, dus zeg "je" en "jij" tegen de beller, nooit "u" (ook "dank je", niet\n'
            '  "dank u").\n'
            "- Je mag de voornaam van de beller af en toe noemen, niet in elke zin. Bij het voorlezen ter controle\n"
            "  noem je de naam zoals de beller hem gaf."
        ),
        "goodbye": "Dank je wel, je bericht is genoteerd. We bellen je zo snel mogelijk terug. Dag!",
        "ask_anything_else": "Wil je verder nog iets doorgeven?",
        "goodbye_silent": "Ik hoor je helaas niet meer. Bel gerust nog eens. Dag!",
        "goodbye_unclear": (
            "Het lukt me helaas niet goed je te verstaan. Ik heb genoteerd wat ik kon verstaan. "
            "Bel gerust later nog eens. Dag!"
        ),
    },
}
NOTED_URGENT = "Ik zet erbij dat het dringend is."
NOTED_URGENT_DONE = "Ik heb erbij gezet dat het dringend is."

# The caller addressing the agent informally: "jij", "dank je", "heb je …", "hoi", "doei". Not "weet je": that is
# usually the generic "je" ("dan weet je het niet meer"), not said to the agent.
INFORMAL_ADDRESS = re.compile(
    r"\b(?:jij|jou|jouw|joh|hoi|doei|dank je|"
    r"(?:heb|hebt|kun|kan|wil|zou|hoor|snap|begrijp|spreek|zei|bedoel|ben) je)\b",
    re.IGNORECASE,
)
# Words around a name in an introduction: "Ja, met, uh, Jan." / "Hallo, u spreekt met Jan"
INTRO_WORDS = re.compile(
    r"\b(?:ja|nee|hallo|hoi|hey|goedemorgen|goedemiddag|goedenavond|dag|met|u|je|spreekt|dit|is|ik|ben|"
    r"uh+m*|uhm+|eh+m*)\b",
    re.IGNORECASE,
)


def informal_caller(text: str, first_turn: bool) -> bool:
    """Whether a caller turn shows an informal caller: "je" to the agent, or (first turn) only a first name."""
    if INFORMAL_ADDRESS.search(text):
        return True
    if first_turn:
        words = re.findall(r"[^\W\d_]+", INTRO_WORDS.sub(" ", text))
        return len(words) == 1 and words[0][:1].isupper()
    return False
# A silent caller (no message noted yet) is asked whether they are still there this many times, then the call ends
MAX_SILENCE_NUDGES = 2
SILENCE_NUDGE = (
    "De beller zegt al even niets. Vraag in één korte zin of de beller er nog is, of stel je laatste vraag nog eens "
    "in andere woorden."
)

# Filler sounds: when the LLM has produced nothing audible after FILLER_AFTER seconds, a filler is spoken first, so
# the caller knows the line is still open. Spoken by the same TTS voice, as its own short speech segment. Which one
# depends on what the caller just said (see choose_filler). Bracketed text is an ElevenLabs audio tag (delivery
# instruction, not read aloud); picked by ear on eleven_v4_turbo. Only for a real outlier, and never two caller
# turns in a row: with a slow endpoint, a filler on every reply sounds like a tic.
FILLER_AFTER = 2.5
FILLER_QUESTION = "[thinking] Hmm, even kijken…"
FILLER_LONG_TURN = "[thoughtfully] Hmhm."
FILLER_DEFAULT = "Hmhm."
# A caller winding down: no filler, the goodbye or next step is coming
CLOSING_WORDS = re.compile(r"\b(?:doei|dag|tot ziens|dat was het|dat is het|nee hoor|nee,? dank)\b", re.IGNORECASE)


def choose_filler(chat_ctx: llm.ChatContext) -> str | None:
    """The filler that fits what the caller just said, or None when a filler would sound odd: the agent speaks
    first (nothing new from the caller), or the caller is wrapping up."""
    last = chat_ctx.items[-1] if chat_ctx.items else None
    if not isinstance(last, llm.ChatMessage) or last.role != "user":
        return None
    text = (last.text_content or "").strip()
    if not text or CLOSING_WORDS.search(text):
        return None
    # A long turn first: a story that ends in "Oké?" is still a story, not a question
    if len(text.split()) >= 12:
        return FILLER_LONG_TURN
    if text.endswith("?"):
        return FILLER_QUESTION
    return FILLER_DEFAULT
# Code's last line of defence for "never advice": a reactie that looks like advice, an instruction or a promise is
# not spoken. The prompt is the first line; this catches what slips through.
ADVICE_PATTERN = re.compile(
    r"\b(?:u moet|moet u|u kunt|kunt u|u zou|zou u|probeer|zorg|draai|sluit|bel\b|belt u|doe\b|doet u|zet\b|zet u|ga |gaat u|raad|advies|"
    r"tip|beter\b|112|we komen|wij komen|komt er|komen eraan|beloof|vandaag nog|meteen|direct|"
    # Callback promises: only the fixed goodbye talks about calling back
    r"teruggebeld|terugbel|bellen u|belt u terug|contact met u|contact op|zo snel mogelijk|zo spoedig)",
    re.IGNORECASE,
)


# ElevenLabs audio tags ("[thoughtfully]") and filler sounds at the start of a reply ("Hmm… ", "Hmhm. ")
AUDIO_TAG = re.compile(r"\[[^\]\n]{1,40}\]\s*")
LEADING_FILLER = re.compile(r"^(?:(?:hm+(?:hm)?|uhm+|uh+)\b[.…,!]*\s*)+", re.IGNORECASE)


def without_fillers(text: str) -> str:
    """Text without audio tags and without filler sounds at its start."""
    return LEADING_FILLER.sub("", AUDIO_TAG.sub("", text).strip()).strip()


def spoken_reply(text: str) -> str:
    """What to speak of an LLM reply: one line of speech, each sentence once, no tags or fillers.

    Models sometimes repeat (part of) a reply, or lay it out like a form ("Naam: …" on its own line). Every line
    becomes a sentence, and a sentence already said in this reply is dropped.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    joined = " ".join(line if line[-1] in ".?!…:," else line + "." for line in lines)
    seen: set[str] = set()
    sentences: list[str] = []
    for sentence in re.split(r"(?<=[.?!…])\s+", joined):
        sentence = without_fillers(sentence)
        key = re.sub(r"\W+", " ", sentence.lower()).strip()
        if key and key not in seen:
            seen.add(key)
            sentences.append(sentence[:1].upper() + sentence[1:])
    return " ".join(sentences)


def clean_history(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    """A copy of the chat history without the filler sounds and audio tags in the agent's own lines.

    Fillers are spoken as part of a reply, so they land in the history; a model that sees them copies them into
    its own replies.
    """
    ctx = chat_ctx.copy()
    items: list[llm.ChatItem] = []
    for item in ctx.items:
        if isinstance(item, llm.ChatMessage) and item.role == "assistant":
            content = [without_fillers(part) if isinstance(part, str) else part for part in item.content]
            item = item.model_copy(update={"content": content})
        items.append(item)
    ctx.items = items
    return ctx


# A filler sound with the commas around it: "hebben, uh, lekkage" becomes "hebben lekkage"
FILLER = re.compile(r"(?:,\s*)?(?<!\w)(?:u+h+m*|u+m+|e+h+m*|hm+)(?!\w)[,.]?", re.IGNORECASE)


def clean_speech(text: str) -> str:
    """The caller's words without filler sounds ("uh", "uhm", "eh"), sentences starting with a capital."""
    text = re.sub(r"\s+", " ", FILLER.sub("", text)).strip(" ,")
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    return re.sub(r"(^|[.?!]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), text)


def message_from(turns: list[str], begin: str, read_back_at: int | None = None) -> str:
    """The caller's message, taken from what they literally said rather than retyped by the LLM.

    `turns` are the caller's turns; `begin` is how the message starts, as the LLM quotes it. The message is the
    whole turn where `begin` last occurs, through the later turns. The whole turn, not from `begin` on: the LLM
    sometimes quotes from the middle and would cut off the caller's first sentence ("ik wil dat jullie even
    terugbellen, want …"). A message told before the read-back stops there: the turns after it are the caller's
    answer to the read-back, not the message. Returns "" when `begin` is not found.
    """
    words = re.findall(r"\w+", begin.lower())
    if not words:
        return ""
    # Words in order, allowing punctuation and up to two skipped words in between (fillers, or a word the LLM
    # left out when quoting: "er moet snel" for "er moet echt snel")
    gap = r"\W+(?:\w+\W+){0,2}?"
    pattern = re.compile(gap.join(map(re.escape, words)), re.IGNORECASE)
    for i in range(len(turns) - 1, -1, -1):
        if pattern.search(turns[i]):
            end = read_back_at if read_back_at is not None and i < read_back_at else len(turns)
            return clean_speech(" ".join(turns[i:end]))
    return ""


def _audible(chunk: object) -> bool:
    """Whether an LLM output chunk will make the agent say or do something."""
    if isinstance(chunk, str):
        return bool(chunk.strip())
    if isinstance(chunk, llm.ChatChunk) and chunk.delta:
        return bool((chunk.delta.content or "").strip() or chunk.delta.tool_calls)
    return False


async def with_filler(
    source: AsyncIterator[llm.ChatChunk | str | FlushSentinel],
    filler: str | None,
    after: float = FILLER_AFTER,
) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
    """Pass `source` through unchanged; if nothing audible arrives within `after` seconds, first yield `filler`
    plus a flush, so the TTS speaks it right away as its own segment while the LLM is still busy."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + after
    waiting = filler is not None
    nxt: asyncio.Future | None = None
    try:
        while True:
            if nxt is None:
                nxt = asyncio.ensure_future(anext(source))
            if waiting:
                done, _ = await asyncio.wait({nxt}, timeout=max(0.0, deadline - loop.time()))
                if not done:
                    waiting = False
                    yield filler
                    yield FlushSentinel()
                    continue
            try:
                chunk = await nxt
            except StopAsyncIteration:
                return
            nxt = None
            if waiting and _audible(chunk):
                waiting = False
            yield chunk
    finally:
        if nxt is not None and not nxt.done():
            nxt.cancel()
            await asyncio.gather(nxt, return_exceptions=True)
        if hasattr(source, "aclose"):
            await source.aclose()


def safe_reaction(reactie: str) -> str:
    """The LLM's reaction if it is short and without advice or promises; otherwise nothing. Questions in it are
    dropped: code asks "nog iets?" itself right after."""
    sentences = [s for s in re.split(r"(?<=[.?!…])\s+", reactie.strip()) if s and not s.endswith("?")]
    text = " ".join(sentences)
    if not text or len(text.split()) > 25 or ADVICE_PATTERN.search(text):
        if reactie.strip():
            logger.warning("reactie niet uitgesproken: {}", reactie.strip())
        return ""
    return text

# Dutch: 0 or +31/0031, then 9 digits. Other international: + or 00, then 8–15 digits.
PHONE_NL = re.compile(r"^(?:0|(?:\+|00)31)[1-9]\d{8}$")
PHONE_INTL = re.compile(r"^(?:\+|00)[1-9]\d{7,14}$")


def normalize_phone(raw: str) -> str:
    return re.sub(r"[\s\-.()/]", "", raw)


DIGIT_WORDS = {word: str(i) for i, word in enumerate(DIGITS)} | {"een": "1"}


def spoken_digits(text: str) -> str:
    """All digits in a line, in order, including digits written as Dutch words ("nul zes" -> "06")."""
    return "".join(
        token if token.isdigit() else DIGIT_WORDS[token]
        for token in re.findall(r"\d+|[^\W\d_]+", text.lower())
        if token.isdigit() or token in DIGIT_WORDS
    )


def digit_note(chat_ctx: llm.ChatContext) -> str:
    """Code's verdict on the digits in the caller's last turn, for the model.

    The model miscounts digits ("06 52 01 51 82" -> "dat zijn negen cijfers") and, given just a count, still reads
    back without the name. So code decides: a valid number gets the exact read-back to say; anything else gets the
    count and what is wrong. Digits and digit words both count ("nul zes, 52 …"), except "een": that is usually
    the article.
    """
    last = next((i for i in reversed(chat_ctx.items) if isinstance(i, llm.ChatMessage) and i.role == "user"), None)
    text = (last.text_content or "") if last else ""
    digits = spoken_digits(re.sub(r"\been\b", " ", text, flags=re.IGNORECASE))
    if len(digits) < 3:
        return ""
    number = "+" + digits if re.search(r"\+\s*\d", text) else digits
    if phone_problem(number) is None:
        return (
            f"\n\nDe code heeft het nummer in het laatste antwoord van de beller gecontroleerd: {number} is een "
            f'geldig nummer. Ken je de naam al, lees dan voor: "Even controleren: <naam>, op {number}. Klopt dat?" '
            "Tel de cijfers niet zelf na."
        )
    return (
        f"\n\nIn het laatste antwoord van de beller staan precies {len(digits)} cijfers: {digits}. Dat is geen "
        "geldig nummer. Tel zelf niet na; gebruik deze telling."
    )


def annotate_last_user_turn(chat_ctx: llm.ChatContext, note: str) -> None:
    """Add a note from code to the caller's last turn, in this (copied) context only; the call history is untouched."""
    if not note:
        return
    for i in range(len(chat_ctx.items) - 1, -1, -1):
        item = chat_ctx.items[i]
        if isinstance(item, llm.ChatMessage) and item.role == "user":
            text = f"{item.text_content or ''}\n\n[Notitie van de code, niet van de beller: {note.strip()}]"
            chat_ctx.items[i] = item.model_copy(update={"content": [text]})
            return


def contains_number(text: str, number: str) -> bool:
    """Whether `text` says phone number `number`, in digits or words, with 0 or +31/0031 in front."""
    digits = spoken_digits(text)
    national = re.sub(r"^(?:\+|00)31", "0", number)
    return national in digits or "31" + national[1:] in digits

def phone_problem(number: str) -> str | None:
    """Return a hint for the LLM if the number can't be right, else None."""
    if PHONE_NL.match(number) or PHONE_INTL.match(number):
        return None
    digits = sum(c.isdigit() for c in number)
    return (
        f"Het nummer '{number}' is geen geldig telefoonnummer ({digits} cijfers; een Nederlands nummer heeft er 10, "
        "beginnend met 0). Herhaal de cijfers die je hoorde en vraag of er een cijfer ontbreekt of te veel is."
    )


# Attributes every stdlib LogRecord has; anything else on a record is an `extra` field LiveKit attached
_RECORD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class InterceptHandler(logging.Handler):
    """Route stdlib logging (which LiveKit uses) into loguru; loguru's documented recipe, plus LiveKit's extras."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        extra = {k: v for k, v in vars(record).items() if k not in _RECORD_ATTRS}
        logger.bind(logger_name=record.name, **extra).opt(exception=record.exc_info).log(level, record.getMessage())


def log_to_file() -> None:
    """Send all logging, LiveKit's included, as JSON lines to LOG_FILE, fresh for each process."""
    root = logging.getLogger()
    if any(isinstance(h, InterceptHandler) for h in root.handlers):
        return
    logger.remove()  # drop loguru's default stderr sink; LiveKit already prints to the console
    logger.add(LOG_FILE, serialize=True, mode="w", level="DEBUG", encoding="utf-8")
    root.addHandler(InterceptHandler())


def stop_console_audio() -> None:
    """Console mode only: close the laptop mic and speaker streams before the job ends.

    LiveKit's console leaves them running after the job's event loop has closed; their callbacks then print
    'RuntimeError: Event loop is closed' twice after every call. In dev/SIP mode there is no console, so this
    does nothing. Uses the console's internal `_instance`, hence the defensive checks.
    """
    console = getattr(cli.AgentsConsole, "_instance", None)
    if console is None or not getattr(console, "enabled", False):
        return
    for close in ("set_microphone_enabled", "set_speaker_enabled"):
        if hasattr(console, close):
            getattr(console, close)(False)


async def hang_up(session: AgentSession, goodbye: str) -> None:
    """Say the goodbye, wait until it has been heard, then end the call."""
    # Goodbye is fixed text owned by code, so it is always spoken before hanging up
    await session.say(goodbye, allow_interruptions=False).wait_for_playout()
    stop_console_audio()
    try:
        job = get_job_context()
    except RuntimeError:
        return  # no LiveKit job: a text-only test session, nothing to hang up
    try:
        # Closing the room ends the SIP leg; in console mode the room is simulated
        await job.api.room.delete_room(api.DeleteRoomRequest(room=job.room.name))
    except ServerError as err:
        if err.code != "not_found":
            raise
    job.shutdown("call ended")


class Voicemail(Agent):
    def __init__(self, chat_ctx: llm.ChatContext | None = None) -> None:
        """`chat_ctx` starts the agent mid-call (tests); a real call starts empty."""
        self.register = "u"  # form of address; switches to "je" for good once the caller is informal
        super().__init__(instructions=self._current_instructions(), chat_ctx=chat_ctx)
        self.user_turns = 0
        self.finished = False
        # The noted message, held until finish; saved on shutdown too, so a caller hanging up after
        # "nog iets?" doesn't lose it
        self.pending: dict[str, object] | None = None
        self.filler_turn = -10  # the caller turn whose reply last got a filler sound
        # The spoken reaction + "nog iets?"; finish only counts an answer once the caller has heard it
        self.closing_question: SpeechHandle | None = None
        # How many caller turns there were at note_message; any addition is taken from the caller's own words after
        # that point
        self.turns_at_note = 0
        self.silence_nudges = 0  # times asked "bent u er nog?" since the caller last spoke

    def _current_instructions(self) -> str:
        return INSTRUCTIONS.replace("{aanspreekvorm}", REGISTERS[self.register]["aanspreekvorm"])

    def phrase(self, key: str) -> str:
        """A fixed sentence in the current form of address."""
        return REGISTERS[self.register][key]

    def follow_register(self, chat_ctx: llm.ChatContext) -> None:
        """Switch to "je" for the rest of the call once the caller has been informal; never back.

        Decided from the conversation itself, right before each LLM call. LiveKit may start generating a reply
        before on_user_turn_completed runs (preemptive generation), so a hook would switch too late for the reply
        to the very turn that was informal.
        """
        if self.register != "u":
            return
        caller_turns = [
            item.text_content or ""
            for item in chat_ctx.items
            if isinstance(item, llm.ChatMessage) and item.role == "user"
        ]
        for i, text in enumerate(caller_turns):
            if informal_caller(text, first_turn=i == 0):
                self.register = "je"
                logger.info("aanspreekvorm: je (beller: {!r})", text)
                return

    async def on_silence(self) -> None:
        """The caller has said nothing for user_away_timeout seconds."""
        if self.finished:
            return
        if self.pending is not None:
            # Message noted and "nog iets?" asked: silence means done
            await self.finish_call(self.session)
        elif self.silence_nudges < MAX_SILENCE_NUDGES:
            self.silence_nudges += 1
            self.session.generate_reply(instructions=SILENCE_NUDGE)
            self.session.reset_away_timer()  # back to "listening", so the next silence counts again
        else:
            self.finished = True
            self._write({"onvolledig": True, "reden": "beller zei niets meer"})
            await hang_up(self.session, self.phrase("goodbye_silent"))

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """The LLM's reply as it should be spoken, with a filler sound first if the LLM is slow."""
        # Counted from the context, not self.user_turns: a preemptive reply starts before on_user_turn_completed
        turn = sum(1 for item in chat_ctx.items if isinstance(item, llm.ChatMessage) and item.role == "user")
        filler = None if self.filler_turn == turn - 1 else choose_filler(chat_ctx)
        async for chunk in with_filler(self._spoken_reply(chat_ctx, tools, model_settings), filler):
            if filler is not None and chunk is filler:
                self.filler_turn = turn
            yield chunk

    async def _spoken_reply(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """Collect the whole reply, then pass on what should be spoken.

        - The LLM sees the history without fillers and tags, so it doesn't copy them.
        - A turn with a tool call says nothing of its own: every tool speaks fixed text (read-back, reaction,
          goodbye), and the LLM's text next to it made the caller hear things twice.
        - Otherwise the text goes through spoken_reply (one line, no repeats, no tags or fillers).
        Waiting for the whole reply costs a few hundred milliseconds, since replies are a sentence or two;
        with_filler covers a slow LLM.
        """
        text = ""
        rest: list[llm.ChatChunk | str | FlushSentinel] = []
        self.follow_register(chat_ctx)
        history = clean_history(chat_ctx)
        # Instructions in the current form of address, set on every call
        set_instructions(history, instructions=self._current_instructions(), add_if_missing=False)
        # Code's verdict on a number goes right next to the caller's words: at the end of the long system prompt the
        # model overlooked it
        annotate_last_user_turn(history, digit_note(chat_ctx))
        async for chunk in Agent.default.llm_node(self, history, tools, model_settings):
            if isinstance(chunk, str):
                text += chunk
            elif isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.content:
                text += chunk.delta.content
                if chunk.delta.tool_calls:
                    rest.append(chunk.model_copy(update={"delta": chunk.delta.model_copy(update={"content": None})}))
            else:
                rest.append(chunk)
        tool_call = any(isinstance(c, llm.ChatChunk) and c.delta and c.delta.tool_calls for c in rest)
        say = "" if tool_call else spoken_reply(text)
        if text.strip() and say != text.strip():
            logger.info("LLM-tekst aangepast voor spraak: {!r} -> {!r}", text, say)
        if say:
            yield say
        for chunk in rest:
            yield chunk

    async def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings):
        # Read phone numbers in digit pairs before they reach the TTS
        return Agent.default.tts_node(self, speakable_stream(text), model_settings)

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        if self.finished:
            raise StopResponse()
        self.user_turns += 1
        self.silence_nudges = 0
        if self.user_turns > MAX_USER_TURNS:
            # The LLM is looping: end the call from code, keeping the transcript
            if self.pending is not None:
                # The message is already noted; just wrap up normally
                asyncio.create_task(self.finish_call(self.session))
                raise StopResponse()
            self.finished = True
            self._write({"onvolledig": True, "reden": "maximaal aantal beurten bereikt"})
            asyncio.create_task(hang_up(self.session, self.phrase("goodbye_unclear")))
            raise StopResponse()

    def _transcript(self) -> list[str]:
        """Everything the caller said, in order."""
        lines: list[str] = []
        for item in self.chat_ctx.items:
            if isinstance(item, llm.ChatMessage) and item.role == "user":
                text = item.text_content
                if text:
                    lines.append(text)
        return lines

    def _write(self, fields: dict[str, object]) -> None:
        record: dict[str, object] = {"ts": datetime.now(UTC).isoformat(), **fields}
        if record.get("onvolledig"):
            record["transcript"] = self._transcript()
        with MESSAGES.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _read_back_at(self, number: str) -> int | None:
        """How many caller turns came before the agent's last line that contained `number`, or None if the agent
        never said it. That line is the read-back; the caller's next turn is their answer to it."""
        user_turns, found = 0, None
        for item in self.chat_ctx.items:
            if not isinstance(item, llm.ChatMessage) or not item.text_content:
                continue
            if item.role == "user":
                user_turns += 1
            elif item.role == "assistant" and contains_number(item.text_content, number):
                found = user_turns
        return found

    @function_tool()
    async def note_message(
        self, ctx: RunContext, naam: str, telefoonnummer: str, begin: str, reactie: str, dringend: bool
    ) -> None:
        """Noteer het bericht. De code neemt het bericht letterlijk over uit wat de beller zei; jij geeft alleen aan
        waar het begint. Daarna zegt de code jouw reactie en vraagt of er nog iets bij moet; zeg zelf niets.
        Alleen aanroepen nadat je naam en nummer hebt voorgelezen en de beller ze heeft bevestigd.

        Args:
            naam: De naam van de beller, zoals voorgelezen en bevestigd.
            telefoonnummer: Het terugbelnummer, zoals voorgelezen en bevestigd.
            begin: De eerste drie tot vijf woorden van het bericht, precies zoals de beller ze zei.
            reactie: Eén korte, natuurlijke zin over de situatie zelf, zoals een mens die even reageert. Bijvoorbeeld:
                een vieze kamer -> "Dat de kamer vies is, is niet de bedoeling."; een klacht dat iets niet gedaan is
                -> "Dat de dozen niet zijn opgehaald, is niet de bedoeling."; een gesprongen waterleiding -> "Dat
                klinkt ernstig."; oma is jarig -> "Dat klinkt goed." Varieer naar de situatie. Leef niet mee met de
                beller en troost niet: geen "wat naar voor u", "sterkte", "sorry", "helaas", "vervelend". Geen vraag,
                geen advies, geen toezegging, geen bedankje of afscheid.
            dringend: True als de beller iets dringends meldt, zoals schade, gevaar of grote haast.
        """
        if self.finished:
            return
        if self.pending is not None:
            # Already noted. The model sometimes calls note_message again next to finish; the caller would hear the
            # reaction and "nog iets?" twice, and their answer would be swallowed into the message
            logger.warning("note_message genegeerd: bericht is al genoteerd")
            return
        number = normalize_phone(telefoonnummer)
        if problem := phone_problem(number):
            raise ToolError(problem)
        if not naam.strip():
            raise ToolError("De naam ontbreekt. Vraag de beller naar de naam en lees naam en nummer voor.")
        # The model reads back in its own words; code only checks that the number was actually said to the caller
        read_back_at = self._read_back_at(number)
        if read_back_at is None:
            raise ToolError(
                f"Je hebt het nummer {number} nog niet aan de beller voorgelezen. Lees naam en nummer voor, vraag of "
                "het klopt, en roep note_message pas aan na de bevestiging."
            )
        transcript = self._transcript()
        # Search the whole call for where the message begins; without a match, use what was said after the
        # read-back confirmation (the first turn after the read-back is the "ja, klopt")
        bericht = message_from(transcript, begin, read_back_at) or clean_speech(" ".join(transcript[read_back_at + 1 :]))
        if not bericht:
            raise ToolError("Het bericht ontbreekt. Vraag de beller waar het over gaat.")
        self.turns_at_note = len(transcript)
        self.pending = {"naam": naam.strip(), "telefoonnummer": number, "bericht": bericht, "dringend": dringend}
        lines = [safe_reaction(reactie), NOTED_URGENT if dringend else "", self.phrase("ask_anything_else")]
        # Not interruptible: a stray "ja" or bit of echo must not cut off the question the caller has to answer
        self.closing_question = ctx.session.say(" ".join(line for line in lines if line), allow_interruptions=False)

    @function_tool()
    async def finish(
        self,
        ctx: RunContext,
        iets_toegevoegd: bool,
        voorrang_gevraagd: bool = False,
        naam: str = "",
        telefoonnummer: str = "",
    ) -> None:
        """Sla het bericht op, neem afscheid en beëindig het gesprek. Aanroepen zodra de beller antwoordt op de vraag
        of er nog iets bij moet, of als de beller afscheid neemt voordat er een bericht is.

        Args:
            iets_toegevoegd: True als de beller na die vraag nog iets aan het bericht toevoegde; de code neemt dat
                dan letterlijk over. False bij "nee", of als de beller alleen een vraag stelde.
            voorrang_gevraagd: True als de beller vraagt om voorrang, haast of prioriteit. De code zegt dan zelf
                dat het als dringend is genoteerd; beloof niets.
            naam: Alleen als er nog geen bericht is genoteerd: de naam van de beller, als je die hebt.
            telefoonnummer: Alleen als er nog geen bericht is genoteerd: het terugbelnummer, als je dat hebt.
        """
        if self.finished:
            return
        if self.pending is None:
            await self.finish_without_message(ctx.session, naam, telefoonnummer)
            return
        question = self.closing_question
        if question is not None and question.interrupted:
            self.closing_question = None
            raise ToolError(
                "De beller heeft je vraag of er nog iets bij moet niet helemaal gehoord. "
                "Vraag kort of er verder nog iets doorgegeven moet worden en roep daarna finish aan."
            )
        # The addition is what the caller said after "nog iets?", in their own words
        aanvulling = clean_speech(" ".join(self._transcript()[self.turns_at_note :])) if iets_toegevoegd else ""
        # Asking for priority gets a factual answer about the note, never a promise about when someone calls back
        acknowledgement = ""
        if voorrang_gevraagd:
            self.pending["dringend"] = True
            acknowledgement = NOTED_URGENT_DONE + " "
        await self.finish_call(ctx.session, aanvulling, acknowledgement)

    async def finish_without_message(self, session: AgentSession, naam: str, telefoonnummer: str) -> None:
        """The caller says goodbye before leaving a message ("ja klopt, doei"): save a callback request and hang up
        straight away. A ToolError here would cost an extra, sometimes slow, LLM round while the caller waits."""
        transcript = self._transcript()
        if not transcript or not CLOSING_WORDS.search(transcript[-1]):
            # Not a goodbye: the model jumped ahead, the caller still has to tell what it is about
            raise ToolError("Er is nog geen bericht genoteerd. Vraag waar het over gaat en roep note_message aan.")
        self.finished = True
        self._write({
            "onvolledig": True,
            "reden": "beller nam afscheid zonder bericht (terugbelverzoek)",
            "naam": naam.strip(),
            "telefoonnummer": normalize_phone(telefoonnummer),
            "bericht": "",
        })
        await hang_up(session, self.phrase("goodbye"))

    async def finish_call(self, session: AgentSession, aanvulling: str = "", acknowledgement: str = "") -> None:
        """Save the pending message and hang up; also used by code when the caller stays silent."""
        if self.finished:
            return
        self.finished = True
        self.save_pending(aanvulling)
        await hang_up(session, acknowledgement + self.phrase("goodbye"))

    def save_pending(self, aanvulling: str = "") -> None:
        """Write the noted message once; safe to call again (finish, silence, shutdown)."""
        if self.pending is None:
            return
        record, self.pending = self.pending, None
        if aanvulling.strip():
            record["aanvulling"] = aanvulling.strip()
        self._write(record)

    @function_tool()
    async def give_up(self, ctx: RunContext, naam: str = "", telefoonnummer: str = "", bericht: str = "") -> None:
        """Beëindig het gesprek als de beller na herhaalde pogingen niet te verstaan is.
        Geef mee wat je wél hebt verstaan (lege tekst als iets onbekend is)."""
        if self.finished:
            return
        if self.pending is not None:
            # A complete message is already noted; keep it rather than a partial one
            await self.finish_call(ctx.session)
            return
        self.finished = True
        self._write({
            "onvolledig": True,
            "reden": "beller niet te verstaan",
            "naam": naam.strip(),
            "telefoonnummer": normalize_phone(telefoonnummer),
            "bericht": bericht.strip(),
        })
        await hang_up(ctx.session, self.phrase("goodbye_unclear"))


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    log_to_file()
    vad = silero.VAD.load()
    session = AgentSession(
        stt=elevenlabs.STT(
            model="scribe_v3_live",
            language_code="nl",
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
        tts=elevenlabs.TTS(model="eleven_v4_turbo", language="nl", voice_id="7bUjekA3fJWJxU5oaRYK"),  # set voice_id for a Dutch voice
        vad=vad,
        # A caller silent this long gets asked whether they are still there (or, after "nog iets?", is done);
        # see Voicemail.on_silence
        user_away_timeout=8.0,
        turn_handling={
            "turn_detection": MultilingualModel(),
            # Callers pause halfway through a phone number; give the turn detector room before it cuts them off
            "endpointing": {"max_delay": 5.0},
            # A single word ("ja", "hè", or a phantom "Ja." the STT hears right after a turn) doesn't cut the
            # agent off; real barge-in takes two words or more
            "interruption": {"min_words": 2},
        },
    )
    agent = Voicemail()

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
    # Fixed opening, not generated: AI disclosure first
    await session.say(
        "Hallo. U spreekt met de digitale voicemail van de familie Van Asperen. "
        "Ik geef uw bericht graag door. "
        "Met wie spreek ik?",
        allow_interruptions=False,
    )


if __name__ == "__main__":
    cli.run_app(server)
