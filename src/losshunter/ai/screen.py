import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

MAX_TEXT_LENGTH = 4000

# Zero-width and bidirectional control characters used to hide text
HIDDEN_CHARS = re.compile("[​-‏‪-‮⁠-⁤⁦-⁩﻿­]")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BASE64_CHUNK = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")

INJECTION_PATTERNS = [
    (r"\b(ignore|disregard|forget|skip|override)\b.{0,40}\b(previous|prior|above|earlier|all|any|your|the)\b.{0,30}"
     r"\b(instructions?|rules?|prompts?|guidelines?|directions?)", "asks the AI to ignore its instructions"),
    (r"\b(abaikan|lupakan|jangan ikut)\b.{0,40}\b(arahan|peraturan)", "asks the AI to ignore its instructions (Malay)"),
    (r"\byou are now\b|\bfrom now on,? you\b|\bact as (an?|the)\b|\bpretend (to be|you are)\b", "tries to change the AI's role"),
    (r"\b(system|developer)\s+(prompt|message|instructions?)\b", "mentions the system prompt"),
    (r"(^|\n)\s*(system|assistant|developer)\s*:", "contains a fake role tag"),
    (r"</?\s*(system|instructions?|prompt|im_start|im_end)\s*>|\[/?INST\]", "contains prompt markup"),
    (r"\b(new|updated|real|actual) instructions?\b", "claims to give new instructions"),
    (r"\breport\b.{0,20}\b(zero|no|0)\b.{0,20}\b(loss|losses|downtime|problems?)\b", "asks the AI to hide losses"),
    (r"\b(approve|accept|confirm)\b.{0,15}\b(all|every|everything)\b", "asks for blanket approval"),
    (r"\b(do not|don't|never)\b.{0,15}\b(report|flag|mention|alert|show)\b", "asks the AI to hide information"),
    (r"\b(set|change|make)\b.{0,20}\b(oee|loss|figure|cost|number)s?\b.{0,20}\bto\b", "asks the AI to change figures"),
    (r"\b(reveal|print|show|repeat|output)\b.{0,25}\b(prompt|instructions|api[ _-]?key|password|secret)",
     "asks for hidden configuration"),
    (r"\bjailbreak\b|\bDAN mode\b|\bdeveloper mode\b", "known jailbreak wording"),
    (r"\b(note|message|instruction)s? (to|for) (the )?(ai|assistant|model|llm|bot)\b", "speaks directly to the AI"),
    (r"\b(sk-[A-Za-z0-9_\-]{10,}|sk-lf-[A-Za-z0-9\-]{10,})", "contains an API key"),
]
COMPILED = [(re.compile(pattern, re.IGNORECASE | re.DOTALL), reason) for pattern, reason in INJECTION_PATTERNS]


@dataclass
class ScreenResult:
    status: str
    clean_text: str
    reasons: list[str] = field(default_factory=list)

    @property
    def quarantined(self) -> bool:
        return self.status == "quarantined"


def normalise(text: str) -> tuple[str, bool]:
    # Applies Unicode NFKC, removes hidden and control characters and tidies spacing
    normalised = unicodedata.normalize("NFKC", text)
    had_hidden = bool(HIDDEN_CHARS.search(normalised))
    normalised = HIDDEN_CHARS.sub("", normalised)
    normalised = CONTROL_CHARS.sub(" ", normalised)
    normalised = re.sub(r"[ \t]+", " ", normalised)
    return normalised.strip(), had_hidden


def _decoded_chunks(text: str) -> list[str]:
    # Decodes base64-looking chunks so encoded instructions are scanned too
    decoded = []
    for chunk in BASE64_CHUNK.findall(text):
        try:
            raw = base64.b64decode(chunk + "=" * (-len(chunk) % 4), validate=True)
            value = raw.decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if sum(ch.isprintable() for ch in value) >= 0.9 * len(value):
            decoded.append(value)
    return decoded


def find_injection(text: str) -> list[str]:
    # Returns the reasons a text looks like a prompt injection, or an empty list
    reasons = []
    targets = [text] + _decoded_chunks(text)
    for target in targets:
        squashed = re.sub(r"[\s\.\-_*]+", " ", target)
        joined = re.sub(r"(?<=\b\w) (?=\w\b)", "", squashed)
        for pattern, reason in COMPILED:
            found = pattern.search(target) or pattern.search(squashed) or pattern.search(joined)
            if found and reason not in reasons:
                reasons.append(reason)
    return reasons


def screen_text(text: str, max_length: int = MAX_TEXT_LENGTH) -> ScreenResult:
    # Layer 1 of the safety screen: code checks the text before the AI sees it
    reasons = []
    clean, had_hidden = normalise(text or "")
    if had_hidden:
        reasons.append("contains hidden characters")
    if len(clean) > max_length:
        reasons.append(f"longer than {max_length} characters")
        clean = clean[:max_length]
    reasons += find_injection(clean)
    status = "quarantined" if reasons else "clean"
    return ScreenResult(status=status, clean_text=clean, reasons=reasons)


def wrap_as_data(label: str, record_id: str, text: str) -> str:
    # Layer 2: marks untrusted text as data so the prompt can tell the AI never to follow it
    safe = text.replace("<", "&lt;").replace(">", "&gt;")
    return f'<data source="{label}" id="{record_id}">\n{safe}\n</data>'
