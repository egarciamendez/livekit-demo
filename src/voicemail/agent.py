"""The voicemail agent: state of the call, the three tools, and code's exits (silence, turn cap)."""

import asyncio
from pathlib import Path

from livekit.agents import AgentSession, RunContext, StopResponse, ToolError, function_tool, llm
from livekit.agents.voice import SpeechHandle
from loguru import logger

from voicebot.agent import VoiceAgent
from voicebot.call import hang_up
from voicebot.chat import user_lines
from voicebot.locale.nl import NL
from voicebot.text.caller import clean_speech, informal_caller, is_closing, message_from
from voicebot.text.phone import contains_number, normalize_phone, number_note, phone_problem
from voicebot.text.safety import safe_reaction
from voicemail import store
from voicemail.phrases import (
    GREETING,
    MAX_SILENCE_NUDGES,
    MAX_USER_TURNS,
    NOTED_URGENT,
    NOTED_URGENT_DONE,
    REGISTERS,
    SILENCE_NUDGE,
)

INSTRUCTIONS = (Path(__file__).parent / "prompts" / "nl.md").read_text(encoding="utf-8").strip()


class Voicemail(VoiceAgent):
    def __init__(self, chat_ctx: llm.ChatContext | None = None) -> None:
        """`chat_ctx` starts the agent mid-call (tests); a real call starts empty."""
        self.register = "u"  # form of address; switches to "je" for good once the caller is informal
        super().__init__(instructions=self._current_instructions(), lang=NL, chat_ctx=chat_ctx)
        self.user_turns = 0
        self.finished = False
        # The noted message, held until finish; saved on shutdown too, so a caller hanging up after
        # "nog iets?" doesn't lose it
        self.pending: dict[str, object] | None = None
        # The spoken reaction + "nog iets?"; finish only counts an answer once the caller has heard it
        self.closing_question: SpeechHandle | None = None
        # How many caller turns there were at note_message; any addition is taken from the caller's own words after
        # that point
        self.turns_at_note = 0
        self.silence_nudges = 0  # times asked "bent u er nog?" since the caller last spoke

    def _current_instructions(self) -> str:
        return INSTRUCTIONS.replace("{aanspreekvorm}", REGISTERS[self.register]["aanspreekvorm"])

    def instructions_for(self, chat_ctx: llm.ChatContext) -> str:
        self.follow_register(chat_ctx)
        return self._current_instructions()

    def code_note(self, chat_ctx: llm.ChatContext) -> str:
        lines = user_lines(chat_ctx)
        return number_note(lines[-1], self.lang) if lines else ""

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
        for i, text in enumerate(user_lines(chat_ctx)):
            if informal_caller(text, first_turn=i == 0, lang=self.lang):
                self.register = "je"
                logger.info("aanspreekvorm: je (beller: {!r})", text)
                return

    async def on_enter(self) -> None:
        """The call starts: say the fixed greeting. Not when started mid-call (tests start from a history)."""
        said = [i for i in self.chat_ctx.items if isinstance(i, llm.ChatMessage) and i.role in ("user", "assistant")]
        if not said:
            self.session.say(GREETING, allow_interruptions=False)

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
        return [line for line in user_lines(self.chat_ctx) if line]

    def _write(self, fields: dict[str, object]) -> None:
        store.append(fields, self._transcript())

    def _read_back_at(self, number: str) -> int | None:
        """How many caller turns came before the agent's last line that contained `number`, or None if the agent
        never said it. That line is the read-back; the caller's next turn is their answer to it."""
        user_turns, found = 0, None
        for item in self.chat_ctx.items:
            if not isinstance(item, llm.ChatMessage) or not item.text_content:
                continue
            if item.role == "user":
                user_turns += 1
            elif item.role == "assistant" and contains_number(item.text_content, number, self.lang):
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
        if problem := phone_problem(number, self.lang):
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
        bericht = message_from(transcript, begin, self.lang, read_back_at=read_back_at) or clean_speech(
            " ".join(transcript[read_back_at + 1 :]), self.lang
        )
        if not bericht:
            raise ToolError("Het bericht ontbreekt. Vraag de beller waar het over gaat.")
        self.turns_at_note = len(transcript)
        self.pending = {"naam": naam.strip(), "telefoonnummer": number, "bericht": bericht, "dringend": dringend}
        lines = [safe_reaction(reactie, self.lang), NOTED_URGENT if dringend else "", self.phrase("ask_anything_else")]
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
        aanvulling = (
            clean_speech(" ".join(self._transcript()[self.turns_at_note :]), self.lang) if iets_toegevoegd else ""
        )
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
        if not transcript or not is_closing(transcript[-1], self.lang):
            # Not a goodbye: the model jumped ahead, the caller still has to tell what it is about
            raise ToolError("Er is nog geen bericht genoteerd. Vraag waar het over gaat en roep note_message aan.")
        self.finished = True
        self._write(
            {
                "onvolledig": True,
                "reden": "beller nam afscheid zonder bericht (terugbelverzoek)",
                "naam": naam.strip(),
                "telefoonnummer": normalize_phone(telefoonnummer),
                "bericht": "",
            }
        )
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
        self._write(
            {
                "onvolledig": True,
                "reden": "beller niet te verstaan",
                "naam": naam.strip(),
                "telefoonnummer": normalize_phone(telefoonnummer),
                "bericht": bericht.strip(),
            }
        )
        await hang_up(ctx.session, self.phrase("goodbye_unclear"))
