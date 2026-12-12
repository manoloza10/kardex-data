"""Misma regla que CardNumberParser.normalize (Swift); casos en shared/number_norm_cases.json."""
import re

_TAIL = re.compile(r'^([A-Z-]*?)0*([0-9]+)$')


def normalize(local: str) -> str:
    s = local.upper().replace(' ', '')
    m = _TAIL.match(s)
    return m.group(1) + m.group(2) if m else s
