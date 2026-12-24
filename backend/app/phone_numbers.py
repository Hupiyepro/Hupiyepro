from __future__ import annotations

import re

E164_PATTERN = re.compile(r"^\+[1-9][0-9]{7,14}$")
PHONE_INPUT_PATTERN = re.compile(r"^\+?[0-9\s()\-]+$")


def normalize_public_phone_number(value: str) -> str:
    """Normalize public Somali phone input to E.164 while preserving other E.164 numbers."""
    if not isinstance(value, str):
        raise ValueError("Enter a valid phone number.")

    raw = value.strip()
    if not raw or not PHONE_INPUT_PATTERN.fullmatch(raw):
        raise ValueError(
            "Enter 9 local digits, 252 followed by 9 digits, or +252 followed by 9 digits."
        )

    compact = re.sub(r"[\s()\-]", "", raw)
    if compact.startswith("00"):
        compact = f"+{compact[2:]}"

    if compact.startswith("+"):
        digits = compact[1:]
        if digits.startswith("252") and len(digits) != 12:
            raise ValueError("A +252 phone number must contain exactly 9 local digits.")
        if E164_PATTERN.fullmatch(compact):
            return compact
        raise ValueError("Enter a valid international phone number.")

    if len(compact) == 9 and compact.isascii() and compact.isdigit():
        return f"+252{compact}"
    if len(compact) == 12 and compact.startswith("252") and compact.isascii() and compact.isdigit():
        return f"+{compact}"
    # Preserve the existing SMS service's support for the Somali national trunk prefix.
    if len(compact) == 10 and compact.startswith("0") and compact.isascii() and compact.isdigit():
        return f"+252{compact[1:]}"

    raise ValueError(
        "Enter 9 local digits, 252 followed by 9 digits, or +252 followed by 9 digits."
    )
