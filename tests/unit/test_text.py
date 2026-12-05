"""Text handling: cleaning the caller's speech and the model's replies, message extraction, reaction filter."""

from voicebot.locale.nl import NL
from voicebot.signals import Classifier
from voicebot.text.caller import clean_speech, ends_with, message_from, without_stutter
from voicebot.text.replies import spoken_reply, without_address, without_fillers, without_vocative_name
from voicebot.text.safety import safe_reaction
from voicemail.signals import REACTION


class TestEndsWith:
    MESSAGE = "Het gaat over de verwarming die stuk is."

    def test_message_just_told(self):
        assert ends_with(["Jan.", "Ja.", "Het gaat over de verwarming die, uh, stuk is."], self.MESSAGE, NL)

    def test_confirmation_after_the_message(self):
        # 4 Dec: message, read-back, "Ja, dat klopt." -> "Dat klinkt ernstig." came out of nowhere
        assert not ends_with(["Het gaat over de verwarming die stuk is.", "Ja, dat klopt."], self.MESSAGE, NL)

    def test_empty(self):
        assert not ends_with([], self.MESSAGE, NL)
        assert not ends_with(["Uh."], self.MESSAGE, NL)


class TestCleanSpeech:
    def test_drops_filler_sounds_and_their_commas(self):
        assert clean_speech("We hebben, uh, lekkage", NL) == "We hebben lekkage"

    def test_capitalises_sentences(self):
        assert clean_speech("uhm, de kamer is vies. er ligt zand", NL) == "De kamer is vies. Er ligt zand"

    def test_leaves_normal_words_alone(self):
        assert clean_speech("Hummus en ehbo-doos", NL) == "Hummus en ehbo-doos"

    def test_drops_stutters(self):
        # 5 Dec: saved as "... en ik had ik had hem verwacht vanmiddag"
        assert clean_speech("Die is er nog niet en ik had, uh, ik had hem verwacht.", NL) == (
            "Die is er nog niet en ik had hem verwacht."
        )
        assert without_stutter("Ja, dat is, ja, d-dat klopt.") == "Ja, dat is, ja, dat klopt."
        assert without_stutter("met Jan Jansen, z'n, z'n") == "met Jan Jansen, z'n"
        assert without_stutter("het is het is het is kapot") == "het is kapot"

    def test_keeps_repeated_digits_and_different_words(self):
        assert without_stutter("06 12 12 34 56") == "06 12 12 34 56"
        assert without_stutter("de deur en de deurbel") == "de deur en de deurbel"
        assert without_stutter("Ik weet dat dat klopt.") == "Ik weet dat dat klopt."  # grammatical, not a stutter

    def test_drops_humming(self):
        # 5 Dec: saved as "Mmm, nou ja, het is maar net wat je smaak is, toch?"
        assert clean_speech("Uhm, mmm, nou ja, het is maar net wat je smaak is, toch?", NL) == (
            "Het is maar net wat je smaak is, toch?"
        )

    def test_drops_reply_opener(self):
        # 4 Dec: saved as "Ja gewoon even terugbellen."
        assert clean_speech("Ja, uh, gewoon even terugbellen.", NL) == "Gewoon even terugbellen."
        assert clean_speech("Nou ja, oké. De kraan lekt.", NL) == "De kraan lekt."

    def test_keeps_ja_and_nee_inside_or_meaningful(self):
        assert clean_speech("Japie belt nog. Ja echt.", NL) == "Japie belt nog. Ja echt."
        assert clean_speech("Nee, de verwarming doet het niet.", NL) == "Nee, de verwarming doet het niet."


class TestMessageFrom:
    TURNS = (
        "Jan de Koning.",
        "0612345678.",
        "Ja, klopt.",
        "Ik bel even, want de kamer was vies. Overal zand.",
        "En de dozen staan er nog.",
    )

    def test_whole_turn_where_begin_occurs_through_later_turns(self):
        # The model quotes from the middle; the caller's first sentence is kept anyway
        assert message_from(list(self.TURNS), "de kamer was vies", NL) == (
            "Ik bel even, want de kamer was vies. Overal zand. En de dozen staan er nog."
        )

    def test_allows_skipped_words_in_the_quote(self):
        assert message_from(list(self.TURNS), "de kamer vies", NL) != ""

    def test_message_before_read_back_stops_at_read_back(self):
        turns = ["Jan, de kraan lekt.", "0612345678.", "Ja, klopt."]
        assert message_from(turns, "de kraan lekt", NL, read_back_at=2) == "Jan, de kraan lekt. 0612345678."

    def test_not_found(self):
        assert message_from(list(self.TURNS), "iets heel anders", NL) == ""
        assert message_from(list(self.TURNS), "", NL) == ""


