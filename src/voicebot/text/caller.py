"""The caller's words: cleaning speech, cues in it (informal address, goodbye), finding the message."""

import re

# The caller addressing the agent informally: "jij", "dank je", "heb je …", "hoi", "doei". Not "weet je": that is
# usually the generic "je" ("dan weet je het niet meer"), not said to the agent.
INFORMAL_ADDRESS = re.compile(
    r"\b(?:jij|jou|jouw|joh|hoi|doei|dank je|"
    r"(?:heb|hebt|kun|kan|wil|zou|hoor|snap|begrijp|spreek|zei|bedoel|ben) je)\b",
    re.IGNORECASE,
)
# Words around a name in an introduction: "Ja, met, uh, Jan." / "Hallo, u spreekt met Jan"
INTRO_WORDS = re.compile(
    r"\b(?:ja|nee|hallo|hoi|hey|goedemorgen|goedemiddag|goedenavond|dag|met|u|je|spreekt|dit|is|ik|ben|"
    r"uh+m*|uhm+|eh+m*)\b",
    re.IGNORECASE,
)


def informal_caller(text: str, first_turn: bool) -> bool:
    """Whether a caller turn shows an informal caller: "je" to the agent, or (first turn) only a first name."""
    if INFORMAL_ADDRESS.search(text):
        return True
    if first_turn:
        words = re.findall(r"[^\W\d_]+", INTRO_WORDS.sub(" ", text))
        return len(words) == 1 and words[0][:1].isupper()
    return False


# A caller winding down: no filler, the goodbye or next step is coming
CLOSING_WORDS = re.compile(r"\b(?:doei|dag|tot ziens|dat was het|dat is het|nee hoor|nee,? dank)\b", re.IGNORECASE)

# A filler sound with the commas around it: "hebben, uh, lekkage" becomes "hebben lekkage"
FILLER = re.compile(r"(?:,\s*)?(?<!\w)(?:u+h+m*|u+m+|e+h+m*|hm+)(?!\w)[,.]?", re.IGNORECASE)


def clean_speech(text: str) -> str:
    """The caller's words without filler sounds ("uh", "uhm", "eh"), sentences starting with a capital."""
    text = re.sub(r"\s+", " ", FILLER.sub("", text)).strip(" ,")
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    return re.sub(r"(^|[.?!]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), text)


def message_from(turns: list[str], begin: str, read_back_at: int | None = None) -> str:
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
            return clean_speech(" ".join(turns[i:end]))
    return ""
