"""What code needs to know about the conversation that a word list can't tell: asked to a model (voicebot.signals)."""

from voicebot.signals import Classifier, Signal

# About each caller turn, asked once per turn, next to the main model's reply. Not the form of address: as a
# separate question the model got it wrong too often ("weet je wel", "zeg maar"); the main model mirrors the caller
# itself, and code follows what it says (see Voicemail.follow_register).
CALLER = (
    Signal(
        "closing",
        "Is the caller ending the conversation, or saying there is nothing more to add (a goodbye, or 'no, that was "
        "it' to 'anything else?')? Only confirming something ('yes, that's right') is not closing.",
    ),
)

# About the reaction the model wants spoken after the message: never advice or promises
REACTION = (
    Signal(
        "advice",
        "Does the text give advice, an instruction or a suggestion of what someone should do, give information, or "
        "promise or predict what will happen (such as being called back or someone coming)?",
    ),
)


def caller_classifier() -> Classifier | None:
    return Classifier.from_env("one turn of a caller in a phone call with a voicemail assistant", CALLER)


def reaction_classifier() -> Classifier | None:
    return Classifier.from_env("one sentence a voicemail assistant is about to say to a caller", REACTION)