class TestSpokenReply:
    def test_drops_repeated_sentences(self):
        assert spoken_reply("Prima. Wat is uw nummer? Prima. Wat is uw nummer?") == "Prima. Wat is uw nummer?"

    def test_joins_form_layout_into_sentences(self):
        assert spoken_reply("Naam: Jan\nNummer: 0612345678") == "Naam: Jan. Nummer: 0612345678."

    def test_drops_audio_tags_and_leading_fillers(self):
        assert spoken_reply("[thoughtfully] Hmhm. En uw nummer?") == "En uw nummer?"

    def test_without_fillers(self):
        assert without_fillers("Hmm… uhm, goed.") == "goed."


class AdviceWhen(Classifier):
    """A fake advice check: advice for the texts given; `None` answers nothing (too slow)."""

    def __init__(self, *advice: str, answers: bool = True) -> None:
        super().__init__("a test", REACTION, model="fake")
        self.advice, self.answers = advice, answers

    async def _classify(self, text: str, context: str):
        return {"advice": text in self.advice} if self.answers else None


class TestSafeReaction:
    async def test_plain_reaction_is_kept(self):
        assert await safe_reaction("Dat klinkt ernstig.", NL, AdviceWhen()) == "Dat klinkt ernstig."

    async def test_question_is_dropped(self):
        # Code asks "nog iets?" itself right after the reaction
        assert await safe_reaction("Dat klinkt goed. Is er nog iets?", NL, AdviceWhen()) == "Dat klinkt goed."

    async def test_advice_found_by_the_check_is_never_spoken(self):
        check = AdviceWhen("Draai de hoofdkraan dicht.")
        assert await safe_reaction("Draai de hoofdkraan dicht.", NL, check) == ""

    async def test_no_gos_are_never_spoken_whatever_the_check_says(self):
        for text in ("U kunt beter 112 bellen.", "We bellen u zo snel mogelijk terug.", "Er komt vandaag nog iemand."):
            assert await safe_reaction(text, NL, AdviceWhen()) == "", text

    async def test_no_answer_or_no_check_means_no_reaction(self):
        assert await safe_reaction("Dat klinkt ernstig.", NL, AdviceWhen(answers=False)) == ""
        assert await safe_reaction("Dat klinkt ernstig.", NL, None) == ""

    async def test_too_long_is_dropped(self):
        assert await safe_reaction("Dat " * 30, NL, AdviceWhen()) == ""


class TestWithoutAddress:
    HONORIFICS = NL.names.honorifics

    def test_honorific_with_name_is_dropped(self):
        # 5 Dec: "En uw telefoonnummer, meneer Jansen?" — a guess at the caller's gender
        assert without_address("En uw telefoonnummer, meneer Jansen?", self.HONORIFICS) == "En uw telefoonnummer?"
        assert without_address("Dank u, mevrouw van der Berg.", self.HONORIFICS) == "Dank u."
        assert without_address("Mevrouw Bakker, wat is uw nummer?", self.HONORIFICS) == "Wat is uw nummer?"
        assert without_address("Prima, meneer.", self.HONORIFICS) == "Prima."

    def test_read_back_and_other_words_stay(self):
        read_back = "Even controleren: mevrouw Bakker, op 0652015182. Klopt dat?"
        assert without_address(read_back, self.HONORIFICS) == read_back
        assert without_address("En uw telefoonnummer?", self.HONORIFICS) == "En uw telefoonnummer?"

    def test_in_the_whole_reply(self):
        reply = "Goed, meneer Jansen. En uw telefoonnummer?"
        assert spoken_reply(reply, honorifics=self.HONORIFICS) == "Goed. En uw telefoonnummer?"


class TestWithoutVocativeName:
    def test_name_at_the_end_is_dropped(self):
        # 5 Dec, still on "u": "En uw telefoonnummer, Jan Jansen?"
        assert without_vocative_name("En uw telefoonnummer, Jan Jansen?") == "En uw telefoonnummer?"
        assert without_vocative_name("Prima, Willem van Asperen. Waar gaat het over?") == "Prima. Waar gaat het over?"
        assert without_vocative_name("Waar gaat het over, Jan?") == "Waar gaat het over?"

    def test_read_back_and_plain_words_stay(self):
        for text in (
            "Even controleren: Jan Jansen, op 0652015182. Klopt dat?",
            "Even controleren: 0652015182, Jan Jansen. Klopt dat?",
            "Goed, en uw telefoonnummer?",
            "Woont u in Den Haag?",
        ):
            assert without_vocative_name(text) == text


def test_polish_reply_only_on_u():
    from voicemail.agent import Voicemail

    agent = Voicemail()
    assert agent.polish_reply("Waar gaat het over, Jan?") == "Waar gaat het over?"
    agent.register = "je"
    assert agent.polish_reply("Waar gaat het over, Jan?") == "Waar gaat het over, Jan?"
