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
    "who's": "who is",
    "who’s": "who is",
}

# Leading/filler words and phrases dropped during normalization.
DROP_WORDS = ("please", "jarvis")
DROP_PHRASES = ("can you", "could you", "would you", "will you")

# Torch synonyms: each entry may be one or more tokens.
TORCH = ("torch", "flashlight", "flash light", "light", "flash")

ON = "on"
OFF = "off"
POWER = {ON: True, OFF: False}

TURN = ("turn", "switch")
ARTICLES = ("the", "my")

NEGATIONS = ("do not", "don't", "never", "not")
QUERY_WORDS = ("is", "are", "am", "was", "were", "did", "do", "does", "have", "has")

# Words that identify a domain for safety checks (negation/questions).
DOMAIN_WORDS = (
    "battery",
    "volume",
    "brightness",
    "vibrate",
    "mute",
    "screen",
    "wifi",
    "wi-fi",
    "wireless",
    "network",
    "networks",
    "mobile",
    "cellular",
    "carrier",
    "sim",
    "sensor",
    "sensors",
    "light",
    "lux",
    "bright",
    "compass",
    "heading",
    "direction",
    "facing",
    "accelerometer",
    "acceleration",
    "magnetometer",
    "magnetic",
    "field",
    "sound",
    "location",
    "gps",
    "where",
    "photo",
    "picture",
    "pic",
    "image",
    "photograph",
    "selfie",
    "camera",
    "cameras",
    "record",
    "recording",
    "audio",
    "voice",
    "memo",
    "microphone",
    "mic",
    "media",
    "music",
    "song",
    "track",
    "playback",
    "playing",
    "play",
    "pause",
    "resume",
    "stop",
    "start",
    "listen",
    "listening",
    "speech",
    "dictation",
    "say",
    "speak",
    "toast",
    "notify",
    "notification",
    "notifications",
    "copy",
    "clip",
    "clipboard",
    "paste",
    "ask",
    "dialog",
    "question",
    "share",
    "send",
    "open",
    "file",
    "wake",
    "wakelock",
    "awake",
    "wakeup",
    "sleep",
    "sleeping",
    "asleep",
    "fingerprint",
    "fingerprints",
    "biometric",
    "biometrics",
    "authenticate",
    "authentication",
    "auth",
    "verify",
    "verification",
    "confirm",
    "confirmation",
    "unlock",
    "identity",
    "scan",
    "rescan",
    "scanning",
    "pick",
    "picking",
    "choose",
    "select",
    "grab",
    "browse",
    "import",
    "document",
    "documents",
    "scanner",
    "gallery",
    "contact",
    "contacts",
    "call",
    "calls",
    "calling",
    "phone",
    "ring",
    "ringing",
)

# Extra grammar vocabulary for the extended smart commands.
GENERAL_ARTICLES = ("the", "a", "an", "my", "this", "our", "your")

WIFI_NOUNS = ("wifi", "wi-fi", "wireless", "network")
WIFI_VERBS = ("show", "check", "get", "display", "view", "tell")
WIFI_STATUS_WORDS = ("status", "info", "information", "name", "details")

LOCATION_NOUNS = ("location", "position", "coordinates")
LOCATION_VERBS = ("show", "check", "get", "find", "tell", "give", "locate")
LOCATION_STATUS_WORDS = ("status", "info", "information")

PHOTO_VERBS = ("take", "snap", "capture", "shoot", "grab")
PHOTO_NOUNS = ("photo", "picture", "pic", "image", "photograph")
CAMERA_CONNECTORS = ("with", "using", "from", "on")
CAMERA_VALUES = {"front": "front", "back": "back"}

RECORD_START_VERBS = ("start", "begin", "record")
RECORD_STOP_VERBS = ("stop", "end", "finish", "halt")
RECORD_OBJECTS = (
    "recording",
    "audio",
    "voice",
    "sound",
    "memo",
    "voice memo",
    "voice recording",
    "audio recording",
    "audio memo",
    "voice note",
)
RECORD_TAIL_WORDS = ("audio", "voice", "sound")

MEDIA_PAUSE_VERBS = ("pause", "suspend", "hold")
MEDIA_RESUME_VERBS = ("resume", "continue", "unpause")
MEDIA_STOP_VERBS = ("stop", "end", "halt", "kill")
MEDIA_OBJECTS = (
    "music",
    "song",
    "media",
    "audio",
    "track",
    "playback",
    "playing",
    "video",
    "player",
    "music playback",
    "song playback",
    "media playback",
    "audio playback",
)

LISTEN_TARGETS = ("me", "my voice", "my command", "what i say", "my request")
LISTEN_TAIL_WORDS = ("now", "up", "carefully", "closely")

CAMERA_INFO_VERBS = ("show", "check", "get", "display", "list", "view", "see", "find", "tell", "give")
CAMERA_INFO_NOUNS = ("camera", "cameras")
CAMERA_INFO_STATUS_WORDS = (
    "info",
    "information",
    "details",
    "specification",
    "specifications",
    "specs",
    "resolution",
    "resolutions",
    "status",
    "list",
    "capabilities",
)

AUDIO_INFO_VERBS = ("show", "check", "get", "display", "view", "list", "tell", "give", "see")
AUDIO_INFO_NOUNS = ("audio", "sound", "speaker", "speakers")
AUDIO_INFO_STATUS_WORDS = (
    "info",
    "information",
    "details",
    "status",
    "configuration",
    "config",
    "state",
    "devices",
    "device",
    "profile",
    "settings",
)

SENSOR_VERBS = ("list", "show", "check", "get", "display", "view", "find", "detect", "tell", "give", "see")
SENSOR_NOUNS = ("sensor", "sensors")
SENSOR_STATUS_WORDS = (
    "list",
    "info",
    "information",
    "details",
    "status",
    "available",
)

