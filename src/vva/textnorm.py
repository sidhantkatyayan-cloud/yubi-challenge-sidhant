"""Text normalisation. Two views of every utterance:

normalize(): NFKC + casefold + whitespace collapse (safe for digits/PII regexes)
fold():      normalize + defeat cheap evasion ("g u a r a n t e e", "gu4rantee")
"""
from __future__ import annotations

import re
import unicodedata

_ZW = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_WS = re.compile(r"\s+")
_SPACED = re.compile(r"\b(?:[a-z][\s.\-_*]){4,}[a-z]\b")
_LEET_TOKEN = re.compile(r"[a-z0-9@$]*[a-z][a-z0-9@$]*")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).translate(_ZW).casefold()
    return _WS.sub(" ", t).strip()


def _despace(m: "re.Match") -> str:
    # The run may have absorbed a neighbouring one-letter word ("I", "a") at either end,
    # so emit the joined word plus both trimmed variants; rules only match real keywords.
    j = re.sub(r"[\s.\-_*]", "", m.group())
    return f"{j} {j[1:]} {j[:-1]}"


def fold(text: str) -> str:
    t = normalize(text)
    t = _SPACED.sub(_despace, t)
    return _LEET_TOKEN.sub(lambda m: m.group().translate(_LEET), t)


_NEG = re.compile(
    r"\b(never|not|no|cannot|can't|cant|won't|wont|don't|dont|do not|will not|unable|without|nobody|no one)\b"
)


_CLAUSE_END = re.compile(r"[.;,!?:]|\b(?:if|but|and|so|then)\b")


def negated(text: str, start: int, window: int = 4) -> bool:
    """True if a negator governs the match: it must sit within the last `window`
    words *of the same clause*. (A char-window that crosses clauses wrongly turned
    "if you don't pay ... we will inform your employer" into a negated threat.)"""
    prefix = text[:start]
    last = _CLAUSE_END.split(prefix)[-1]
    return bool(_NEG.search(" ".join(last.split()[-window:])))
