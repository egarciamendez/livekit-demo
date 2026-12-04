"""Phone numbers: validation, recognising them in speech, reading them aloud, counting digits for the model."""

from livekit.agents import llm

from agent import contains_number, digit_note, normalize_phone, phone_problem, spoken_digits
from spoken import speakable, speakable_stream


class TestValidation:
    def test_normalize_strips_separators(self):
        assert normalize_phone("06-52 01.51(82)") == "0652015182"

    def test_valid_numbers(self):
        for number in ("0652015182", "+31652015182", "0031652015182", "+4915123456789"):
            assert phone_problem(number) is None, number

    def test_too_short_explains_the_count(self):
        problem = phone_problem("065201518")
        assert problem is not None and "9 cijfers" in problem


class TestRecognition:
    def test_spoken_digits_reads_words_and_digits(self):
        assert spoken_digits("nul zes, 52 nul één") == "065201"

    def test_contains_number_in_digits_or_words(self):
        assert contains_number("Even controleren: Jan, op 0652015182. Klopt dat?", "0652015182")
        assert contains_number("nul zes vijf twee nul één vijf één acht twee", "0652015182")

    def test_contains_number_with_country_code(self):
        assert contains_number("op +31 6 52015182", "0652015182")
        assert contains_number("op 0652015182", "+31652015182")

    def test_other_number_is_not_contained(self):
        assert not contains_number("op 0652015183", "0652015182")


class TestReadingAloud:
    def test_ten_digits_in_pairs(self):
        assert speakable("0652015182") == "nul zes, vijf twee, nul één, vijf één, acht twee"

    def test_odd_count_ends_in_a_three(self):
        assert speakable("065201518") == "nul zes, vijf twee, nul één, vijf één acht"

    def test_plus(self):
        assert speakable("+31652015182").startswith("plus drie één, ")

    def test_years_and_times_stay(self):
        assert speakable("in 2026 om 14:30") == "in 2026 om 14:30"

    async def test_number_split_over_chunks_stays_intact(self):
        async def chunks():
            for c in ("Op 06 52", "01 51", "82. Klopt dat?"):
                yield c

        out = "".join([c async for c in speakable_stream(chunks())])
        assert out == "Op nul zes, vijf twee, nul één, vijf één, acht twee. Klopt dat?"


class TestDigitNote:
    @staticmethod
    def ctx(*user_lines: str) -> llm.ChatContext:
        ctx = llm.ChatContext()
        for line in user_lines:
            ctx.add_message(role="user", content=line)
        return ctx

    def test_valid_number_gets_the_read_back_to_say(self):
        note = digit_note(self.ctx("Jan.", "06 52 01 51 82"))
        assert "0652015182 is een geldig nummer" in note and "Even controleren: <naam>, op 0652015182" in note

    def test_counts_digit_words_but_not_the_article_een(self):
        assert "0652015182 is een geldig" in digit_note(self.ctx("Nul zes, 52 01 51 82."))
        assert "0652015182 is een geldig" in digit_note(self.ctx("Het is een mobiel: 06 52 01 51 82"))

    def test_country_code_keeps_its_plus(self):
        assert "+31652015182 is een geldig" in digit_note(self.ctx("+31 6 52 01 51 82"))

    def test_invalid_number_gets_the_count(self):
        assert "precies 9 cijfers: 065201518" in digit_note(self.ctx("06 52 01 51 8"))

    def test_nothing_without_digits(self):
        assert digit_note(self.ctx("Ik heb een vraag.")) == ""
        assert digit_note(llm.ChatContext()) == ""
