"""What a language pack holds. The generic code never contains words of a language; it gets them from a Locale."""

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Fillers:
    """Filler sounds spoken while the LLM is slow, by what the caller just said."""

    question: str  # the caller asked something
    long_turn: str  # the caller told a story
    default: str


@dataclass(frozen=True)
class Locale:
    code: str  # language code for STT and TTS, e.g. "nl"

    # --- Numbers ---------------------------------------------------------------------------------------------
    digits: tuple[str, ...]  # how 0-9 are read aloud
    plus_word: str  # how a leading + is read aloud
    # Other words that mean a digit when a caller says a number; "een" in Dutch is also the article
    digit_aliases: dict[str, str] = field(default_factory=dict)
    # Words that are a digit only sometimes: ignored when counting the digits of a number the caller gave
    ambiguous_digit_words: re.Pattern = re.compile(r"(?!)")
    country_code: str = ""  # e.g. "31"; national numbers start with a 0 instead
    phone_national: re.Pattern = re.compile(r"(?!)")  # a complete national number, separators removed
    trunk_prefix: str = "0"  # a national number starts with this
    national_length: int = 0  # digits in a national number, trunk prefix included; 0 = no fixed length

    # --- What the caller's words signal ------------------------------------------------------------------------
    hesitation: re.Pattern = re.compile(r"(?!)")  # "uh", "uhm", with the commas around them
    # Words that open a reply rather than the message: "ja", "nou", "oké" (only stripped at the very start)
    lead_in: re.Pattern = re.compile(r"(?!)")
    closing_words: re.Pattern = re.compile(r"(?!)")  # the caller winding down: "doei", "dat was het"
    # The caller addressing the agent informally; None for a language without a formal/informal distinction
    informal_address: re.Pattern | None = None
    intro_words: re.Pattern = re.compile(r"(?!)")  # words around a name in an introduction: "ja, met …"
    advice: re.Pattern = re.compile(r"(?!)")  # advice, instructions, promises: never spoken by the agent

    fillers: Fillers = Fillers("", "", "")

    # --- Notes from code to the model (format fields in braces) -------------------------------------------------
    note_wrapper: str = "[{note}]"  # around a note added to the caller's turn, so the model knows who said it
    phone_invalid: str = ""  # {number}, {count}
    number_valid: str = ""  # {number}
    number_count: str = ""  # {count}, {digits}: not valid, no specific reason
    number_short: str = ""  # {count}, {digits}: a digit or more missing
    number_long: str = ""  # {count}, {digits}: a digit or more too many
    number_prefix: str = ""  # {count}, {digits}: doesn't start with the trunk prefix or a country code

    @property
    def digit_words(self) -> dict[str, str]:
        """Every word for a digit, mapped to the digit."""
        return {word: str(i) for i, word in enumerate(self.digits)} | self.digit_aliases
