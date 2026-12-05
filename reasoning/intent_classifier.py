import re


def classify(user_input):

    text = user_input.lower()

    if re.match(r"^remember\b", text):
        return "memory"

    if re.match(r"^what\s+is\b", text):
        return "memory"

    if re.match(r"^(?:please\s+)?(?:call|dial|text|sms|message|send\s+a\s+message|send\s+message|send\s+a\s+text|send\s+sms)\b", text):
        return "communication"

    if re.search(r"\b(time|clock)\b", text):
        return "time"

    if re.search(r"\b(message|messages|text|sms|call|dial|phone)\b", text):
        return "communication"

    if re.search(r"\b(bluetooth|wifi|mobile data|hotspot|airplane mode|volume|brightness|torch|data|airplane|flash|flashlight|battery|display)\b", text):
        return "device"

    if re.search(r"\b(music|song|songs|play music|spotify|metro)\b", text):
        return "music"

    if re.search(r"\b(youtube|github|reddit|chatgpt|stackoverflow|watch|live|score|match|video|videos|picture|pictures|image|images|diagram|diagrams|photo|photos)\b", text):
        return "browser"

    if re.search(r"\b(search|google|web|internet|who is)\b", text):
        return "web"

    if re.search(r"\b(file|files|folder|folders|directory|directories|list files|create)\b", text):
        return "files"

    if re.search(r"\b(open|launch|start|shutdown|power off|poweroff|restart|reboot)\b", text):
        return "system"

    return "unknown"
