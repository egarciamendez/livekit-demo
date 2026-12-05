"""Phone numbers: validation, recognising them in speech, reading them aloud, counting digits for the model."""

from voicebot.locale.nl import NL
from voicebot.text.phone import contains_number, normalize_phone, number_note, phone_problem, spoken_digits
from voicebot.text.speakable import speakable, speakable_stream


class TestValidation:
    def test_normalize_strips_separators(self):
        assert normalize_phone("06-52 01.51(82)") == "0652015182"

    def test_valid_numbers(self):
        for number in ("0652015182", "+31652015182", "0031652015182", "+4915123456789"):
            assert phone_problem(number, NL) is None, number

    def test_too_short_explains_the_count(self):
        problem = phone_problem("065201518", NL)
        assert problem is not None and "9 cijfers" in problem


class TestRecognition:
    def test_spoken_digits_reads_words_and_digits(self):
        assert spoken_digits("nul zes, 52 nul één", NL) == "065201"

    def test_contains_number_in_digits_or_words(self):
        assert contains_number("Even controleren: Jan, op 0652015182. Klopt dat?", "0652015182", NL)
        assert contains_number("nul zes vijf twee nul één vijf één acht twee", "0652015182", NL)

    def test_contains_number_with_country_code(self):
        assert contains_number("op +31 6 52015182", "0652015182", NL)
        assert contains_number("op 0652015182", "+31652015182", NL)

    def test_other_number_is_not_contained(self):
        assert not contains_number("op 0652015183", "0652015182", NL)


class TestReadingAloud:
    def test_ten_digits_in_pairs(self):
        assert speakable("0652015182", NL) == "nul zes, vijf twee, nul één, vijf één, acht twee"

    def test_odd_count_ends_in_a_three(self):
        assert speakable("065201518", NL) == "nul zes, vijf twee, nul één, vijf één acht"

    def test_plus(self):
        assert speakable("+31652015182", NL).startswith("plus drie één, ")

    def test_years_and_times_stay(self):
        assert speakable("in 2026 om 14:30", NL) == "in 2026 om 14:30"

    async def test_number_split_over_chunks_stays_intact(self):
        async def chunks():
            for c in ("Op 06 52", "01 51", "82. Klopt dat?"):
                yield c

        out = "".join([c async for c in speakable_stream(chunks(), NL)])
        assert out == "Op nul zes, vijf twee, nul één, vijf één, acht twee. Klopt dat?"


class TestNumberNote:
    def test_valid_number_gets_the_read_back_to_say(self):
        note = number_note("06 52 01 51 82", NL)
        assert "0652015182 is een geldig nummer" in note and "Even controleren: <naam>, op 0652015182" in note

    def test_counts_digit_words_but_not_the_article_een(self):
        assert "0652015182 is een geldig" in number_note("Nul zes, 52 01 51 82.", NL)
        assert "0652015182 is een geldig" in number_note("Het is een mobiel: 06 52 01 51 82", NL)

    def test_country_code_keeps_its_plus(self):
        assert "+31652015182 is een geldig" in number_note("+31 6 52 01 51 82", NL)

    def test_invalid_number_says_what_is_wrong(self):
        assert "9 cijfers: 065201518" in number_note("06 52 01 51 8", NL) and "ontbreekt" in number_note(
            "06 52 01 51 8", NL
        )
        assert "te veel" in number_note("06 52 01 51 82 3", NL)
        assert "begint met 0" in number_note("Negen, acht, zeven, zes, vijf, vier, drie, twee, één, nul.", NL)
        for note in (number_note(x, NL) for x in ("06 52 01 51 8", "06 52 01 51 82 3", "98 76 54 32 10")):
            assert "Lees het niet voor" in note

    def test_nothing_without_digits(self):
        assert number_note("Ik heb een vraag.", NL) == ""
        # 5 Dec: a correction about digits got "a phone number starts with 0"
        correction = "Nee, die één in dat telefoonnummer, die laatste één, die moet eraf en er moet een één na de eerste nul."
        assert number_note(correction, NL) == ""
        assert number_note("", NL) == ""
