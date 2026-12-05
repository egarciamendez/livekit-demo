"""Phone numbers: validate, recognise in speech, and tell the model what code made of them."""

import re

from voicebot.locale import Locale

# International: + or 00, then 8-15 digits. National formats come from the Locale.
# A caller turn with fewer digits than this gets no note: it talks about a number rather than giving one
MIN_NUMBER_DIGITS = 6
PHONE_INTL = re.compile(r"^(?:\+|00)[1-9]\d{7,14}$")


def normalize_phone(raw: str) -> str:
    return re.sub(r"[\s\-.()/]", "", raw)


def spoken_digits(text: str, lang: Locale) -> str:
    """All digits in a line, in order, including digits said as words ("nul zes" -> "06", "double seven" -> "77")."""
    words = lang.digit_words
    out, repeat = [], 1
    for token in re.findall(r"\d+|[^\W\d_]+", text.lower()):
        if token in lang.digit_repeats:
            repeat = lang.digit_repeats[token]
            continue
        digits = token if token.isdigit() else words.get(token)
        if digits is None:
            repeat = 1
            continue
        out.append(digits[0] * repeat + digits[1:])
        repeat = 1
    return "".join(out)


def number_note(text: str, lang: Locale) -> str:
    """Code's verdict on the digits in the caller's turn `text`, for the model.

    The model miscounts digits ("06 52 01 51 82" -> "dat zijn negen cijfers") and, given just a count, still reads
    back without the name. So code decides: a valid number gets the exact read-back to say; anything else gets the
    count and what is wrong. Digits and digit words both count ("nul zes, 52 …"), except words that are only
    sometimes a digit (Dutch "een": usually the article).
    """
    digits = spoken_digits(lang.ambiguous_digit_words.sub(" ", text), lang)
    # Fewer digits is no attempt at a number but talk about one: "die laatste één moet na de eerste nul" counted as
    # "1110", and the note made the model say a phone number starts with 0
    if len(digits) < MIN_NUMBER_DIGITS:
        return ""
    number = "+" + digits if re.search(r"\+\s*\d", text) else digits
    if phone_problem(number, lang) is None:
        return lang.number_valid.format(number=number)
    return number_fault(number, lang).format(count=len(digits), digits=digits)


def number_fault(number: str, lang: Locale) -> str:
    """The note template for what is wrong with an invalid number: the more specific, the better the model's
    answer. With only "not valid" it still read the number back as if it were fine."""
    if number.startswith(("+", "00")) or not lang.phone.national_length:
        return lang.number_count
    if not number.startswith(lang.phone.trunk_prefix):
        return lang.number_prefix or lang.number_count
    if len(number) < lang.phone.national_length:
        return lang.number_short or lang.number_count
    if len(number) > lang.phone.national_length:
        return lang.number_long or lang.number_count
    return lang.number_count


def contains_number(text: str, number: str, lang: Locale) -> bool:
    """Whether `text` says phone number `number`, in digits or words, national or with the country code."""
    digits = spoken_digits(text, lang)
    cc = lang.phone.country_code
    if not cc:
        return normalize_phone(number).lstrip("+") in digits
    national = re.sub(rf"^(?:\+|00){cc}", "0", number)
    return national in digits or cc + national[1:] in digits


def phone_problem(number: str, lang: Locale) -> str | None:
    """Return a hint for the LLM if the number can't be right, else None."""
    if lang.phone.national.match(number) or PHONE_INTL.match(number):
        return None
    return lang.phone_invalid.format(number=number, count=sum(c.isdigit() for c in number))