NETWORK_VERBS = ("show", "check", "get", "display", "view", "tell", "give", "see")
NETWORK_NOUNS = (
    "network",
    "mobile network",
    "cellular network",
    "cell network",
    "phone network",
    "mobile data",
    "sim card",
    "sim",
    "cellular",
    "mobile",
    "carrier",
    "operator",
)
NETWORK_STATUS_WORDS = (
    "status",
    "info",
    "information",
    "details",
    "state",
    "type",
    "name",
    "operator",
    "carrier",
    "data",
    "connection",
)

# Domain words used to classify non-executing state questions.
QUERY_DOMAIN_WORDS = {
    "query_wifi": ("wifi", "wi-fi", "wireless", "network"),
    "query_location": ("location", "gps", "position", "coordinates"),
    "query_photo": ("photo", "picture", "pic", "image", "selfie", "camera"),
    "query_record": ("record", "recording", "microphone", "mic"),
    "query_media": (
        "media",
        "music",
        "song",
        "track",
        "playback",
        "playing",
        "pause",
        "resume",
    ),
    "query_listen": ("listen", "listening", "dictation"),
    "query_wake": ("wake", "wakelock", "awake", "sleep", "asleep"),
    "query_fingerprint": (
        "fingerprint",
        "fingerprints",
        "biometric",
        "biometrics",
        "authenticate",
        "authentication",
    ),
    "query_scan": ("scan", "rescan", "scanning", "scanner"),
    "query_pick": ("pick", "picked", "picking", "picker"),
    "query_call": (
        "call",
        "calls",
        "called",
        "calling",
        "phone",
        "ring",
        "rang",
        "ringing",
    ),
}

# --- wake lock ---
WAKE_TARGETS = ("wake lock", "wake-lock", "wakelock", "wake")
WAKE_POWER = {
    "on": True,
    "off": False,
    "enable": True,
    "enabled": True,
    "disable": False,
    "disabled": False,
    "activate": True,
    "activated": True,
    "deactivate": False,
    "deactivated": False,
    "start": True,
    "stop": False,
    "acquire": True,
    "release": False,
    "hold": True,
    "active": True,
    "inactive": False,
}
POWER_VERBS = (
    "turn",
    "switch",
    "set",
    "keep",
    "leave",
    "make",
    "power",
)
AWAKE_TARGETS = ("screen", "display", "phone", "device", "cpu", "system")

# --- wifi on/off ---
WIFI_TARGETS = (
    "wifi",
    "wi-fi",
    "wireless",
    "wifi connection",
    "wi-fi connection",
)
WIFI_POWER = WAKE_POWER

# --- fingerprint ---
FINGERPRINT_VERBS = (
    "verify",
    "check",
    "confirm",
    "authenticate",
    "auth",
    "unlock",
    "use",
    "scan",
    "read",
    "test",
    "try",
)
FINGERPRINT_CONNECTORS = ("with", "using", "via", "by")
FINGERPRINT_NOUNS = (
    "fingerprint",
    "fingerprints",
    "finger print",
    "finger prints",
    "biometric",
    "biometrics",
    "biometric auth",
    "biometric authentication",
    "fingerprint auth",
    "fingerprint authentication",
    "fingerprint unlock",
    "fingerprint login",
    "fingerprint sensor",
    "biometric login",
    "biometric unlock",
    "biometric verification",
    "biometric verify",
    "biometric scan",
)
FINGERPRINT_SUFFIX_WORDS = (
    "auth",
    "authentication",
    "verification",
    "verify",
    "unlock",
    "login",
    "scan",
    "check",
    "sensor",
    "scanner",
)

# --- media scan ---
SCAN_VERBS = ("scan", "rescan", "index")
SCAN_ADD_VERBS = ("add", "include", "register")
SCAN_UPDATE_VERBS = ("update", "refresh", "rebuild", "reindex")
SCAN_OBJECTS = (
    "file",
    "files",
    "directory",
    "directories",
    "path",
    "media",
    "photo",
    "picture",
    "image",
    "document",
    "song",
    "video",
    "audio",
)
SCAN_NATURAL_LEADING = (
    "for",
    "file",
    "files",
    "directory",
    "directories",
    "path",
    "media",
    "photo",
    "picture",
    "image",
    "document",
    "song",
    "video",
    "audio",
)
SCAN_LOCATION_WORDS = ("at", "in", "from")
WIFI_SCAN_PATH_WORDS = (
    "scan",
    "for",
    "me",
    "the",
    "a",
    "an",
    "my",
    "nearby",
    "available",
    "all",
    "local",
    "current",
    "wifi",
    "wi-fi",
    "wireless",
    "networks",
    "network",
    "around",
    "here",
    "near",
    "close",
    "us",
)
SCAN_FORBIDDEN_PAYLOAD_TOKENS = (
    "wifi",
    "wi-fi",
    "wireless",
    "network",
    "networks",
    "fingerprint",
    "fingerprints",
    "biometric",
    "biometrics",
    "file",
    "files",
    "media",
    "the",
    "this",
    "that",
    "a",
    "an",
    "my",
)

# --- pick file ---
PICK_VERBS = (
    "pick",
    "choose",
    "select",
    "grab",
    "import",
    "browse",
    "get",
)
PICK_OBJECTS = (
    "file",
    "files",
    "document",
    "documents",
    "media",
    "photo",
    "picture",
    "image",
    "something",
    "anything",
    "storage",
    "folder",
    "gallery",
    "download",
    "downloads",
    "album",
    "phone",
    "device",
)
PICK_CONNECTORS = (
    "named",
    "called",
    "as",
    "name",
    "with name",
    "with the name",
    "under name",
    "under the name",
)
PICK_LEADING_GRAMMAR = (
    "a",
    "an",
    "the",
    "some",
    "any",
    "one",
    "new",
    "up",
    "for",
    "from",
    "me",
    "us",
    "named",
    "called",
    "as",
    "name",
    "to",
)
PICK_TAIL_WORDS = (
    "from",
    "my",
    "the",
    "your",
    "device",
    "phone",
    "storage",
    "files",
    "folder",
    "for",
    "me",
    "us",
    "to",
    "upload",
    "import",
    "save",
    "open",
    "add",
    "use",
    "now",
)

