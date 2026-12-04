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

# Whether the caller is informal, asked on its own, with examples, to a fast model (REGISTER_MODEL): as part of a
# broader question, or left to the conversation model, it went wrong far too often. Asked next to the reply, so the
# switch to "je" applies from the reply after the informal turn (see VoicemailCall.follow_register).
REGISTER = (
    Signal(
        "informal",
        "Does the caller address the assistant informally? Informal means EITHER the caller says 'je', 'jij', 'jou' "
        "or 'jouw' TO the assistant (or greets it with 'hoi' or 'doei'), OR the caller introduces themselves with "
        "ONLY a first name (no surname). NOT informal: a general 'je' that is not aimed at the assistant ('dan weet "
        "je het niet meer', 'weet je wel'), commands or casual words without those pronouns ('wacht even', 'zeg "
        "maar', 'hallo', 'hoor'), 'u', or a first name plus surname. Examples: 'Met Willem.' -> true (first name only); 'Ja, je spreekt met "
        "Truus Dekker.' -> true ('je' to the assistant); 'Jan de Koning hier.' -> false; 'Zeg maar dat het dringend "
        "is.' -> false; 'Dan weet je het niet meer.' -> false; 'Wacht even.' -> false; 'Het is morgen, weet je wel.' "
        "-> false.",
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


def register_classifier() -> Classifier | None:
    return Classifier.from_env(
        "one turn of a Dutch caller talking to a voicemail assistant", REGISTER, model_var="REGISTER_MODEL"
    )


def reaction_classifier() -> Classifier | None:
    return Classifier.from_env("one sentence a voicemail assistant is about to say to a caller", REACTION)
