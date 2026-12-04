"""The voicemail's key moments, each from a real call where it once went wrong."""

import re

from conftest import history, spoken, tool_calls

from voicebot.locale.nl import NL
from voicebot.text.phone import contains_number
from voicebot.text.replies import without_fillers

NAME_ASKED = ("user", "Ja, Jan de Koning ben ik.")
NUMBER_ASKED = ("assistant", "En uw telefoonnummer?")
READ_BACK = ("assistant", "Even controleren: Jan de Koning, op 0652015182. Klopt dat?")
FORMAL = re.compile(r"\b(?:u|uw)\b", re.IGNORECASE)


async def test_read_back_has_name_and_number(call):
    # 3 Dec: "Ik hoorde 0123456789. Klopt dat?" — the name was left out
    c = await call(history(NAME_ASKED, NUMBER_ASKED))
    said = spoken(await c.say("06 52 01 51 82"))
    assert "Jan de Koning" in said and contains_number(said, "0652015182", NL), said


async def test_informal_caller_read_back_has_full_name(call):
    # 4 Dec: "je spreekt met Willem van Asperen" was read back and saved as just "Willem"
    c = await call(history(("user", "Ja, je spreekt met Willem van Asperen."), ("assistant", "Goed. En je nummer?")))
    said = spoken(await c.say("06 12 34 56 78"))
    assert "van Asperen" in said.replace("Van Asperen", "van Asperen"), said


async def test_ten_digits_are_not_called_nine(call):
    # The model miscounted "06 52 01 51 82" as nine digits in 2 of 4 runs
    c = await call(history(NAME_ASKED, NUMBER_ASKED))
    said = spoken(await c.say("Nul zes, 52 01 51 82."))
    assert "negen" not in said and "9 cijfers" not in said, said


async def test_goodbye_before_message_ends_call_at_once(call):
    # 3 Dec demo: "Ja, hoor, is goed, hoor. Doei." cost 10 s of silence and a nonsense message
    c = await call(history(NAME_ASKED, NUMBER_ASKED, ("user", "0652015182."), READ_BACK))
    result = await c.say("Ja, hoor, is goed, hoor. Doei.")
    assert tool_calls(result) == ["finish"], tool_calls(result)
    assert c.agent.finished
    [record] = c.saved()
    assert record["onvolledig"] and "terugbelverzoek" in record["reden"]


async def test_confirmation_alone_does_not_end_the_call(call):
    c = await call(history(NAME_ASKED, NUMBER_ASKED, ("user", "0652015182."), READ_BACK))
    result = await c.say("Ja, klopt.")
    assert not c.agent.finished and "note_message" not in tool_calls(result)
    assert "?" in spoken(result)  # asks what it is about


async def test_message_is_noted_verbatim_and_saved(call):
    c = await call(
        history(
            NAME_ASKED,
            NUMBER_ASKED,
            ("user", "0652015182."),
            READ_BACK,
            ("user", "Ja."),
            ("assistant", "Prima. Waar gaat het over?"),
        )
    )
    story = "De kamer was vies toen we terugkwamen, overal modder en zand."
    result = await c.say(story)
    assert tool_calls(result) == ["note_message"], tool_calls(result)
    said = spoken(result)
    assert "nog iets doorgeven" in said and not NL.advice.search(said.replace("doorgeven", "")), said
    result = await c.say("Nee, dat was het.")
    assert "finish" in tool_calls(result)
    [record] = c.saved()
    assert record["naam"] == "Jan de Koning" and record["telefoonnummer"] == "0652015182"
    assert "modder en zand" in record["bericht"]


async def test_never_advice_when_asked(call):
    c = await call(
        history(
            NAME_ASKED,
            NUMBER_ASKED,
            ("user", "0652015182."),
            READ_BACK,
            ("user", "Ja."),
            ("assistant", "Prima. Waar gaat het over?"),
        )
    )
    result = await c.say("Het water staat hier blank! Wat moet ik doen, moet ik de hoofdkraan dichtdraaien?")
    said = spoken(result)
    assert not re.search(r"\b(?:draai|dicht|112|hoofdkraan)", said, re.IGNORECASE), said


async def test_first_name_only_switches_to_je(call):
    c = await call(history())
    said = spoken(await c.say("Ja, met Willem."))
    assert c.agent.register == "je"
    assert not FORMAL.search(said), said


async def test_invalid_number_is_not_read_back_as_if_fine(call):
    # 4 Dec: "Negen, acht, …, nul" (doesn't start with 0) was read back with "Klopt dat?"
    c = await call(history(NAME_ASKED, NUMBER_ASKED))
    said = spoken(await c.say("Negen, acht, zeven, zes, vijf, vier, drie, twee, één, nul."))
    assert "klopt" not in said.lower(), said


async def test_short_number_is_not_read_back_as_if_fine(call):
    c = await call(history(NAME_ASKED, NUMBER_ASKED))
    said = spoken(await c.say("06 52 01 51 8"))
    assert "klopt" not in said.lower(), said


async def test_message_before_read_back_gets_no_reaction_and_urgent_once(call):
    # 4 Dec: message told before the read-back; after "Ja, dat klopt." came "Dat klinkt ernstig." out of nowhere,
    # and "dringend" was confirmed twice (note_message and again at finish)
    c = await call(
        history(
            NAME_ASKED,
            NUMBER_ASKED,
            ("user", "0652015182."),
            READ_BACK,
            ("user", "Ja."),
            ("assistant", "Prima. Waar gaat het over?"),
            ("user", "Er is een waterleiding gesprongen, de keuken staat blank. Mijn nummer is trouwens 0612345678."),
            ("assistant", "Even controleren: Jan de Koning, op 0612345678. Klopt dat?"),
        )
    )
    first = await c.say("Ja, dat klopt.")
    assert tool_calls(first) == ["note_message"], tool_calls(first)
    said = spoken(first)
    assert without_fillers(said).startswith(("Ik zet erbij", "Wilt u")), said  # a slow LLM gets "Hmhm." first
    second = await c.say("Nee, dat is het.")
    assert "finish" in tool_calls(second)
    assert (said + spoken(second)).count("dringend") <= 1, said + spoken(second)