# A bare ambiguous verb must never match an action pattern.
AMBIGUOUS_ONLY = (("stop",),)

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

# Verbs that list the phone's notifications (never "clear" or "delete").
NOTIFICATION_VERBS = ("show", "list", "read", "check", "display", "view", "get")

SET_WORDS = ("set", "change", "put")
TO_WORDS = ("to",)
FOR_WORDS = ("for",)
SCREEN_WORDS = ("screen",)
VIBRATE_UNITS = ("second", "seconds")

# Shared optional lead-in for sensor reading phrases.
_SENSOR_READ_LEAD = (
    {
        "kind": "optional",
        "words": (
            "show",
            "check",
            "get",
            "read",
            "measure",
            "display",
            "view",
            "tell",
            "give",
            "report",
        ),
    },
    {"kind": "optional", "words": ("me", "us")},
    {"kind": "optional", "words": ("what", "which")},
    {"kind": "optional", "words": ("is", "are")},
    {"kind": "optional", "words": ("about",)},
    {
        "kind": "optional",
        "words": ("the", "a", "an", "my", "our", "your"),
    },
    {"kind": "optional", "words": ("current", "phone", "device")},
)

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
    # --- network.status (mobile/cellular) ---
    {
        "rule": "network.smart.info",
        "intent": "network.status",
        "elements": (
            {"kind": "optional", "words": NETWORK_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("about",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current",)},
            {"kind": "synonym", "phrases": NETWORK_NOUNS},
            {"kind": "optional", "words": NETWORK_STATUS_WORDS},
        ),
    },
    {
        "rule": "network.smart.what_am_i_on",
        "intent": "network.status",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("mobile", "cellular", "cell", "phone")},
            {"kind": "synonym", "phrases": ("network", "carrier", "operator", "sim")},
            {"kind": "literal", "word": "am"},
            {"kind": "literal", "word": "i"},
            {"kind": "literal", "word": "on"},
        ),
    },
    {
        "rule": "network.smart.have",
        "intent": "network.status",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("are", "is")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("mobile", "cellular", "cell", "phone")},
            {"kind": "synonym", "phrases": NETWORK_NOUNS},
            {"kind": "optional", "words": ("are", "do", "does")},
            {"kind": "optional", "words": ("there", "i", "we", "you")},
            {"kind": "optional", "words": ("have", "got", "available", "supported")},
            {"kind": "optional", "words": NETWORK_STATUS_WORDS},
        ),
    },
    # --- camera.info ---
    {
        "rule": "camera.smart.info",
        "intent": "camera.info",
        "elements": (
            {"kind": "optional", "words": CAMERA_INFO_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("about",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("front", "back", "available", "current")},
            {"kind": "synonym", "phrases": CAMERA_INFO_NOUNS},
            {"kind": "optional", "words": CAMERA_INFO_STATUS_WORDS},
        ),
    },
    {
        "rule": "camera.smart.have",
        "intent": "camera.info",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("are", "is")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("front", "back", "available", "current")},
            {"kind": "synonym", "phrases": CAMERA_INFO_NOUNS},
            {"kind": "optional", "words": ("are", "do", "does")},
            {"kind": "optional", "words": ("there", "i", "we", "you")},
            {"kind": "optional", "words": ("have", "got", "available", "supported")},
            {"kind": "optional", "words": CAMERA_INFO_STATUS_WORDS},
        ),
    },
    {
        "rule": "camera.smart.count",
        "intent": "camera.info",
        "elements": (
            {"kind": "literal", "word": "how"},
            {"kind": "literal", "word": "many"},
            {"kind": "synonym", "phrases": CAMERA_INFO_NOUNS},
            {"kind": "optional", "words": ("are", "do")},
            {"kind": "optional", "words": ("there", "i", "we")},
            {"kind": "optional", "words": ("have", "connected", "on")},
            {"kind": "optional", "words": ("this", "the")},
            {"kind": "optional", "words": ("phone", "device")},
        ),
    },
    # --- audio.info ---
    {
        "rule": "audio.smart.info",
        "intent": "audio.info",
        "elements": (
            {"kind": "optional", "words": AUDIO_INFO_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("about",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current",)},
            {"kind": "synonym", "phrases": AUDIO_INFO_NOUNS},
            {"kind": "optional", "words": ("output",)},
            {"kind": "optional", "words": AUDIO_INFO_STATUS_WORDS},
        ),
    },
    {
        "rule": "audio.smart.have",
        "intent": "audio.info",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("are", "is")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current",)},
            {"kind": "synonym", "phrases": AUDIO_INFO_NOUNS},
            {"kind": "optional", "words": ("output",)},
            {"kind": "optional", "words": ("device", "devices", "configuration", "config")},
            {"kind": "optional", "words": ("are", "do", "does")},
            {"kind": "optional", "words": ("there", "i", "we", "you")},
            {"kind": "optional", "words": ("have", "got", "available", "supported")},
        ),
    },
    # --- sensor readings ---
    {
        "rule": "sensor.light.smart",
        "intent": "sensor.light",
        "elements": _SENSOR_READ_LEAD
        + (
            {
                "kind": "synonym",
                "phrases": (
                    "light level",
                    "light levels",
                    "light sensor",
                    "light reading",
                    "light intensity",
                    "ambient light",
                    "ambient light sensor",
                    "ambient light level",
                    "lux",
                ),
            },
        ),
    },
    {
        "rule": "sensor.light.smart.how_bright",
        "intent": "sensor.light",
        "elements": (
            {"kind": "literal", "word": "how"},
            {"kind": "literal", "word": "bright"},
            {"kind": "literal", "word": "is"},
            {"kind": "literal", "word": "it"},
            {"kind": "optional", "words": ("now", "outside")},
        ),
    },
    {
        "rule": "sensor.compass.smart",
        "intent": "sensor.compass",
        "elements": _SENSOR_READ_LEAD
        + (
            {
                "kind": "synonym",
                "phrases": (
                    "compass",
                    "compass heading",
                    "compass reading",
                    "heading",
                    "which direction am i facing",
                    "which direction i am facing",
                    "direction am i facing",
                    "what direction am i facing",
                    "which way am i facing",
                    "way am i facing",
                ),
            },
        ),
    },
    {
        "rule": "sensor.accelerometer.smart",
        "intent": "sensor.accelerometer",
        "elements": _SENSOR_READ_LEAD
        + (
            {
                "kind": "synonym",
                "phrases": (
                    "accelerometer",
                    "accelerometer sensor",
                    "accelerometer reading",
                    "accelerometer sensor reading",
                    "accel",
                ),
            },
        ),
    },
    {
        "rule": "sensor.magnetometer.smart",
        "intent": "sensor.magnetometer",
        "elements": _SENSOR_READ_LEAD
        + (
            {
                "kind": "synonym",
                "phrases": (
                    "magnetometer",
                    "magnetometer sensor",
                    "magnetometer reading",
                    "magnetic field",
                    "magnetic field sensor",
                    "magnetic field reading",
                ),
            },
        ),
    },
    # --- sensor.list ---
    {
        "rule": "sensor.smart.list",
        "intent": "sensor.list",
        "elements": (
            {"kind": "optional", "words": SENSOR_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("about",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("available", "all", "current")},
            {"kind": "synonym", "phrases": SENSOR_NOUNS},
            {"kind": "optional", "words": SENSOR_STATUS_WORDS},
        ),
    },
    {
        "rule": "sensor.smart.have",
        "intent": "sensor.list",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("are", "is")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("available", "all", "current")},
            {"kind": "synonym", "phrases": SENSOR_NOUNS},
            {"kind": "optional", "words": ("are", "do", "does")},
            {"kind": "optional", "words": ("there", "i", "we", "you")},
            {"kind": "optional", "words": ("have", "got", "available", "supported")},
        ),
    },
    # --- wifi.scan ---
    {
        "rule": "wifi.smart.scan",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "synonym", "phrases": ("scan", "search", "find", "detect", "list")},
            {"kind": "optional", "words": ("for",)},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("nearby", "available", "all", "local", "current")},
            {"kind": "synonym", "phrases": ("wifi", "wi-fi", "wireless", "networks", "network")},
            {"kind": "optional", "words": ("networks", "network", "scan", "list", "nearby", "available", "around", "here")},
        ),
    },
    {
        "rule": "wifi.smart.scan_show",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "synonym", "phrases": ("show", "check", "display", "view", "get")},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": ("nearby", "available", "local", "all")},
            {"kind": "optional", "words": ("wifi", "wi-fi", "wireless")},
            {"kind": "optional", "words": ("networks", "network")},
            {"kind": "optional", "words": ("around", "here", "nearby", "available")},
        ),
    },
    {
        "rule": "wifi.smart.scan_networks",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "optional", "words": ("show", "check", "display", "view", "get", "list", "scan", "find", "search")},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current", "nearby", "available", "local", "near")},
            {"kind": "synonym", "phrases": ("wifi", "wi-fi", "wireless")},
            {"kind": "synonym", "phrases": ("networks", "network")},
            {"kind": "optional", "words": ("near", "around", "close", "nearby", "available")},
            {"kind": "optional", "words": ("me", "here", "us")},
        ),
    },
    {
        "rule": "wifi.smart.scan_what",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "synonym", "phrases": ("what", "which")},
            {"kind": "optional", "words": ("are", "is")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("nearby", "available", "local", "near")},
            {"kind": "optional", "words": ("wifi", "wi-fi", "wireless")},
            {"kind": "synonym", "phrases": ("networks", "network")},
            {"kind": "optional", "words": ("are", "is", "do", "does")},
            {"kind": "optional", "words": ("nearby", "available", "around", "here")},
            {"kind": "optional", "words": ("near", "around", "close")},
            {"kind": "optional", "words": ("me", "here", "us")},
        ),
    },
    {
        "rule": "wifi.smart.scan_available",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": ("available", "nearby", "near", "local")},
            {"kind": "optional", "words": ("wifi", "wi-fi", "wireless")},
            {"kind": "synonym", "phrases": ("networks", "network")},
        ),
    },
    {
        "rule": "wifi.smart.scan_nearby_wifi",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": ("available", "nearby", "near", "local")},
            {"kind": "synonym", "phrases": ("wifi", "wi-fi", "wireless")},
        ),
    },
    {
        "rule": "wifi.smart.scan_after",
        "intent": "wifi.scan",
        "elements": (
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current", "available")},
            {"kind": "synonym", "phrases": ("wifi", "wi-fi", "wireless", "network", "networks")},
            {"kind": "literal", "word": "scan"},
        ),
    },
    # --- wifi.get ---
    {
        "rule": "wifi.smart.info",
        "intent": "wifi.get",
        "elements": (
            {"kind": "optional", "words": WIFI_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current",)},
            {"kind": "synonym", "phrases": WIFI_NOUNS},
            {"kind": "optional", "words": ("connection",)},
            {"kind": "optional", "words": WIFI_STATUS_WORDS},
        ),
    },
    {
        "rule": "wifi.smart.which_am_i_on",
        "intent": "wifi.get",
        "elements": (
            {"kind": "synonym", "phrases": ("which", "what")},
            {"kind": "synonym", "phrases": WIFI_NOUNS},
            {"kind": "literal", "word": "am"},
            {"kind": "literal", "word": "i"},
            {"kind": "literal", "word": "on"},
        ),
    },
    {
        "rule": "wifi.smart.what_is",
        "intent": "wifi.get",
        "elements": (
            {"kind": "literal", "word": "what"},
            {"kind": "literal", "word": "is"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current",)},
            {"kind": "synonym", "phrases": WIFI_NOUNS},
            {"kind": "optional", "words": ("connection",)},
            {"kind": "optional", "words": WIFI_STATUS_WORDS},
        ),
    },
    # --- location.get ---
    {
        "rule": "location.smart.where_am_i",
        "intent": "location.get",
        "elements": (
            {"kind": "literal", "word": "where"},
            {"kind": "literal", "word": "am"},
            {"kind": "literal", "word": "i"},
            {"kind": "optional", "words": ("right",)},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "location.smart.where_am_i_located",
        "intent": "location.get",
        "elements": (
            {"kind": "literal", "word": "where"},
            {"kind": "literal", "word": "am"},
            {"kind": "literal", "word": "i"},
            {"kind": "literal", "word": "located"},
        ),
    },
    {
        "rule": "location.smart.tell_me_where",
        "intent": "location.get",
        "elements": (
            {"kind": "literal", "word": "tell"},
            {"kind": "literal", "word": "me"},
            {"kind": "literal", "word": "where"},
            {"kind": "literal", "word": "i"},
            {"kind": "literal", "word": "am"},
            {"kind": "optional", "words": ("right",)},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "location.smart.what_is",
        "intent": "location.get",
        "elements": (
            {"kind": "literal", "word": "what"},
            {"kind": "literal", "word": "is"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current", "gps")},
            {"kind": "synonym", "phrases": LOCATION_NOUNS},
            {"kind": "optional", "words": LOCATION_STATUS_WORDS},
        ),
    },
    {
        "rule": "location.smart.get",
        "intent": "location.get",
        "elements": (
            {"kind": "optional", "words": LOCATION_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("current", "gps")},
            {"kind": "synonym", "phrases": LOCATION_NOUNS},
            {"kind": "optional", "words": LOCATION_STATUS_WORDS},
        ),
    },
    # --- photo.take ---
    {
        "rule": "photo.smart.selfie_camera",
        "intent": "photo.take",
        "elements": (
            {"kind": "synonym", "phrases": PHOTO_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "literal", "word": "selfie"},
            {"kind": "optional", "words": CAMERA_CONNECTORS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "slot", "name": "camera", "values": CAMERA_VALUES},
            {"kind": "literal", "word": "camera"},
        ),
    },
    {
        "rule": "photo.smart.photo_camera",
        "intent": "photo.take",
        "elements": (
            {"kind": "synonym", "phrases": PHOTO_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": PHOTO_NOUNS},
            {"kind": "optional", "words": CAMERA_CONNECTORS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "slot", "name": "camera", "values": CAMERA_VALUES},
            {"kind": "literal", "word": "camera"},
        ),
    },
    {
        "rule": "photo.smart.selfie",
        "intent": "photo.take",
        "fixed": {"camera": "front"},
        "elements": (
            {"kind": "synonym", "phrases": PHOTO_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "literal", "word": "selfie"},
        ),
    },
    {
        "rule": "photo.smart.photo",
        "intent": "photo.take",
        "fixed": {"camera": "back"},
        "elements": (
            {"kind": "synonym", "phrases": PHOTO_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": PHOTO_NOUNS},
        ),
    },
    # --- record.start ---
    {
        "rule": "record.smart.start",
        "intent": "record.start",
        "elements": (
            {"kind": "synonym", "phrases": RECORD_START_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": RECORD_OBJECTS},
            {"kind": "optional", "words": RECORD_TAIL_WORDS},
        ),
    },
    # --- record.stop ---
    {
        "rule": "record.smart.stop",
        "intent": "record.stop",
        "elements": (
            {"kind": "synonym", "phrases": RECORD_STOP_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": RECORD_OBJECTS},
            {"kind": "optional", "words": RECORD_TAIL_WORDS},
        ),
    },
    # --- media.pause ---
    {
        "rule": "media.smart.pause",
        "intent": "media.pause",
        "elements": (
            {"kind": "synonym", "phrases": MEDIA_PAUSE_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": MEDIA_OBJECTS},
        ),
    },
    # --- media.resume ---
    {
        "rule": "media.smart.resume",
        "intent": "media.resume",
        "elements": (
            {"kind": "synonym", "phrases": MEDIA_RESUME_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": MEDIA_OBJECTS},
        ),
    },
    {
        "rule": "media.smart.resume_pick_back_up",
        "intent": "media.resume",
        "elements": (
            {"kind": "literal", "word": "pick"},
            {"kind": "literal", "word": "back"},
            {"kind": "literal", "word": "up"},
            {"kind": "optional", "words": ("with",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": MEDIA_OBJECTS},
        ),
    },
    # --- media.stop ---
    {
        "rule": "media.smart.stop",
        "intent": "media.stop",
        "elements": (
            {"kind": "synonym", "phrases": MEDIA_STOP_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": MEDIA_OBJECTS},
        ),
    },
    # --- speech.listen ---
    {
        "rule": "speech.smart.listen_to",
        "intent": "speech.listen",
        "elements": (
            {"kind": "literal", "word": "listen"},
            {"kind": "literal", "word": "to"},
            {"kind": "synonym", "phrases": LISTEN_TARGETS},
        ),
    },
    {
        "rule": "speech.smart.listen_for",
        "intent": "speech.listen",
        "elements": (
            {"kind": "literal", "word": "listen"},
            {"kind": "literal", "word": "for"},
            {"kind": "synonym", "phrases": LISTEN_TARGETS},
        ),
    },
    {
        "rule": "speech.smart.listen",
        "intent": "speech.listen",
        "elements": (
            {"kind": "literal", "word": "listen"},
            {"kind": "optional", "words": LISTEN_TAIL_WORDS},
        ),
    },
    {
        "rule": "speech.smart.start_listening_to",
        "intent": "speech.listen",
        "elements": (
            {"kind": "synonym", "phrases": ("start", "begin")},
            {"kind": "literal", "word": "listening"},
            {"kind": "literal", "word": "to"},
            {"kind": "synonym", "phrases": LISTEN_TARGETS},
        ),
    },
    {
        "rule": "speech.smart.start_listening",
        "intent": "speech.listen",
        "elements": (
            {"kind": "synonym", "phrases": ("start", "begin")},
            {"kind": "literal", "word": "listening"},
        ),
    },
    {
        "rule": "speech.smart.speech_to_text",
        "intent": "speech.listen",
        "elements": (
            {
                "kind": "optional",
                "words": ("start", "begin", "convert", "turn", "change"),
            },
            {"kind": "literal", "word": "speech"},
            {"kind": "literal", "word": "to"},
            {"kind": "literal", "word": "text"},
        ),
    },
    {
        "rule": "speech.smart.speech_recognition",
        "intent": "speech.listen",
        "elements": (
            {"kind": "optional", "words": ("start", "begin")},
            {"kind": "literal", "word": "speech"},
            {"kind": "literal", "word": "recognition"},
        ),
    },
    {
        "rule": "speech.smart.voice_input",
        "intent": "speech.listen",
        "elements": (
            {"kind": "optional", "words": ("start", "begin")},
            {"kind": "synonym", "phrases": ("voice", "audio")},
            {"kind": "literal", "word": "input"},
        ),
    },
    {
        "rule": "speech.smart.dictation",
        "intent": "speech.listen",
        "elements": (
            {"kind": "synonym", "phrases": ("take", "start", "begin")},
            {"kind": "literal", "word": "dictation"},
        ),
    },
    # --- clipboard.get (strict grammar) ---
    {
        "rule": "clipboard.smart.what_is",
        "intent": "clipboard.get",
        "elements": (
            {"kind": "literal", "word": "what"},
            {"kind": "literal", "word": "is"},
            {"kind": "optional", "words": ("in", "on", "inside")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "literal", "word": "clipboard"},
        ),
    },
    # --- wake.set ---
    {
        "rule": "wake.smart.verb_state_target",
        "intent": "wake.set",
        "elements": (
            {"kind": "optional", "words": POWER_VERBS},
            {"kind": "slot", "name": "enabled", "values": WAKE_POWER},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": WAKE_TARGETS},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "wake.smart.target_state",
        "intent": "wake.set",
        "elements": (
            {"kind": "optional", "words": POWER_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": WAKE_TARGETS},
            {"kind": "optional", "words": ("to",)},
            {"kind": "slot", "name": "enabled", "values": WAKE_POWER},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "wake.smart.keep_awake",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "literal", "word": "keep"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("always",)},
            {"kind": "synonym", "phrases": AWAKE_TARGETS},
            {"kind": "synonym", "phrases": ("awake", "on", "active", "up")},
        ),
    },
    {
        "rule": "wake.smart.keep_awake_bare",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "literal", "word": "keep"},
            {"kind": "optional", "words": ("always",)},
            {"kind": "synonym", "phrases": ("awake", "active")},
        ),
    },
    {
        "rule": "wake.smart.let_sleep",
        "intent": "wake.set",
        "fixed": {"enabled": False},
        "elements": (
            {"kind": "synonym", "phrases": ("let", "allow")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": AWAKE_TARGETS},
            {"kind": "optional", "words": ("to",)},
            {"kind": "synonym", "phrases": ("sleep", "turn off", "power off")},
        ),
    },
    {
        "rule": "wake.smart.put_to_sleep",
        "intent": "wake.set",
        "fixed": {"enabled": False},
        "elements": (
            {"kind": "literal", "word": "put"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": AWAKE_TARGETS},
            {"kind": "literal", "word": "to"},
            {"kind": "literal", "word": "sleep"},
        ),
    },
    {
        "rule": "wake.smart.prevent_sleep",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "synonym", "phrases": ("prevent", "stop", "keep")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": AWAKE_TARGETS},
            {"kind": "literal", "word": "from"},
            {
                "kind": "synonym",
                "phrases": ("sleeping", "sleep", "turning off", "powering off"),
            },
        ),
    },
    {
        "rule": "wake.smart.prevent_sleep_bare",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "synonym", "phrases": ("prevent", "avoid")},
            {"kind": "synonym", "phrases": ("sleep", "sleeping")},
        ),
    },
    {
        "rule": "wake.smart.wake_up",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "literal", "word": "wake"},
            {"kind": "literal", "word": "up"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("phone", "device", "screen")},
        ),
    },
    {
        "rule": "wake.smart.stay_awake",
        "intent": "wake.set",
        "fixed": {"enabled": True},
        "elements": (
            {"kind": "literal", "word": "stay"},
            {"kind": "optional", "words": ("always",)},
            {"kind": "synonym", "phrases": ("awake", "active")},
        ),
    },
    # --- wifi.set ---
    {
        "rule": "wifi.smart.verb_state_target",
        "intent": "wifi.set",
        "elements": (
            {"kind": "optional", "words": POWER_VERBS},
            {"kind": "slot", "name": "enabled", "values": WIFI_POWER},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": WIFI_TARGETS},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "wifi.smart.target_state",
        "intent": "wifi.set",
        "elements": (
            {"kind": "optional", "words": POWER_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": WIFI_TARGETS},
            {"kind": "optional", "words": ("to",)},
            {"kind": "slot", "name": "enabled", "values": WIFI_POWER},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    # --- fingerprint.auth ---
    {
        "rule": "fingerprint.smart.verb_target",
        "intent": "fingerprint.auth",
        "elements": (
            {"kind": "optional", "words": FINGERPRINT_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("phone", "device", "screen")},
            {"kind": "optional", "words": FINGERPRINT_CONNECTORS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": FINGERPRINT_NOUNS},
            {"kind": "optional", "words": FINGERPRINT_SUFFIX_WORDS},
            {"kind": "optional", "words": ("on", "for", "with")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("phone", "device", "screen")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "fingerprint.smart.authenticate_me",
        "intent": "fingerprint.auth",
        "elements": (
            {
                "kind": "synonym",
                "phrases": ("authenticate", "verify", "confirm", "unlock"),
            },
            {"kind": "synonym", "phrases": ("me", "myself")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "fingerprint.smart.identity",
        "intent": "fingerprint.auth",
        "elements": (
            {
                "kind": "synonym",
                "phrases": ("authenticate", "verify", "confirm", "identify"),
            },
            {"kind": "optional", "words": ("my", "your", "the")},
            {"kind": "synonym", "phrases": ("identity", "self")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "fingerprint.smart.identity_with",
        "intent": "fingerprint.auth",
        "elements": (
            {
                "kind": "synonym",
                "phrases": ("authenticate", "verify", "confirm", "identify"),
            },
            {"kind": "optional", "words": ("my", "your", "the")},
            {"kind": "synonym", "phrases": ("identity", "self")},
            {"kind": "optional", "words": FINGERPRINT_CONNECTORS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": FINGERPRINT_NOUNS},
        ),
    },
    {
        "rule": "fingerprint.smart.use_to_unlock",
        "intent": "fingerprint.auth",
        "elements": (
            {"kind": "literal", "word": "use"},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "synonym", "phrases": FINGERPRINT_NOUNS},
            {"kind": "literal", "word": "to"},
            {
                "kind": "synonym",
                "phrases": ("unlock", "verify", "authenticate", "confirm"),
            },
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("phone", "device", "screen")},
        ),
    },
    # --- file.pick (no-name phrasings) ---
    {
        "rule": "file.smart.pick",
        "intent": "file.pick",
        "elements": (
            {"kind": "synonym", "phrases": PICK_VERBS},
            {"kind": "optional", "words": ("up",)},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("up",)},
            {"kind": "optional", "words": ("for", "from")},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("a", "an", "the", "some", "any", "one", "my", "new")},
            {"kind": "optional", "words": ("new",)},
            {"kind": "synonym", "phrases": PICK_OBJECTS},
            {"kind": "optional", "words": ("from",)},
            {"kind": "optional", "words": ("my", "the", "your")},
            {"kind": "optional", "words": ("device", "phone", "storage", "files", "folder", "gallery", "downloads", "download", "album")},
            {"kind": "optional", "words": ("to",)},
            {"kind": "optional", "words": ("upload", "import", "save", "open", "add", "use")},
            {"kind": "optional", "words": ("for",)},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "file.smart.pick_let",
        "intent": "file.pick",
        "elements": (
            {"kind": "literal", "word": "let"},
            {"kind": "literal", "word": "me"},
            {"kind": "synonym", "phrases": PICK_VERBS},
            {"kind": "optional", "words": ("a", "an", "the", "some", "any", "one", "my", "new")},
            {"kind": "optional", "words": ("new",)},
            {"kind": "synonym", "phrases": PICK_OBJECTS},
            {"kind": "optional", "words": ("from",)},
            {"kind": "optional", "words": ("my", "the", "your")},
            {"kind": "optional", "words": ("device", "phone", "storage", "files", "folder", "gallery", "downloads", "download", "album")},
        ),
    },
    # --- notifications.list ---
    {
        "rule": "notifications.smart.list",
        "intent": "notifications.list",
        "elements": (
            {"kind": "optional", "words": ("any",)},
            {"kind": "optional", "words": NOTIFICATION_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("new",)},
            {"kind": "synonym", "phrases": ("my notifications", "the notifications", "notifications", "notification")},
            {"kind": "optional", "words": ("new",)},
        ),
    },
)

# --- free-text and path commands -------------------------------------------
# Each pattern matches grammar tokens at the start (and optionally at the end)
# while the payload itself comes from the original raw text between them.
_TOAST_VERBS = ("show", "display", "make", "create", "give", "pop up")
_NOTIFICATION_VERBS = (
    "send",
    "show",
    "display",
    "give",
    "push",
    "create",
    "make",
    "pop up",
)
_SAY_CONNECTORS = (
    "saying",
    "that says",
    "which says",
    "that reads",
    "which reads",
    "reading",
    "with the text",
    "with text",
    "with the message",
    "with message",
)
_DIALOG_VERBS = ("show", "display", "open", "pop up", "bring up")
_DIALOG_CONNECTORS = (
    "asking",
    "saying",
    "that asks",
    "which asks",
    "that says",
    "which says",
    "with the text",
    "with text",
)

PAYLOAD_PATTERNS = (
    # --- toast.show ---
    {
        "rule": "toast.smart.show_saying",
        "intent": "toast.show",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": _TOAST_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "toast"},
            {"kind": "optional", "words": ("message",)},
            {"kind": "synonym", "phrases": _SAY_CONNECTORS},
        ),
    },
    {
        "rule": "toast.smart.show",
        "intent": "toast.show",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": _TOAST_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "toast"},
            {"kind": "optional", "words": ("message",)},
        ),
    },
    {
        "rule": "toast.smart.bare",
        "intent": "toast.show",
        "arg": "text",
        "prefix": ({"kind": "literal", "word": "toast"},),
    },
    # --- notification.show ---
    {
        "rule": "notification.smart.notify_saying",
        "intent": "notification.show",
        "arg": "text",
        "prefix": (
            {"kind": "literal", "word": "notify"},
            {"kind": "optional", "words": ("me",)},
            {"kind": "synonym", "phrases": _SAY_CONNECTORS},
        ),
    },
    {
        "rule": "notification.smart.notify",
        "intent": "notification.show",
        "arg": "text",
        "prefix": (
            {"kind": "literal", "word": "notify"},
            {"kind": "optional", "words": ("me",)},
        ),
    },
    {
        "rule": "notification.smart.saying",
        "intent": "notification.show",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": _NOTIFICATION_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "notification"},
            {"kind": "synonym", "phrases": _SAY_CONNECTORS},
        ),
    },
    {
        "rule": "notification.smart.show",
        "intent": "notification.show",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": _NOTIFICATION_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "notification"},
        ),
    },
    # --- speech.say ---
    {
        "rule": "speech.smart.say",
        "intent": "speech.say",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": ("say", "speak")},
        ),
    },
    {
        "rule": "speech.smart.say_out_loud",
        "intent": "speech.say",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": ("say", "speak")},
            {"kind": "literal", "word": "out"},
            {"kind": "literal", "word": "loud"},
        ),
    },
    {
        "rule": "speech.smart.say_aloud",
        "intent": "speech.say",
        "arg": "text",
        "prefix": (
            {"kind": "synonym", "phrases": ("say", "speak")},
            {"kind": "literal", "word": "aloud"},
        ),
    },
    # --- clipboard.set (strict grammar) ---
    {
        "rule": "clipboard.smart.copy_to",
        "intent": "clipboard.set",
        "arg": "text",
        "prefix": (
            {"kind": "literal", "word": "copy"},
        ),
        "suffix": (
            {"kind": "literal", "word": "to"},
            {"kind": "optional", "words": ("the", "my", "your", "a", "an")},
            {"kind": "literal", "word": "clipboard"},
        ),
    },
    # --- file.share ---
    {
        "rule": "file.smart.share",
        "intent": "file.share",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": ("share", "send")},
        ),
    },
    # --- file.open ---
    {
        "rule": "file.smart.open",
        "intent": "file.open",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": ("open", "launch")},
            {"kind": "optional", "words": ("up",)},
        ),
    },
    # --- file.scan ---
    {
        "rule": "file.smart.scan",
        "intent": "file.scan",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": SCAN_VERBS},
            {"kind": "optional", "words": ("for",)},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("file", "files", "directory", "directories", "path", "media", "photo", "picture", "image", "document", "song", "video", "audio")},
            {"kind": "optional", "words": ("located",)},
            {"kind": "optional", "words": SCAN_LOCATION_WORDS},
        ),
    },
    {
        "rule": "file.smart.scan_add",
        "intent": "file.scan",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": SCAN_ADD_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("file", "files", "directory", "directories", "path", "media", "photo", "picture", "image", "document", "song", "video", "audio")},
        ),
        "suffix": (
            {"kind": "synonym", "phrases": ("to", "in", "into")},
            {"kind": "optional", "words": ("the", "my", "your", "a", "an")},
            {"kind": "synonym", "phrases": ("media library", "media scanner", "media index", "media collection", "media", "library", "scanner", "index", "collection")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    {
        "rule": "file.smart.scan_register",
        "intent": "file.scan",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": SCAN_ADD_VERBS},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("file", "files", "directory", "directories", "path", "media", "photo", "picture", "image", "document", "song", "video", "audio")},
            {"kind": "optional", "words": ("to", "in", "into")},
            {"kind": "optional", "words": ("the", "my", "your", "a", "an")},
            {"kind": "optional", "words": ("media", "library", "scanner", "index")},
        ),
    },
    {
        "rule": "file.smart.scan_update",
        "intent": "file.scan",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": SCAN_UPDATE_VERBS},
            {"kind": "optional", "words": ("the", "my", "your", "a", "an")},
            {"kind": "synonym", "phrases": ("media library", "media scanner", "media index", "media collection", "media", "library", "scanner", "index", "collection")},
            {"kind": "optional", "words": ("with", "for", "using", "to", "on")},
            {"kind": "optional", "words": GENERAL_ARTICLES},
            {"kind": "optional", "words": ("file", "files", "directory", "directories", "path", "media", "photo", "picture", "image", "document", "song", "video", "audio")},
        ),
    },
    # --- file.pick (named phrasings) ---
    {
        "rule": "file.smart.pick_named",
        "intent": "file.pick",
        "arg": "name",
        "prefix": (
            {"kind": "synonym", "phrases": PICK_VERBS},
            {"kind": "optional", "words": ("up",)},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("up",)},
            {"kind": "optional", "words": ("for", "from")},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("a", "an", "the", "some", "any", "one", "my", "new")},
            {"kind": "optional", "words": ("new",)},
            {"kind": "optional", "words": PICK_OBJECTS},
            {"kind": "synonym", "phrases": PICK_CONNECTORS},
        ),
        "suffix": (
            {"kind": "optional", "words": ("from",)},
            {"kind": "optional", "words": ("my", "the", "your")},
            {"kind": "optional", "words": PICK_OBJECTS},
            {"kind": "optional", "words": ("for",)},
            {"kind": "optional", "words": ("me", "us")},
            {"kind": "optional", "words": ("to",)},
            {"kind": "optional", "words": ("upload", "import", "save", "open", "add", "use")},
            {"kind": "optional", "words": ("now",)},
        ),
    },
    # --- media.play ---
    {
        "rule": "media.smart.play",
        "intent": "media.play",
        "arg": "path",
        "prefix": (
            {"kind": "literal", "word": "play"},
        ),
    },
    {
        "rule": "media.smart.start_playing",
        "intent": "media.play",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": ("start", "begin")},
            {"kind": "literal", "word": "playing"},
        ),
    },
    {
        "rule": "media.smart.start_play",
        "intent": "media.play",
        "arg": "path",
        "prefix": (
            {"kind": "synonym", "phrases": ("start", "begin")},
            {"kind": "literal", "word": "play"},
        ),
    },
    # --- dialog.ask ---
    {
        "rule": "dialog.smart.ask_question",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "literal", "word": "ask"},
            {"kind": "optional", "words": ("me",)},
            {"kind": "literal", "word": "a"},
            {"kind": "literal", "word": "question"},
        ),
    },
    {
        "rule": "dialog.smart.ask",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "literal", "word": "ask"},
            {"kind": "optional", "words": ("me",)},
        ),
    },
    {
        "rule": "dialog.smart.show_saying",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "synonym", "phrases": _DIALOG_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "dialog"},
            {"kind": "synonym", "phrases": _DIALOG_CONNECTORS},
        ),
    },
    {
        "rule": "dialog.smart.show",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "synonym", "phrases": _DIALOG_VERBS},
            {"kind": "optional", "words": ("me",)},
            {"kind": "optional", "words": ("a", "an", "the")},
            {"kind": "literal", "word": "dialog"},
        ),
    },
    {
        "rule": "dialog.smart.prompt_with",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "literal", "word": "prompt"},
            {"kind": "optional", "words": ("me",)},
            {"kind": "synonym", "phrases": ("with", "saying", "asking")},
        ),
    },
    {
        "rule": "dialog.smart.prompt",
        "intent": "dialog.ask",
        "arg": "question",
        "prefix": (
            {"kind": "literal", "word": "prompt"},
            {"kind": "optional", "words": ("me",)},
        ),
    },
)

