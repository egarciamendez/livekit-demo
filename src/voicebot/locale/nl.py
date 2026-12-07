"""Dutch, in the Netherlands."""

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

NL = Locale(
    code="nl",
    region="NL",
    digits=("nul", "één", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen"),
    plus_word="plus",
    digit_aliases={"een": "1"},
    ambiguous_digit_words=re.compile(r"\been\b", re.IGNORECASE),
    numbers=NumberFormat(decimal=",", thousands=".", currency_symbol="€", symbol_first=True, symbol_space=True),
    dates=DateFormat(
        months=(
            "januari", "februari", "maart", "april", "mei", "juni",
            "juli", "augustus", "september", "oktober", "november", "december",
        ),
        weekdays=("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"),
        numeric="{d:02}-{m:02}-{y}",
        long="{weekday} {d} {month} {y}",
        clock_24h=True,
        timezone="Europe/Amsterdam",
    ),
    phone=PhoneFormat(
        country_code="31",
        # 0 or +31/0031, then 9 digits
        national=re.compile(r"^(?:0|(?:\+|00)31)[1-9]\d{8}$"),
        trunk_prefix="0",
        national_length=10,
        emergency=("112",),
        # Read in pairs (the default): "nul zes, vijf twee, ..."
    ),
    # 4 digits (not starting with 0), 2 letters; SA, SD and SS are not used
    postcode=Postcode(valid=re.compile(r"[1-9]\d{3} (?!SA|SD|SS)[A-Z]{2}"), example="1234 AB", space_at=4),
    # PostNL: two spaces between postcode and city
    address=AddressFormat(lines=("{street} {house_number}{addition}", "{postcode}  {city}")),
    names=NameFormat(
        particles=("van", "de", "der", "den", "het", "'t", "te", "ten", "ter", "op", "in", "aan", "uit", "bij", "onder"),
        honorifics=("meneer", "mevrouw"),
    ),
    spelling=SpellingAlphabet(
        words={
            "A": "Anton", "B": "Bernard", "C": "Cornelis", "D": "Dirk", "E": "Eduard", "F": "Ferdinand",
            "G": "Gerard", "H": "Hendrik", "I": "Izaak", "J": "Johan", "K": "Karel", "L": "Lodewijk", "M": "Maria",
            "N": "Nico", "O": "Otto", "P": "Pieter", "Q": "Quirinus", "R": "Richard", "S": "Simon", "T": "Teunis",
            "U": "Utrecht", "V": "Victor", "W": "Willem", "X": "Xantippe", "Y": "Ypsilon", "Z": "Zacharias",
        },
        template="{letter} van {word}",
    ),
    # A filler sound with the commas around it: "hebben, uh, lekkage" becomes "hebben lekkage"
    hesitation=re.compile(r"(?:,\s*)?(?<!\w)(?:u+h+m*|u+m+|e+h+m*|hm+|m{2,})(?!\w)[,.]?", re.IGNORECASE),
    lead_in=re.compile(r"^(?:(?:ja|jawel|nou|oké|ok|okay|hoor)\b[,.!]?\s*)+", re.IGNORECASE),
    # Absolute no-gos in a reaction, whatever the classifier says: a model judges the rest (voicemail.signals)
    advice=re.compile(
        r"\b(?:112|bel|belt|bellen|terugbel\w*|teruggebeld|contact|u moet|moet u|u kunt|kunt u|"
        r"komt er|er komt|komen eraan|we komen|wij komen|beloof\w*|vandaag nog|zo snel mogelijk|zo spoedig)\b",
        re.IGNORECASE,
    ),
    # Picked by ear on eleven_v4_turbo (scripts/filler_samples.py)
    fillers=Fillers(("Een moment.", "Even kijken.", "Ogenblikje.")),
    # Voxtral heard "nul zes" as "Nozes" and "Nou, ze is"
    speech_hints=("nul zes", "nul", "telefoonnummer", "postcode", "terugbellen"),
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
