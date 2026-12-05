"""Language packs: how each country writes and says numbers, dates, phone numbers, postcodes, addresses, names."""

import datetime as dt

from voicebot.locale.nl import NL
from voicebot.locale.uk import UK
from voicebot.text.caller import clean_speech
from voicebot.text.phone import contains_number, number_note, phone_problem, spoken_digits
from voicebot.text.speakable import spell_number

SATURDAY = dt.date(2026, 12, 5)


class TestDutch:
    def test_tag(self):
        assert NL.tag == "nl-NL"

    def test_numbers_and_money(self):
        assert NL.numbers.number(1234.5, 1) == "1.234,5"
        assert NL.numbers.money(1234.5) == "€ 1.234,50"
        assert NL.numbers.money(-3) == "-€ 3,00"

    def test_dates_and_times(self):
        assert NL.dates.date(SATURDAY) == "05-12-2026"
        assert NL.dates.date(SATURDAY, long=True) == "zaterdag 5 december 2026"
        assert NL.dates.time(dt.time(14, 5)) == "14:05"

    def test_postcode(self):
        assert NL.postcode.normalize("1234ab") == "1234 AB"
        assert NL.postcode.normalize(" 1234 ab ") == "1234 AB"
        assert NL.postcode.normalize("0123 AB") is None  # never starts with 0
        assert NL.postcode.normalize("1234 SS") is None  # SA, SD, SS not used
        assert NL.postcode.normalize("12345") is None

    def test_address(self):
        fields = {"street": "Dorpsstraat", "house_number": "12", "addition": "A", "postcode": "1234 AB", "city": "Ede"}
        assert NL.address.format(fields) == "Dorpsstraat 12A\n1234 AB  Ede"
        assert NL.address.missing({"street": "Dorpsstraat", "city": "Ede"}) == ["house_number", "postcode"]

    def test_names(self):
        assert NL.names.tidy("Bill Van Asperen") == "Bill van Asperen"
        assert NL.names.tidy("Jan Van Der Berg") == "Jan van der Berg"
        assert NL.names.tidy("Jan de Koning") == "Jan de Koning"
        assert NL.names.tidy("Willem") == "Willem"
        assert NL.names.surname_alone("van Asperen") == "Van Asperen"

    def test_spelling(self):
        assert NL.spelling.spell("Ab 1") == "A van Anton, B van Bernard, 1"

    def test_phone_read_in_pairs(self):
        assert spell_number("0652015182", NL) == "nul zes, vijf twee, nul één, vijf één, acht twee"


class TestBritish:
    def test_tag(self):
        assert UK.tag == "en-GB"

    def test_numbers_and_money(self):
        assert UK.numbers.number(1234.5, 1) == "1,234.5"
        assert UK.numbers.money(1234.5) == "£1,234.50"

    def test_dates_and_times(self):
        assert UK.dates.date(SATURDAY) == "05/12/2026"
        assert UK.dates.date(SATURDAY, long=True) == "Saturday 5 December 2026"
        assert UK.dates.time(dt.time(14, 5)) == "2:05 pm"
        assert UK.dates.time(dt.time(0, 30)) == "12:30 am"

    def test_postcode(self):
        for raw, norm in (("sw1a1aa", "SW1A 1AA"), ("M1 1AE", "M1 1AE"), ("b338th", "B33 8TH"), ("cr2 6xh", "CR2 6XH")):
            assert UK.postcode.normalize(raw) == norm, raw
        assert UK.postcode.normalize("1234 AB") is None
        assert UK.postcode.normalize("SW1A 1CA") is None  # C is never in the inward code

    def test_address(self):
        fields = {
            "flat": "Flat 2",
            "house_number": "10",
            "street": "Downing Street",
            "city": "London",
            "postcode": "SW1A 2AA",
        }
        assert UK.address.format(fields) == "Flat 2\n10 Downing Street\nLondon\nSW1A 2AA"

    def test_names_have_no_particles(self):
        assert UK.names.tidy("Jane Van Dyke") == "Jane Van Dyke"

    def test_spelling(self):
        assert UK.spelling.spell("SW1") == "S for Sierra, W for Whiskey, 1"

    def test_phone_numbers_read_in_british_groups(self):
        assert spell_number("07700900123", UK) == "oh seven seven oh oh, nine oh oh, one two three"
        assert spell_number("02079460000", UK) == "oh two oh, seven nine four six, oh oh oh oh"
        assert spell_number("01214960000", UK) == "oh one two one, four nine six, oh oh oh oh"
        assert spell_number("08001234567", UK) == "oh eight oh oh, one two three, four five six seven"

    def test_digits_as_callers_say_them(self):
        assert spoken_digits("oh seven seven double oh, that's it", UK) == "07700"
        assert spoken_digits("zero two oh", UK) == "020"
        assert spoken_digits("triple 5", UK) == "555"

    def test_number_note(self):
        assert "valid number" in number_note("It's oh seven seven double oh, 900 123.", UK)
        # "Oh," is an interjection, not a zero
        assert "07700900123" in number_note("Oh, it's 07700 900 123.", UK)
        assert "11" in number_note("07700 900 12", UK)  # a digit short

    def test_phone_validity(self):
        assert phone_problem("07700900123", UK) is None
        assert phone_problem("+447700900123", UK) is None
        assert phone_problem("0770090012", UK) is not None  # a mobile number a digit short
        assert phone_problem("0169773456", UK) is None  # a few old 01 area codes have 10 digits
        assert phone_problem("077009001", UK) is not None
        assert contains_number(
            "Just to check: Jane, on oh seven seven oh oh, nine oh oh, one two three.", "07700900123", UK
        )

    def test_speech_cleaning(self):
        assert clean_speech("Yeah, so, er, the boiler is broken", UK) == "The boiler is broken"
        assert UK.advice.search("You should call 999.")
        assert not UK.advice.search("That sounds serious.")
