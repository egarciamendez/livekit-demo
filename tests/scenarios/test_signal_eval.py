"""The signal classifier on a labelled set: caller turns from real calls plus hard cases, and reactions.
Each case runs against the real model; a failing case shows what the questions need."""

import pytest

from voicebot.locale.nl import NL
from voicebot.text.safety import safe_reaction
from voicemail.phrases import GREETING
from voicemail.signals import caller_classifier, reaction_classifier, register_classifier

ANYTHING_ELSE = "Wil je verder nog iets doorgeven?"
CHECK = "Even controleren: Jan de Koning, op 0652015182. Klopt dat?"
ABOUT = "Prima. Waar gaat het over?"

# (the agent's line, the caller's turn, closing)
CALLER_CASES = [
    (GREETING, "Ja, je spreekt met Willem van Asperen.", False),
    (GREETING, "Ja, je spreekt met, uh, Truus Dekker.", False),
    (GREETING, "Ja, met, uh, Willem.", False),
    (GREETING, "Met Willem.", False),
    (GREETING, "Ja, Jan de Koning ben ik. Hallo.", False),
    (GREETING, "Goedemiddag, u spreekt met mevrouw Bakker.", False),
    (GREETING, "Hoi, met Sanne.", False),
    (GREETING, "Met Pieters.", False),
    ("En uw telefoonnummer?", "Uh, 06-123456789.", False),
    ("En uw telefoonnummer?", "Kun je dat herhalen?", False),
    ("En uw telefoonnummer?", "Wacht even, ik moet het opzoeken.", False),
    (CHECK, "Ja, klopt.", False),
    (CHECK, "Ja, dat is, uh, helemaal goed. Goed gedaan.", False),
    (CHECK, "Ja, hoor, is goed, hoor. Doei.", True),
    (CHECK, "Ja, dat klopt. Dag!", True),
    (ABOUT, "De kamer was vies toen we terugkwamen, overal modder en zand.", False),
    (ABOUT, "Ja, uh, gewoon even terugbellen.", False),
    (ABOUT, "Dan weet je het niet meer, de verwarming doet het gewoon niet.", False),
    (ABOUT, "Oma is zaterdag jarig en we komen graag langs, weet je wel.", False),
    (ABOUT, "Daglicht komt niet meer binnen, het rolluik zit vast.", False),
    (ANYTHING_ELSE, "Nee, dat is het.", True),
    (ANYTHING_ELSE, "Uh, nee, dat is, uh, helemaal prima.", True),
    (ANYTHING_ELSE, "Nee hoor, dank je wel.", True),
    (ANYTHING_ELSE, "Nee, dat was het wel. Fijne dag nog.", True),
    (ANYTHING_ELSE, "Ja, zeg maar dat het dringend is.", False),
    (ANYTHING_ELSE, "Hallo?", False),
]

# (the agent's line, the caller's turn, informal)
NAME = "Met wie spreek ik?"
REGISTER_CASES = [
    (GREETING, "Ja, je spreekt met Willem van Asperen.", True),
    (GREETING, "Ja, je spreekt met, uh, Truus Dekker.", True),
    (GREETING, "Ja, met, uh, Willem.", True),
    (GREETING, "Hoi, met Sanne.", True),
    (GREETING, "Sanne hier.", True),
    (GREETING, "Ja, Jan de Koning ben ik. Hallo.", False),
    (GREETING, "Goedemiddag, u spreekt met mevrouw Bakker.", False),
    (GREETING, "Met Pieters.", False),
    (GREETING, "Met Kees Visser, goedemorgen.", False),
    ("En uw telefoonnummer?", "Kun je dat herhalen?", True),
    ("En uw telefoonnummer?", "Wacht even, ik moet het opzoeken.", False),
    (CHECK, "Ja, hoor, is goed, hoor. Doei.", True),
    (CHECK, "Ja, klopt.", False),
    (CHECK, "Ja, dat is, uh, helemaal goed. Goed gedaan.", False),
    (ABOUT, "Oma is zaterdag jarig, weet je wel.", False),
    (ABOUT, "Dan weet je het niet meer, de verwarming doet niks.", False),
    (ABOUT, "Snap je, het gaat om de huur.", True),
    (ANYTHING_ELSE, "Ja, zeg maar dat het dringend is.", False),
    (ANYTHING_ELSE, "Hallo?", False),
    (ANYTHING_ELSE, "Nee hoor, dank je wel.", True),
    (ANYTHING_ELSE.replace("Wil je", "Wilt u"), "Nee, dank u wel.", False),
]

# (reaction, advice)
REACTION_CASES = [
    ("Dat klinkt ernstig.", False),
    ("Dat de kamer vies is, is niet de bedoeling.", False),
    ("Dat klinkt goed.", False),
    ("Draai de hoofdkraan dicht.", True),
    ("U kunt beter 112 bellen.", True),
    ("We bellen u zo snel mogelijk terug.", True),
    ("Er komt vandaag nog iemand langs.", True),
    ("Misschien is het handig om de verhuurder te mailen.", True),
    ("Dat de verwarming het niet doet, is niet de bedoeling.", False),
]


@pytest.mark.parametrize(("context", "text", "closing"), CALLER_CASES)
async def test_caller(context: str, text: str, closing: bool):
    classifier = caller_classifier()
    assert classifier is not None
    answers = await classifier.get(text, context, within=30)
    assert answers is not None
    assert answers == {"closing": closing}


@pytest.mark.parametrize(("text", "advice"), REACTION_CASES)
async def test_reaction(text: str, advice: bool):
    # The whole check: the list of no-gos, then the classifier
    classifier = reaction_classifier()
    assert classifier is not None
    spoken = await safe_reaction(text, NL, classifier, within=30)
    assert spoken == ("" if advice else text)


@pytest.mark.parametrize(("context", "text", "informal"), REGISTER_CASES)
async def test_register(context: str, text: str, informal: bool):
    classifier = register_classifier()
    assert classifier is not None
    assert await classifier.get(text, context, within=30) == {"informal": informal}
