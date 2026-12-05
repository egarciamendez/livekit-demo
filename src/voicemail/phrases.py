"""Fixed sentences the voicemail speaks itself, per form of address, and the limits on a call."""

# Fixed opening, not generated: AI disclosure first. Always formal: nothing is known about the caller yet.
GREETING = (
    "Hallo. U spreekt met de digitale voicemail van de familie Van Asperen. "
    "Ik geef uw bericht graag door. "
    "Met wie spreek ik?"
)

# Safety net: after this many caller turns without a saved message, code ends the call
MAX_USER_TURNS = 14

# Forms of address. The call starts formal ("u") and switches to "je" for good once the caller is informal: says
# "je"/"jij" to the agent, or gives only a first name (asked to a model: voicemail.signals.REGISTER). Prompt and
# every fixed sentence follow the switch.
REGISTERS = {
    "u": {
        "aanspreekvorm": (
            '- Zeg "u" tegen de beller.\n'
            '- Noem de naam van de beller niet in je antwoorden (dus niet "Fijn, Willem"): een voornaam past niet bij\n'
            '  "u", en meneer of mevrouw kun je niet weten. Alleen bij het voorlezen ter controle noem je de naam.'
        ),
        "added": "Dat zet ik er ook bij.",
        "goodbye": "Dank u wel, uw bericht is genoteerd. We bellen u zo snel mogelijk terug. Tot ziens.",
        "ask_anything_else": "Wilt u verder nog iets doorgeven?",
        "goodbye_silent": "Ik hoor u helaas niet meer. Belt u gerust nog eens. Tot ziens.",
        "llm_failed": "Excuses, ik was u even kwijt. Wat zei u?",
        "goodbye_failure": (
            "Excuses, er is een technische storing. Ik heb genoteerd wat ik had. Belt u gerust later nog eens. "
            "Tot ziens."
        ),
        "goodbye_unclear": (
            "Het lukt me helaas niet goed u te verstaan. Ik heb genoteerd wat ik kon verstaan. "
            "Belt u gerust later nog eens. Tot ziens."
        ),
    },
    "je": {
        "aanspreekvorm": (
            '- De beller praat informeel, dus zeg "je" en "jij" tegen de beller, nooit "u" (ook "dank je", niet\n'
            '  "dank u").\n'
            "- Je mag de voornaam van de beller af en toe noemen, niet in elke zin. Bij het voorlezen ter controle\n"
            "  en in note_message gebruik je de volledige naam zoals de beller hem gaf, met achternaam."
        ),
        # Next to the caller's turn on every reply once informal (see Voicemail.code_note)
        "note": 'Spreek de beller aan met "je" en "jij", niet met "u" of "uw".',
        "added": "Dat zet ik er ook bij.",
        "goodbye": "Dank je wel, je bericht is genoteerd. We bellen je zo snel mogelijk terug. Dag!",
        "ask_anything_else": "Wil je verder nog iets doorgeven?",
        "goodbye_silent": "Ik hoor je helaas niet meer. Bel gerust nog eens. Dag!",
        "llm_failed": "Sorry, ik was je even kwijt. Wat zei je?",
        "goodbye_failure": "Sorry, er is een technische storing. Ik heb genoteerd wat ik had. Bel gerust later nog eens. Dag!",
        "goodbye_unclear": (
            "Het lukt me helaas niet goed je te verstaan. Ik heb genoteerd wat ik kon verstaan. "
            "Bel gerust later nog eens. Dag!"
        ),
    },
}
NOTED_URGENT = "Ik zet erbij dat het dringend is."
NOTED_URGENT_DONE = "Ik heb erbij gezet dat het dringend is."

# The reaction to the message waits this long for "is this advice?"; no answer means no reaction (it is optional)
REACTION_WAIT = 1.0
# finish without a message waits this long for the answer to "is the caller saying goodbye?" (normally there
# already: it is asked as soon as the caller's turn comes in)
GOODBYE_WAIT = 2.0
# The LLM failing this many calls in a row (each with its retries) ends the call from code
MAX_LLM_FAILURES = 2
# A silent caller (no message noted yet) is asked whether they are still there this many times, then the call ends
MAX_SILENCE_NUDGES = 2
SILENCE_NUDGE = (
    "De beller zegt al even niets. Vraag in één korte zin of de beller er nog is, of stel je laatste vraag nog eens "
    "in andere woorden."
)
