"""Phone numbers: validate, recognise in speech, and tell the model what code made of them."""

import re

from voicebot.text.speakable import DIGITS

# Dutch: 0 or +31/0031, then 9 digits. Other international: + or 00, then 8–15 digits.
PHONE_NL = re.compile(r"^(?:0|(?:\+|00)31)[1-9]\d{8}$")
PHONE_INTL = re.compile(r"^(?:\+|00)[1-9]\d{7,14}$")


def normalize_phone(raw: str) -> str:
    return re.sub(r"[\s\-.()/]", "", raw)


DIGIT_WORDS = {word: str(i) for i, word in enumerate(DIGITS)} | {"een": "1"}


def spoken_digits(text: str) -> str:
    """All digits in a line, in order, including digits written as Dutch words ("nul zes" -> "06")."""
    return "".join(
        token if token.isdigit() else DIGIT_WORDS[token]
        for token in re.findall(r"\d+|[^\W\d_]+", text.lower())
        if token.isdigit() or token in DIGIT_WORDS
    )


def number_note(text: str) -> str:
    """Code's verdict on the digits in the caller's turn `text`, for the model.

    The model miscounts digits ("06 52 01 51 82" -> "dat zijn negen cijfers") and, given just a count, still reads
    back without the name. So code decides: a valid number gets the exact read-back to say; anything else gets the
    count and what is wrong. Digits and digit words both count ("nul zes, 52 …"), except "een": that is usually
    the article.
    """
    digits = spoken_digits(re.sub(r"\been\b", " ", text, flags=re.IGNORECASE))
    if len(digits) < 3:
        return ""
    number = "+" + digits if re.search(r"\+\s*\d", text) else digits
    if phone_problem(number) is None:
        return (
            f"\n\nDe code heeft het nummer in het laatste antwoord van de beller gecontroleerd: {number} is een "
            f'geldig nummer. Ken je de naam al, lees dan voor: "Even controleren: <naam>, op {number}. Klopt dat?" '
            "Tel de cijfers niet zelf na."
        )
    return (
        f"\n\nIn het laatste antwoord van de beller staan precies {len(digits)} cijfers: {digits}. Dat is geen "
        "geldig nummer. Tel zelf niet na; gebruik deze telling."
    )


def contains_number(text: str, number: str) -> bool:
    """Whether `text` says phone number `number`, in digits or words, with 0 or +31/0031 in front."""
    digits = spoken_digits(text)
    national = re.sub(r"^(?:\+|00)31", "0", number)
    return national in digits or "31" + national[1:] in digits


def phone_problem(number: str) -> str | None:
    """Return a hint for the LLM if the number can't be right, else None."""
    if PHONE_NL.match(number) or PHONE_INTL.match(number):
        return None
    digits = sum(c.isdigit() for c in number)
    return (
        f"Het nummer '{number}' is geen geldig telefoonnummer ({digits} cijfers; een Nederlands nummer heeft er 10, "
        "beginnend met 0). Herhaal de cijfers die je hoorde en vraag of er een cijfer ontbreekt of te veel is."
    )
