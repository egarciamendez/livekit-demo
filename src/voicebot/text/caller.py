"""The caller's words: cleaning speech, finding the message."""

import re

from voicebot.locale import Locale

# A word (letters, with an apostrophe inside: "z'n"). Two or three words repeated right away are a stutter; one
# word only when a comma separates them ("z'n, z'n"): "dat dat" is often just Dutch ("ik weet dat dat klopt")
_WORD = r"[^\W\d_]+(?:['’][^\W\d_]+)*"
_REPEAT_WORDS = re.compile(rf"\b({_WORD}(?:[\s,]+{_WORD}){{1,2}})(?:[\s,]+\1\b)+", re.IGNORECASE)
_REPEAT_WORD = re.compile(rf"\b({_WORD})(?:\s*,\s*\1\b)+", re.IGNORECASE)
# A broken-off start of the next word: "d-dat"
_FALSE_START = re.compile(r"\b([^\W\d_]{1,2})-(?=\1)", re.IGNORECASE)


def without_stutter(text: str) -> str:
    """Words said twice in a row once ("ik had, ik had hem" -> "ik had hem"), no false starts ("d-dat" -> "dat").
    Digits are left alone: a repeated digit is part of a number."""
    return _REPEAT_WORD.sub(r"\1", _REPEAT_WORDS.sub(r"\1", _FALSE_START.sub("", text)))


def clean_speech(text: str, lang: Locale) -> str:
    """The caller's words as a message: without filler sounds ("uh", "uhm", "eh"), stutters, and the "ja," or
    "nou," that opens a reply; sentences starting with a capital."""
    text = re.sub(r"\s+", " ", lang.hesitation.sub("", text)).strip(" ,")
    text = without_stutter(text)
    text = lang.lead_in.sub("", text)
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    return re.sub(r"(^|[.?!]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), text)


def ends_with(turns: list[str], message: str, lang: Locale) -> bool:
    """Whether the caller's last turn is part of `message`: the caller has only just told it. Not so when the message
    came earlier and the last turn was something else, such as the "ja, klopt" to a read-back."""
    last = clean_speech(turns[-1], lang).lower().rstrip(".?!") if turns else ""
    return bool(last) and last in message.lower()


def message_from(turns: list[str], begin: str, lang: Locale, read_back_at: int | None = None) -> str:
    """The caller's message, taken from what they literally said rather than retyped by the LLM.

    `turns` are the caller's turns; `begin` is how the message starts, as the LLM quotes it. The message is the
    whole turn where `begin` last occurs, through the later turns. The whole turn, not from `begin` on: the LLM
    sometimes quotes from the middle and would cut off the caller's first sentence ("ik wil dat jullie even
    terugbellen, want …"). A message told before the read-back stops there: the turns after it are the caller's
    answer to the read-back, not the message. Returns "" when `begin` is not found.
    """
    words = re.findall(r"\w+", begin.lower())
    if not words:
        return ""
    # Words in order, allowing punctuation and up to two skipped words in between (fillers, or a word the LLM
    # left out when quoting: "er moet snel" for "er moet echt snel")
    gap = r"\W+(?:\w+\W+){0,2}?"
    pattern = re.compile(gap.join(map(re.escape, words)), re.IGNORECASE)
    for i in range(len(turns) - 1, -1, -1):
        if pattern.search(turns[i]):
            end = read_back_at if read_back_at is not None and i < read_back_at else len(turns)
            return clean_speech(" ".join(turns[i:end]), lang)
    return ""
