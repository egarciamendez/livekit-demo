"""The agent's own words: what of an LLM reply is fit to speak."""

import re

# ElevenLabs audio tags ("[thoughtfully]") and filler sounds at the start of a reply ("Hmm… ", "Hmhm. ")
AUDIO_TAG = re.compile(r"\[[^\]\n]{1,40}\]\s*")
LEADING_FILLER = re.compile(r"^(?:(?:hm+(?:hm)?|uhm+|uh+)\b[.…,!]*\s*)+", re.IGNORECASE)


def without_fillers(text: str, phrases: tuple[str, ...] = ()) -> str:
    """Text without audio tags and without filler sounds at its start, nor the filler `phrases` ("Een moment.")."""
    text = LEADING_FILLER.sub("", AUDIO_TAG.sub("", text).strip()).strip()
    changed = True
    while changed:
        changed = False
        for phrase in phrases:
            if phrase and text.lower().startswith(phrase.lower()):
                text, changed = text[len(phrase) :].strip(), True
    return text


def without_address(sentence: str, honorifics: tuple[str, ...]) -> str:
    """The sentence without addressing the caller by honorific ("En uw nummer, meneer Jansen?" -> "En uw nummer?"):
    the model guesses meneer or mevrouw, and the prompt telling it not to didn't hold. Only as a form of address
    (at the start, or after a comma): a read-back "Even controleren: mevrouw Bakker, op …" stays."""
    if not honorifics:
        return sentence
    titles = "|".join(re.escape(h) for h in honorifics)
    name = r"(?:\s+[^\s,.?!:;]+){0,4}?"
    sentence = re.sub(rf"\s*,\s*(?:{titles}){name}(?=\s*[.?!,]|$)", "", sentence, flags=re.IGNORECASE)
    stripped = re.sub(rf"^(?:{titles}){name}\s*,\s*", "", sentence, flags=re.IGNORECASE)
    return stripped[:1].upper() + stripped[1:] if stripped != sentence else sentence


def spoken_reply(text: str, fillers: tuple[str, ...] = (), honorifics: tuple[str, ...] = ()) -> str:
    """What to speak of an LLM reply: one line of speech, each sentence once, no tags or fillers (`fillers`: the
    locale's filler phrases, which the model may copy from the history), and not addressing the caller by
    honorific (`honorifics`, see without_address).

    Models sometimes repeat (part of) a reply, or lay it out like a form ("Naam: …" on its own line). Every line
    becomes a sentence, and a sentence already said in this reply is dropped.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    joined = " ".join(line if line[-1] in ".?!…:," else line + "." for line in lines)
    seen: set[str] = set()
    sentences: list[str] = []
    for sentence in re.split(r"(?<=[.?!…])\s+", joined):
        sentence = without_address(without_fillers(sentence, fillers), honorifics)
        key = re.sub(r"\W+", " ", sentence.lower()).strip()
        if key and key not in seen:
            seen.add(key)
            sentences.append(sentence[:1].upper() + sentence[1:])
    return " ".join(sentences)
