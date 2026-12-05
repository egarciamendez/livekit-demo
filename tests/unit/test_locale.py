"""Language packs: how each country writes and says numbers, dates, phone numbers, postcodes, addresses, names."""

import datetime as dt

from voicebot.locale.nl import NL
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
