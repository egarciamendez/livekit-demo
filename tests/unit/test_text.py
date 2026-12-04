"""Text handling: cleaning the caller's speech and the model's replies, message extraction, reaction filter."""

from voicebot.text.caller import clean_speech, message_from
from voicebot.text.replies import spoken_reply, without_fillers
from voicebot.text.safety import safe_reaction


class TestCleanSpeech:
    def test_drops_filler_sounds_and_their_commas(self):
        assert clean_speech("We hebben, uh, lekkage") == "We hebben lekkage"

    def test_capitalises_sentences(self):
        assert clean_speech("uhm, de kamer is vies. er ligt zand") == "De kamer is vies. Er ligt zand"

    def test_leaves_normal_words_alone(self):
        assert clean_speech("Hummus en ehbo-doos") == "Hummus en ehbo-doos"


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
        assert message_from(list(self.TURNS), "de kamer was vies") == (
            "Ik bel even, want de kamer was vies. Overal zand. En de dozen staan er nog."
        )

    def test_allows_skipped_words_in_the_quote(self):
        assert message_from(list(self.TURNS), "de kamer vies") != ""

    def test_message_before_read_back_stops_at_read_back(self):
        turns = ["Jan, de kraan lekt.", "0612345678.", "Ja, klopt."]
        assert message_from(turns, "de kraan lekt", read_back_at=2) == "Jan, de kraan lekt. 0612345678."

    def test_not_found(self):
        assert message_from(list(self.TURNS), "iets heel anders") == ""
        assert message_from(list(self.TURNS), "") == ""


class TestSpokenReply:
    def test_drops_repeated_sentences(self):
        assert spoken_reply("Prima. Wat is uw nummer? Prima. Wat is uw nummer?") == "Prima. Wat is uw nummer?"

    def test_joins_form_layout_into_sentences(self):
        assert spoken_reply("Naam: Jan\nNummer: 0612345678") == "Naam: Jan. Nummer: 0612345678."

    def test_drops_audio_tags_and_leading_fillers(self):
        assert spoken_reply("[thoughtfully] Hmhm. En uw nummer?") == "En uw nummer?"

    def test_without_fillers(self):
        assert without_fillers("Hmm… uhm, goed.") == "goed."


class TestSafeReaction:
    def test_plain_reaction_is_kept(self):
        assert safe_reaction("Dat klinkt ernstig.") == "Dat klinkt ernstig."

    def test_question_is_dropped(self):
        # Code asks "nog iets?" itself right after the reaction
        assert safe_reaction("Dat klinkt goed. Is er nog iets?") == "Dat klinkt goed."

    def test_advice_is_never_spoken(self):
        assert safe_reaction("Draai de hoofdkraan dicht.") == ""
        assert safe_reaction("U kunt beter 112 bellen.") == ""

    def test_callback_promise_is_never_spoken(self):
        assert safe_reaction("We bellen u zo snel mogelijk terug.") == ""
        assert safe_reaction("Er wordt contact met u opgenomen.") == ""

    def test_too_long_is_dropped(self):
        assert safe_reaction("Dat " * 30) == ""
