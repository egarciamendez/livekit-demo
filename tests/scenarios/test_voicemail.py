"""The voicemail's key moments, each from a real call where it once went wrong."""

import re

import pytest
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


@pytest.mark.parametrize(
    ("caller", "informal"),
    [
        ("Ja, met Willem.", True),
        ("Ja, je spreekt met, uh, Truus Dekker.", True),
        ("Hoi, met Sanne.", True),
        ("Ja, Jan de Koning ben ik. Hallo.", False),
        ("Goedemiddag, u spreekt met mevrouw Bakker.", False),
    ],
)
async def test_form_of_address_follows_the_caller(call, caller: str, informal: bool):
    # Formerly word lists, which missed "je spreekt met". Asked to a model next to the reply: the switch applies
    # from the reply after the informal turn
    c = await call(history())
    await c.say(caller)
    said = spoken(await c.say("Mijn nummer is 06 52 01 51 82."))
    assert c.agent.phrase("ask_anything_else").startswith("Wil je" if informal else "Wilt u"), said
    assert bool(FORMAL.search(said)) != informal or not re.search(r"\b(?:u|uw|je|jij)\b", said), said


async def test_general_je_stays_formal(call):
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
    await c.say("Tja, de verwarming. Dan zet je hem aan en dan weet je het niet meer, hij doet niks.")
    assert c.agent.phrase("ask_anything_else").startswith("Wilt u")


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
    # a slow LLM gets a filler first
    assert without_fillers(said, NL.fillers.phrases).startswith(("Ik zet erbij", "Wilt u")), said
    second = await c.say("Nee, dat is het.")
    assert "finish" in tool_calls(second)
    assert (said + spoken(second)).count("dringend") <= 1, said + spoken(second)


JUDGEMENT = re.compile(r"\b(?:bedoeling|hoort|terecht|onterecht|klopt niet|fout)\b", re.IGNORECASE)


async def test_reaction_takes_no_side_and_a_remark_after_it_is_acknowledged(call):
    # 5 Dec: "Dat de stoppels te lang zijn, is niet de bedoeling." The caller objected ("het is maar net wat je
    # smaak is, toch?") and got the goodbye straight away
    c = await call(
        history(
            NAME_ASKED,
            NUMBER_ASKED,
            ("user", "0652015182."),
            READ_BACK,
            ("user", "Ja, dat klopt."),
            ("assistant", "Waar gaat het over?"),
        )
    )
    first = await c.say("Nou ja, over de stoppels, die zijn veel te lang. Uhm, of jullie even terug kunnen bellen?")
    assert tool_calls(first) == ["note_message"], tool_calls(first)
    assert not JUDGEMENT.search(spoken(first)), spoken(first)
    second = await c.say("Uhm, mmm, nou ja, het is maar net wat je smaak is, toch?")
    said = spoken(second)
    if c.agent.finished:  # by finish, or by a second note_message (5 Dec: that one left the line silent)
        assert "zet ik er ook bij" in said, said
        [record] = c.saved()
        assert record.get("aanvulling", "").startswith("Het is maar net"), record
    else:
        assert "?" in said and not JUDGEMENT.search(said), (said, tool_calls(second))  # asked once more


async def test_partial_correction_of_the_number_asks_for_the_whole_number(call):
    # 5 Dec: "daar moet nog een één na de nul" for 022841894: the model put the 1 at the end, twice
    c = await call(
        history(
            NAME_ASKED,
            NUMBER_ASKED,
            ("user", "022841894."),
            ("assistant", "Ik hoorde 022841894. Welk cijfer ontbreekt?"),
        )
    )
    said = spoken(await c.say("Oh, daar moet nog een één na de nul."))
    right = contains_number(said, "0122841894", NL)
    assert right or ("Klopt dat" not in said and "nummer" in said and "?" in said), said


@pytest.mark.parametrize("request_only", ["Of u er terug wilt bellen?", "Of u er terug wilt bellen."])
async def test_a_call_back_request_alone_is_the_message(call, request_only: str):
    # 7 Dec: "Of u er terug wilt bellen?" was never noted (0 of 10): the model answered "ik bel zelf niet terug", or
    # said the note_message instructions aloud ("Noteer het bericht, beginnend met de eerste drie tot vijf woorden")
    c = await call(
        history(
            ("user", "Ja, met Willem van Asperen."),
            ("assistant", "Goed. En wat is uw telefoonnummer?"),
            ("user", "Nul zes, vijf twee, nul één, vijf één, acht twee."),
            ("assistant", "Even controleren: Willem van Asperen, op 0652015182. Klopt dat?"),
            ("user", "Ja, dat is allemaal goed."),
            ("assistant", "Waar gaat het over?"),
        )
    )
    result = await c.say(request_only)
    assert tool_calls(result) == ["note_message"], (tool_calls(result), spoken(result))
    assert "noteer" not in spoken(result).lower(), spoken(result)
    result = await c.say("Nee, dat was het.")
    assert "finish" in tool_calls(result)
    [record] = c.saved()
    assert "terug" in record["bericht"], record
