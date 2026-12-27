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
    "what's": "what is",
    "what’s": "what is",
    "whats": "what is",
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

# Words that identify a domain for safety checks (negation/questions).
DOMAIN_WORDS = (
    "battery",
    "volume",
    "brightness",
    "vibrate",
    "mute",
    "screen",
)

# Audio streams and aliases accepted by termux-volume.
DEFAULT_STREAM = "music"
STREAM_VALUES = {
    "alarm": "alarm",
    "music": "music",
    "media": "music",
    "notification": "notification",
    "ring": "ring",
    "system": "system",
    "call": "call",
}

# Numbers may be written as digits or words.
NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}

PERCENT_SUFFIX = "%"
PERCENT_WORDS = ("percent", "%")

# Relative or symbolic value words.
VALUE_WORDS = {
    "half": "half",
    "max": "max",
    "full": "max",
    "mute": "mute",
}

VALUE_FORMS = ("number", "percent", "half", "max", "mute")
NUMBER_FORMS = ("number",)

SET_WORDS = ("set", "change", "put")
TO_WORDS = ("to",)
FOR_WORDS = ("for",)
SCREEN_WORDS = ("screen",)
VIBRATE_UNITS = ("second", "seconds")

# A pattern element is one of:
#   {"kind": "literal", "word": "..."}
#   {"kind": "optional", "words": (...)}
#   {"kind": "synonym", "phrases": (...)}
#   {"kind": "slot", "name": "...", "values": {...}, "optional": bool}
#   {"kind": "value", "name": "...", "forms": (...)}
#
# Patterns may also include a "fixed" dict whose bindings are overlaid by
# any bindings captured during matching.
PATTERNS = (
    # --- torch ---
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
    {
        "rule": "torch.smart.would_like",
        "intent": "torch.set",
        "elements": (
            {"kind": "literal", "word": "i"},
            {"kind": "literal", "word": "would"},
            {"kind": "literal", "word": "like"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "synonym", "phrases": TORCH},
            {"kind": "literal", "word": "to"},
            {"kind": "literal", "word": "be"},
            {"kind": "literal", "word": "turned"},
            {"kind": "slot", "name": "enabled", "values": POWER},
        ),
    },
    {
        "rule": "torch.smart.must_turn",
        "intent": "torch.set",
        "elements": (
            {"kind": "synonym", "phrases": TORCH},
            {"kind": "literal", "word": "must"},
            {"kind": "literal", "word": "turn"},
            {"kind": "slot", "name": "enabled", "values": POWER},
            {"kind": "literal", "word": "now"},
        ),
    },
    {
        "rule": "torch.smart.can_be_turned",
        "intent": "torch.set",
        "elements": (
            {"kind": "literal", "word": "can"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "synonym", "phrases": TORCH},
            {"kind": "literal", "word": "be"},
            {"kind": "literal", "word": "turned"},
            {"kind": "slot", "name": "enabled", "values": POWER},
        ),
    },
    # --- battery.get ---
    {
        "rule": "battery.smart.what_at",
        "intent": "battery.get",
        "elements": (
            {"kind": "literal", "word": "what"},
            {"kind": "literal", "word": "is"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "literal", "word": "battery"},
            {"kind": "optional", "words": ("at", "level")},
        ),
    },
    {
        "rule": "battery.smart.how_much_left",
        "intent": "battery.get",
        "elements": (
            {"kind": "literal", "word": "how"},
            {"kind": "literal", "word": "much"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "literal", "word": "battery"},
            {"kind": "literal", "word": "is"},
            {"kind": "literal", "word": "left"},
        ),
    },
    {
        "rule": "battery.smart.level",
        "intent": "battery.get",
        "elements": (
            {"kind": "literal", "word": "battery"},
            {"kind": "literal", "word": "level"},
        ),
    },
    {
        "rule": "battery.smart.check",
        "intent": "battery.get",
        "elements": (
            {"kind": "literal", "word": "check"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "literal", "word": "battery"},
            {"kind": "optional", "words": ("level",)},
        ),
    },
    # --- volume.get ---
    {
        "rule": "volume.smart.get_what",
        "intent": "volume.get",
        "elements": (
            {"kind": "literal", "word": "what"},
            {"kind": "literal", "word": "is"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "literal", "word": "volume"},
        ),
    },
    {
        "rule": "volume.smart.get_show",
        "intent": "volume.get",
        "elements": (
            {"kind": "literal", "word": "show"},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "literal", "word": "volume"},
        ),
    },
    # --- volume.set ---
    {
        "rule": "volume.smart.set",
        "intent": "volume.set",
        "fixed": {"stream": DEFAULT_STREAM},
        "elements": (
            {"kind": "optional", "words": SET_WORDS},
            {"kind": "optional", "words": ARTICLES},
            {
                "kind": "slot",
                "name": "stream",
                "values": STREAM_VALUES,
                "optional": True,
            },
            {"kind": "literal", "word": "volume"},
            {"kind": "optional", "words": TO_WORDS},
            {"kind": "value", "name": "value", "forms": VALUE_FORMS},
        ),
    },
    {
        "rule": "volume.smart.mute",
        "intent": "volume.set",
        "fixed": {
            "stream": DEFAULT_STREAM,
            "value": {"type": "mute"},
        },
        "elements": (
            {"kind": "literal", "word": "mute"},
            {"kind": "optional", "words": ARTICLES},
            {
                "kind": "slot",
                "name": "stream",
                "values": STREAM_VALUES,
                "optional": True,
            },
            {"kind": "optional", "words": ("volume",)},
        ),
    },
    # --- brightness.set ---
    {
        "rule": "brightness.smart.set",
        "intent": "brightness.set",
        "elements": (
            {"kind": "optional", "words": ("set",)},
            {"kind": "optional", "words": ARTICLES},
            {"kind": "optional", "words": SCREEN_WORDS},
            {"kind": "literal", "word": "brightness"},
            {"kind": "optional", "words": TO_WORDS},
            {"kind": "value", "name": "value", "forms": VALUE_FORMS},
        ),
    },
    # --- vibrate ---
    {
        "rule": "vibrate.smart",
        "intent": "vibrate",
        "elements": (
            {"kind": "literal", "word": "vibrate"},
            {"kind": "optional", "words": FOR_WORDS},
            {"kind": "value", "name": "value", "forms": NUMBER_FORMS},
            {"kind": "optional", "words": VIBRATE_UNITS},
        ),
    },
)
