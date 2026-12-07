"""What a language pack holds. The generic code never contains words of a language; it gets them from a Locale.

A Locale is one language in one country (Dutch in the Netherlands, English in the UK): the words the code says and
listens for, and how that country writes and says numbers, dates, phone numbers, postcodes, addresses and names
(see formats.py).
"""

import re
from dataclasses import dataclass, field

from voicebot.locale.formats import (
    NEVER,
    AddressFormat,
    DateFormat,
    NameFormat,
    NumberFormat,
    PhoneFormat,
    Postcode,
    SpellingAlphabet,
)


@dataclass(frozen=True)
class Fillers:
    """Short phrases spoken while the LLM is slow ("Een moment."), picked at random, never the same twice in a row.
    Calm and neutral: a "hmhm" sounded like agreeing, an "uhm" like hesitating."""

    phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Locale:
    code: str  # language code for STT and TTS, e.g. "nl", "en"
    region: str  # country, ISO 3166 alpha-2: "NL", "GB"

    # --- Digits, as said and heard ---------------------------------------------------------------------------
    digits: tuple[str, ...]  # how 0-9 are read aloud
    plus_word: str  # how a leading + is read aloud
    # Other words that mean a digit when a caller says a number; "een" in Dutch is also the article
    digit_aliases: dict[str, str] = field(default_factory=dict)
    # Words that are a digit only sometimes: ignored when counting the digits of a number the caller gave
    ambiguous_digit_words: re.Pattern = NEVER
    # Words that repeat the next digit: "double seven" -> 77
    digit_repeats: dict[str, int] = field(default_factory=dict)

    # --- How the country writes things ---------------------------------------------------------------------------
    numbers: NumberFormat = field(default_factory=NumberFormat)
    dates: DateFormat = field(default_factory=DateFormat)
    phone: PhoneFormat = field(default_factory=PhoneFormat)
    postcode: Postcode = field(default_factory=Postcode)
    address: AddressFormat = field(default_factory=AddressFormat)
    names: NameFormat = field(default_factory=NameFormat)
    spelling: SpellingAlphabet = field(default_factory=SpellingAlphabet)

    # --- What the caller's words signal ------------------------------------------------------------------------
    hesitation: re.Pattern = NEVER  # "uh", "uhm", with the commas around them
    # Words that open a reply rather than the message: "ja", "nou", "oké" (only stripped at the very start)
    lead_in: re.Pattern = NEVER
    advice: re.Pattern = NEVER  # absolute no-gos (calls, promises): never spoken by the agent

    fillers: Fillers = field(default_factory=Fillers)
    # Words and phrases the STT should expect, as callers say them ("nul zes" for a Dutch mobile number); used by
    # speech recognition that takes a vocabulary hint (Voxtral's context bias)
    speech_hints: tuple[str, ...] = ()

    # --- Notes from code to the model (format fields in braces) -------------------------------------------------
    note_wrapper: str = "[{note}]"  # around a note added to the caller's turn, so the model knows who said it
    phone_invalid: str = ""  # {number}, {count}
    number_valid: str = ""  # {number}
    number_count: str = ""  # {count}, {digits}: not valid, no specific reason
    number_short: str = ""  # {count}, {digits}: a digit or more missing
    number_long: str = ""  # {count}, {digits}: a digit or more too many
    number_prefix: str = ""  # {count}, {digits}: doesn't start with the trunk prefix or a country code

    @property
    def tag(self) -> str:
        """BCP 47 language tag: "nl-NL", "en-GB"."""
        return f"{self.code}-{self.region}"

    @property
    def digit_words(self) -> dict[str, str]:
        """Every word for a digit, mapped to the digit."""
        return {word: str(i) for i, word in enumerate(self.digits)} | self.digit_aliases
