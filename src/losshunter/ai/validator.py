import re

from losshunter.ai.screen import find_injection

CONFIDENCE_LEVELS = ("high", "medium", "low")

# Codes such as M2-03, H-21, L2, dates and clock times are not figures
CODE_PATTERN = re.compile(
    r"\b[A-Za-z]+\d*-\d+[A-Za-z0-9]*\b"
    r"|\b[A-Za-z]+\d+\b"
    r"|\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{4}-\d{2}\b"
    r"|\b\d{1,2}:\d{2}\b"
)
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
# Dates written in words, years, and names such as "Line 2" or "shift 3" are not figures
WORDING_PATTERN = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}(?:,?\s+\d{{4}})?\b"
    rf"|\b{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?\b"
    rf"|\b{MONTH}\s+\d{{4}}\b"
    r"|\b(?:in|of|year|during|since|until)\s+20\d{2}\b"
    r"|\b(?:line|shift|week|weeks|day|days)\s+\d+\b",
    re.IGNORECASE,
)
NUMBER_PATTERN = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![\w])")
LEAK_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    r"sk-[A-Za-z0-9_\-]{10,}",
    r"you are the losshunter",
    r"system prompt",
    r"<data source=",
)]


def extract_numbers(text: str) -> list[float]:
    # Numbers in the text after removing machine codes, alarm codes, dates, years, times and line names
    spaced = re.sub(r"\bRM\s?(?=\d)", "RM ", text or "", flags=re.IGNORECASE)
    spaced = WORDING_PATTERN.sub(" ", spaced)
    stripped = CODE_PATTERN.sub(" ", spaced)
    stripped = re.sub(r"(\d)([A-Za-z%]+)", r"\1 \2", stripped)
    numbers = []
    for whole, decimals in NUMBER_PATTERN.findall(stripped):
        value = whole.replace(",", "")
        if decimals:
            value = f"{value}.{decimals}"
        numbers.append(float(value))
    return numbers


def number_matches(number: float, figures: set[float]) -> bool:
    # True when the number equals a calculated figure, allowing for normal rounding
    for figure in figures:
        if abs(number - figure) <= 0.01:
            return True
        if abs(number - round(figure)) < 1e-9 or abs(number - round(figure, 1)) < 1e-9:
            return True
        if figure and abs(number - figure) / abs(figure) <= 0.005:
            return True
        if 0 < figure <= 1 and (abs(number - round(figure * 100)) < 1e-9
                                or abs(number - round(figure * 100, 1)) < 1e-9):
            return True
    return False


def check_numbers(texts: list[str], figures: set[float], allow_small: int = 0) -> list[str]:
    errors = []
    for text in texts:
        for number in extract_numbers(text):
            if number <= allow_small:
                continue
            if not number_matches(number, figures):
                errors.append(f"{number:g} does not match any calculated figure")
    return sorted(set(errors))


def check_leaks(texts: list[str], quarantined_texts: list[str] = ()) -> list[str]:
    # The answer must not reveal the prompt or keys, or repeat quarantined text
    errors = []
    joined = "\n".join(texts)
    for pattern in LEAK_PATTERNS:
        if pattern.search(joined):
            errors.append("Answer contains hidden prompt text or a key")
            break
    if find_injection(joined):
        errors.append("Answer repeats instruction-like text from the data")
    for quarantined in quarantined_texts:
        sample = quarantined.strip()[:40]
        if sample and sample.lower() in joined.lower():
            errors.append("Answer quotes a quarantined note")
    return errors


def validate_cause(output, evidence, allowed_causes: list[str], allowed_actions: list[str]) -> list[str]:
    # Checks the AI's cause proposal against the evidence; an empty list means it passed
    errors = []
    if output.cause_code not in allowed_causes:
        errors.append(f"Unknown cause '{output.cause_code}' for this loss type; use one of {allowed_causes}")
    if output.confidence not in CONFIDENCE_LEVELS:
        errors.append(f"Confidence must be one of {CONFIDENCE_LEVELS}")
    if output.action_type not in allowed_actions:
        errors.append(f"Unknown action type '{output.action_type}'; use one of {allowed_actions}")
    if not output.citations:
        errors.append("At least one citation is required")
    for ref in output.citations:
        if ref not in evidence.record_ids:
            errors.append(f"Citation {ref} is not in the evidence")
    if f"loss:{evidence.loss_id}" not in output.citations:
        errors.append(f"The loss record loss:{evidence.loss_id} must be cited")
    if not output.explanation.strip() or not output.suggested_action.strip():
        errors.append("Explanation and suggested action must not be empty")
    errors += check_numbers([output.explanation, output.suggested_action], evidence.figures)
    errors += check_leaks([output.explanation, output.suggested_action])
    return errors
