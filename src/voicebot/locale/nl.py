"""Dutch."""

import re

from voicebot.locale.base import Fillers, Locale

NL = Locale(
    code="nl",
    digits=("nul", "één", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen"),
    plus_word="plus",
    digit_aliases={"een": "1"},
    ambiguous_digit_words=re.compile(r"\been\b", re.IGNORECASE),
    country_code="31",
    # 0 or +31/0031, then 9 digits
    phone_national=re.compile(r"^(?:0|(?:\+|00)31)[1-9]\d{8}$"),
    trunk_prefix="0",
    national_length=10,
    # A filler sound with the commas around it: "hebben, uh, lekkage" becomes "hebben lekkage"
    hesitation=re.compile(r"(?:,\s*)?(?<!\w)(?:u+h+m*|u+m+|e+h+m*|hm+)(?!\w)[,.]?", re.IGNORECASE),
    lead_in=re.compile(r"^(?:(?:ja|jawel|nou|oké|ok|okay|hoor)\b[,.!]?\s*)+", re.IGNORECASE),
    closing_words=re.compile(r"\b(?:doei|dag|tot ziens|dat was het|dat is het|nee hoor|nee,? dank)\b", re.IGNORECASE),
    # The caller addressing the agent informally: "jij", "dank je", "heb je …", "hoi", "doei". Not "weet je": that
    # is usually the generic "je" ("dan weet je het niet meer"), not said to the agent.
    informal_address=re.compile(
        r"\b(?:jij|jou|jouw|joh|hoi|doei|dank je|je spreekt met|"
        r"(?:heb|hebt|kun|kan|wil|zou|hoor|snap|begrijp|spreek|zei|bedoel|ben) je)\b",
        re.IGNORECASE,
    ),
    # Words around a name in an introduction: "Ja, met, uh, Jan." / "Hallo, u spreekt met Jan"
    intro_words=re.compile(
        r"\b(?:ja|nee|hallo|hoi|hey|goedemorgen|goedemiddag|goedenavond|dag|met|u|je|spreekt|dit|is|ik|ben|"
        r"uh+m*|uhm+|eh+m*)\b",
        re.IGNORECASE,
    ),
    advice=re.compile(
        r"\b(?:u moet|moet u|u kunt|kunt u|u zou|zou u|probeer|zorg|draai|sluit|bel\b|belt u|doe\b|doet u|zet\b|zet u|"
        r"ga |gaat u|raad|advies|"
        r"tip|beter\b|112|we komen|wij komen|komt er|komen eraan|beloof|vandaag nog|meteen|direct|"
        # Callback promises: only the fixed goodbye talks about calling back
        r"teruggebeld|terugbel|bellen u|belt u terug|contact met u|contact op|zo snel mogelijk|zo spoedig)",
        re.IGNORECASE,
    ),
    # Bracketed text is an ElevenLabs audio tag (delivery instruction, not read aloud); picked by ear on
    # eleven_v4_turbo
    fillers=Fillers(question="[thinking] Hmm, even kijken…", long_turn="[thoughtfully] Hmhm.", default="Hmhm."),
    note_wrapper="[Notitie van de code, niet van de beller: {note}]",
    phone_invalid=(
        "Het nummer '{number}' is geen geldig telefoonnummer ({count} cijfers; een Nederlands nummer heeft er 10, "
        "beginnend met 0). Herhaal de cijfers die je hoorde en vraag of er een cijfer ontbreekt of te veel is."
    ),
    number_valid=(
        "De code heeft het nummer in het laatste antwoord van de beller gecontroleerd: {number} is een geldig "
        'nummer. Ken je de naam al, lees dan voor: "Even controleren: <naam>, op {number}. Klopt dat?" '
        "Tel de cijfers niet zelf na."
    ),
    number_count=(
        "In het laatste antwoord van de beller staan precies {count} cijfers: {digits}. Dat is geen geldig nummer. "
        "Tel zelf niet na; gebruik deze telling."
    ),
    number_short=(
        "In het laatste antwoord van de beller staan {count} cijfers: {digits}. Een Nederlands nummer heeft er 10, "
        "dus er ontbreekt iets en dit is geen geldig nummer. Lees het niet voor ter controle en vraag niet of het "
        "klopt. Noem de cijfers die je hoorde en vraag welk cijfer er ontbreekt. Tel zelf niet na."
    ),
    number_long=(
        "In het laatste antwoord van de beller staan {count} cijfers: {digits}. Een Nederlands nummer heeft er 10, "
        "dus er is een cijfer te veel en dit is geen geldig nummer. Lees het niet voor ter controle en vraag niet of "
        "het klopt. Noem de cijfers die je hoorde en vraag het nummer nog eens. Tel zelf niet na."
    ),
    number_prefix=(
        "In het laatste antwoord van de beller staan de cijfers {digits}. Een Nederlands telefoonnummer begint met "
        "0 (of +31), dit niet, dus het is geen geldig nummer. Lees het niet voor ter controle en vraag niet of het "
        "klopt. Zeg dat een telefoonnummer met een 0 begint en vraag het nummer nog eens."
    ),
)
