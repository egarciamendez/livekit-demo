"""The caller's words: cleaning speech, cues in it (informal address, goodbye), finding the message."""

import re

from voicebot.locale import Locale


def informal_caller(text: str, first_turn: bool, lang: Locale) -> bool:
    """Whether a caller turn shows an informal caller: "je" to the agent, or (first turn) only a first name."""
    if lang.informal_address is None:
        return False
    if lang.informal_address.search(text):
        return True
    if first_turn:
        words = re.findall(r"[^\W\d_]+", lang.intro_words.sub(" ", text))
        return len(words) == 1 and words[0][:1].isupper()
    return False


def is_closing(text: str, lang: Locale) -> bool:
    """Whether the caller is winding down ("doei", "dat was het")."""
    return bool(lang.closing_words.search(text))


def clean_speech(text: str, lang: Locale) -> str:
    """The caller's words as a message: without filler sounds ("uh", "uhm", "eh") and without the "ja," or "nou,"
    that opens a reply, sentences starting with a capital."""
    text = re.sub(r"\s+", " ", lang.hesitation.sub("", text)).strip(" ,")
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
