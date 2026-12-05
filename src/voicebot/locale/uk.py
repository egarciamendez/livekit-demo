"""English, in the United Kingdom."""

import re

from voicebot.locale.base import Fillers, Locale
from voicebot.locale.formats import (
    AddressFormat,
    DateFormat,
    NameFormat,
    NumberFormat,
    PhoneFormat,
    Postcode,
    SpellingAlphabet,
)

# Area codes of the form 011x and 01x1 have a four-digit code: 0121 496 0000
_FOUR_DIGIT_AREAS = ("0113", "0114", "0115", "0116", "0117", "0118", "0121", "0131", "0141", "0151", "0161", "0191")

UK = Locale(
    code="en",
    region="GB",
    # Phone numbers are read with "oh" for 0
    digits=("oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"),
    plus_word="plus",
    digit_aliases={"zero": "0", "nought": "0"},
    # "Oh, it's ..." is not a zero: "oh" followed by punctuation
    ambiguous_digit_words=re.compile(r"\boh\b(?=\s*[,.!?])", re.IGNORECASE),
    digit_repeats={"double": 2, "treble": 3, "triple": 3},
    numbers=NumberFormat(
        decimal=".", thousands=",", currency_symbol="£", symbol_first=True, symbol_space=False, distance_unit="mi"
    ),
    dates=DateFormat(
        months=(
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ),
        weekdays=("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        numeric="{d:02}/{m:02}/{y}",
        long="{weekday} {d} {month} {y}",
        clock_24h=False,
        timezone="Europe/London",
    ),
    phone=PhoneFormat(
        country_code="44",
        # 0 or +44/0044, then 10 digits; a few old 01 area codes (016977) have 9
        national=re.compile(r"^(?:0|(?:\+|00)44)(?:[2-9]\d{9}|1\d{8,9})$"),
        trunk_prefix="0",
        national_length=11,
        emergency=("999", "112"),
        spoken_groups=(
            ("07", (5, 3, 3)),  # mobile: 07700 900 123
            ("02", (3, 4, 4)),  # London, Cardiff, ...: 020 7946 0000
            *((area, (4, 3, 4)) for area in _FOUR_DIGIT_AREAS),  # 0121 496 0000
            ("01", (5, 3, 3)),  # other geographic: 01632 960 000
            ("03", (4, 3, 4)),  # 0300 123 4567
            ("08", (4, 3, 4)),  # 0800 123 4567
        ),
    ),
    # Outward code (area, district) and inward code (sector, unit): SW1A 1AA, M1 1AE, B33 8TH
    postcode=Postcode(
        valid=re.compile(
            r"GIR 0AA|[A-PR-UWYZ](?:\d{1,2}|[A-HK-Y]\d{1,2}|\d[A-HJKPSTUW]|[A-HK-Y]\d[ABEHMNPRV-Y]) \d[ABD-HJLNP-UW-Z]{2}"
        ),
        example="SW1A 1AA",
        space_at=-3,
    ),
    # Royal Mail: house number before the street, post town and postcode on lines of their own
    address=AddressFormat(
        lines=("{flat}", "{building}", "{house_number} {street}", "{locality}", "{city}", "{postcode}"),
        required=("house_number", "street", "city", "postcode"),
    ),
    names=NameFormat(honorifics=("Mr", "Mrs", "Ms", "Miss", "Dr")),
    spelling=SpellingAlphabet(
        words={
            "A": "Alfa", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "G": "Golf",
            "H": "Hotel", "I": "India", "J": "Juliett", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November",
            "O": "Oscar", "P": "Papa", "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango", "U": "Uniform",
            "V": "Victor", "W": "Whiskey", "X": "X-ray", "Y": "Yankee", "Z": "Zulu",
        },
        template="{letter} for {word}",
    ),
    # A filler sound with the commas around it: "we have, er, a leak" becomes "we have a leak"
    hesitation=re.compile(r"(?:,\s*)?(?<!\w)(?:u+h+m*|u+m+|e+r+m*|hm+|m{2,})(?!\w)[,.]?", re.IGNORECASE),
    lead_in=re.compile(r"^(?:(?:yes|yeah|yep|well|ok|okay|right|so)\b[,.!]?\s*)+", re.IGNORECASE),
    # Absolute no-gos in a reaction, whatever the classifier says: a model judges the rest
    advice=re.compile(
        r"\b(?:999|112|111|call\w*|ring\w*|phone (?:you|them|back)|get back to you|contact\w*|you should|you must|"
        r"you need to|you can|someone will|we will|we'll|on (?:their|his|her|our) way|promise\w*|"
        r"as soon as possible|asap|straight away)\b",
        re.IGNORECASE,
    ),
    # Bracketed text is an ElevenLabs audio tag (delivery instruction, not read aloud); not yet tried by ear in English
    fillers=Fillers(question="[thinking] Hmm, let me see…", long_turn="[thoughtfully] Mm-hmm.", default="Mm-hmm."),
    note_wrapper="[Note from the code, not from the caller: {note}]",
    phone_invalid=(
        "The number '{number}' is not a valid phone number ({count} digits; a UK number has 11, starting with 0). "
        "Repeat the digits you heard and ask whether a digit is missing or one too many."
    ),
    number_valid=(
        "The code checked the number in the caller's last answer: {number} is a valid number. If you already know "
        'the name, read back: "Just to check: <name>, on {number}. Is that right?" Do not count the digits yourself.'
    ),
    number_count=(
        "The caller's last answer has exactly {count} digits: {digits}. That is not a valid number. Do not count "
        "them yourself; use this count."
    ),
    number_short=(
        "The caller's last answer has {count} digits: {digits}. A UK number has 11, so something is missing and "
        "this is not a valid number. Do not read it back to check and do not ask whether it is right. Say the "
        "digits you heard and ask which digit is missing. Do not count them yourself."
    ),
    number_long=(
        "The caller's last answer has {count} digits: {digits}. A UK number has 11, so there is a digit too many "
        "and this is not a valid number. Do not read it back to check and do not ask whether it is right. Say the "
        "digits you heard and ask for the number again. Do not count them yourself."
    ),
    number_prefix=(
        "The caller's last answer has the digits {digits}. A UK phone number starts with 0 (or +44); this one "
        "does not, so it is not a valid number. Do not read it back to check and do not ask whether it is right. "
        "Say that a phone number starts with 0 and ask for the number again."
    ),
)
