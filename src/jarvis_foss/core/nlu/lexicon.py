"""Data only: vocabulary and patterns for the smart parser.

No functions or parsing logic live here.
"""

# Contractions are expanded before tokens are matched.
CONTRACTIONS = {
    "don't": "do not",
    "don’t": "do not",
    "can't": "cannot",
    "can’t": "cannot",
    "won't": "will not",
    "won’t": "will not",
}

# Leading/filler words and phrases dropped during normalization.
DROP_WORDS = ("please", "jarvis")
DROP_PHRASES = ("can you", "could you")

# Torch synonyms: each entry may be one or more tokens.
TORCH = ("torch", "flashlight", "flash light", "light")

ON = "on"
OFF = "off"
POWER = {ON: True, OFF: False}

TURN = ("turn", "switch")
ARTICLES = ("the", "my")

NEGATIONS = ("do not", "never", "don't")
QUERY_WORDS = ("is",)

# A pattern element is one of:
#   {"kind": "literal", "word": "..."}
#   {"kind": "optional", "words": (...)}
#   {"kind": "synonym", "phrases": (...)}
#   {"kind": "slot", "name": "...", "values": {...}}
#
# Contractions are already expanded in ``NEGATIONS`` data for completeness;
# normalized tokens will contain "do not".
PATTERNS = (
    {
        "rule": "torch.smart.power_before",
        "intent": "torch.set",
        "elements": (
            {"kind": "optional", "words": TURN},
            {"kind": "slot", "name": "enabled", "values": POWER},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "synonym", "phrases": TORCH},
        ),
    },
    {
        "rule": "torch.smart.turn_before",
        "intent": "torch.set",
        "elements": (
            {"kind": "optional", "words": TURN},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "synonym", "phrases": TORCH},
            {"kind": "slot", "name": "enabled", "values": POWER},
        ),
    },
    {
        "rule": "torch.smart.bare",
        "intent": "torch.set",
        "elements": (
            {"kind": "synonym", "phrases": TORCH},
            {"kind": "slot", "name": "enabled", "values": POWER},
        ),
    },
)
